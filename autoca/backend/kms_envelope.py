"""AutoCA v7 Envelope Encryption KMS Provider & Key Rotation (AES-256-GCM KMS2 + legacy KMS1 read compat)."""
from __future__ import annotations

from abc import ABC, abstractmethod
import base64
import hashlib
import hmac
import os
import secrets
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class KmsError(RuntimeError):
    """Raised when KEK envelope wrapping/unwrapping fails."""


def _gcm_wrap(kek: bytes, pt: bytes, aad: bytes) -> str:
    nonce = secrets.token_bytes(12)
    ct = AESGCM(kek).encrypt(nonce, pt, aad)
    return base64.b64encode(nonce + ct).decode("ascii")


def _gcm_unwrap(kek: bytes, blob_b64: str, aad: bytes) -> bytes:
    try:
        raw = base64.b64decode(blob_b64.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise KmsError("Malformed base64 in wrapped DEK") from exc
    if len(raw) < 28:
        raise KmsError("Truncated KMS2 wrapped DEK")
    nonce, ct = raw[:12], raw[12:]
    try:
        return AESGCM(kek).decrypt(nonce, ct, aad)
    except InvalidTag as exc:
        raise KmsError("Wrapped DEK authentication tag mismatch") from exc


def _legacy_etm1_unwrap(kek: bytes, blob_b64: str, aad: bytes) -> bytes:
    try:
        raw = base64.b64decode(blob_b64.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise KmsError("Malformed base64 in wrapped DEK") from exc
    if len(raw) < 48:
        raise KmsError("Truncated wrapped DEK")
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    mac_key = hmac.new(kek, b"autoca-kek-mac-v1", hashlib.sha256).digest()
    exp = hmac.new(mac_key, b"KMS1" + nonce + aad + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, exp):
        raise KmsError("Wrapped DEK authentication tag mismatch")
    enc_key = hmac.new(kek, b"autoca-kek-enc-v1", hashlib.sha256).digest()
    pt = bytearray(len(ct))
    counter = 0
    pos = 0
    while pos < len(ct):
        ks = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        take = min(32, len(ct) - pos)
        for i in range(take):
            pt[pos + i] = ct[pos + i] ^ ks[i]
        pos += take
        counter += 1
    return bytes(pt)


class KmsProvider(ABC):
    """Abstract envelope-encryption KMS provider (AWS KMS / GCP KMS / Vault / local env KEK)."""

    @property
    @abstractmethod
    def key_id(self) -> str: ...

    @property
    @abstractmethod
    def active_version(self) -> int: ...

    @abstractmethod
    def wrap_dek(self, dek: bytes, tenant_id: str) -> str: ...

    @abstractmethod
    def unwrap_dek(self, wrapped: str, tenant_id: str) -> bytes: ...

    @abstractmethod
    def describe(self) -> dict[str, Any]: ...


class LocalEnvKekProvider(KmsProvider):
    """Versioned envelope wrapper using an external 256-bit Master KEK (no raw DEKs stored in DB)."""

    def __init__(self, key_ring: dict[int, bytes], active_version: int = 1, key_id: str = "local-env-kek") -> None:
        if active_version not in key_ring:
            raise KmsError(f"Active KEK version {active_version} missing from key ring")
        for ver, raw in key_ring.items():
            if len(raw) != 32:
                raise KmsError(f"KEK version {ver} must be exactly 32 bytes (256-bit)")
        self._ring = dict(key_ring)
        self._active = int(active_version)
        self._key_id = str(key_id)

    @classmethod
    def from_env(cls) -> LocalEnvKekProvider | None:
        raw_b64 = os.environ.get("AUTOCA_MASTER_KEK_B64", "").strip()
        raw_hex = os.environ.get("AUTOCA_KEK_HEX", "").strip()
        if raw_b64 and raw_hex:
            raise KmsError("Set only one of AUTOCA_MASTER_KEK_B64 or AUTOCA_KEK_HEX")
        if not raw_b64 and not raw_hex:
            return None
        ver_s = os.environ.get("AUTOCA_MASTER_KEK_VERSION", "1").strip()
        if not (ver_s.isascii() and ver_s.isdigit()):
            raise KmsError("AUTOCA_MASTER_KEK_VERSION must be ASCII digits")
        ver = int(ver_s)
        key_id = os.environ.get("AUTOCA_KEK_ID", "").strip() or "local-env-kek"
        if raw_hex:
            if len(raw_hex) != 64 or not all(ch in "0123456789abcdefABCDEF" for ch in raw_hex):
                raise KmsError("AUTOCA_KEK_HEX must be exactly 64 ASCII hex chars (32 bytes)")
            if len(set(raw_hex.lower())) <= 2:
                raise KmsError("AUTOCA_KEK_HEX has dangerously low entropy")
            kek_bytes = bytes.fromhex(raw_hex)
            return cls({ver: kek_bytes}, active_version=ver, key_id=key_id)
        try:
            kek_bytes = base64.b64decode(raw_b64.encode("ascii"), validate=True)
        except (ValueError, UnicodeEncodeError) as exc:
            raise KmsError("Malformed base64 in AUTOCA_MASTER_KEK_B64") from exc
        if len(kek_bytes) == 32 and len(set(kek_bytes)) <= 2:
            raise KmsError("AUTOCA_MASTER_KEK_B64 has dangerously low entropy")
        return cls({ver: kek_bytes}, active_version=ver, key_id=key_id)

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def active_version(self) -> int:
        return self._active

    def add_version(self, version: int, kek_bytes: bytes, *, activate: bool = True) -> None:
        if len(kek_bytes) != 32:
            raise KmsError("New KEK must be 32 bytes (256-bit)")
        self._ring[int(version)] = kek_bytes
        if activate:
            self._active = int(version)

    def wrap_dek(self, dek: bytes, tenant_id: str) -> str:
        if len(dek) != 32:
            raise KmsError("DEK must be 32 bytes")
        aad = f"tenant:{tenant_id}:v{self._active}".encode("utf-8")
        blob = _gcm_wrap(self._ring[self._active], dek, aad)
        return f"KMS2:{self._active}:{blob}"

    def unwrap_dek(self, wrapped: str, tenant_id: str) -> bytes:
        if not wrapped.startswith(("KMS2:", "KMS1:")):
            raise KmsError("Unsupported wrapped DEK format")
        parts = wrapped.split(":", 2)
        if len(parts) != 3 or not parts[1].isascii() or not parts[1].isdigit():
            raise KmsError(f"Malformed {parts[0]} wrapped DEK")
        ver = int(parts[1])
        kek = self._ring.get(ver)
        if kek is None:
            raise KmsError(f"Unknown KEK version {ver}")
        aad = f"tenant:{tenant_id}:v{ver}".encode("utf-8")
        if parts[0] == "KMS2":
            return _gcm_unwrap(kek, parts[2], aad)
        return _legacy_etm1_unwrap(kek, parts[2], aad)

    def describe(self) -> dict[str, Any]:
        return {
            "provider": "LOCAL_ENV_KEK_ENVELOPE",
            "key_id": self._key_id,
            "active_version": self._active,
            "loaded_versions": sorted(self._ring.keys()),
            "cloud_kms_configured": False,
        }


class AwsKmsAdapterStub(KmsProvider):
    """Production AWS KMS adapter blueprint (NOT_CONFIGURED on localhost)."""

    def __init__(self, key_arn: str = "") -> None:
        self._arn = key_arn or os.environ.get("AUTOCA_KMS_KEY_ARN", "")

    @property
    def key_id(self) -> str:
        return self._arn or "UNCONFIGURED_AWS_KMS"

    @property
    def active_version(self) -> int:
        return 1

    def wrap_dek(self, dek: bytes, tenant_id: str) -> str:
        raise KmsError("AWS KMS adapter not configured — attach IAM role + boto3 kms client in production.")

    def unwrap_dek(self, wrapped: str, tenant_id: str) -> bytes:
        raise KmsError("AWS KMS adapter not configured — attach IAM role + boto3 kms client in production.")

    def describe(self) -> dict[str, Any]:
        return {
            "provider": "AWS_KMS_STUB",
            "key_id": self.key_id,
            "active_version": 1,
            "cloud_kms_configured": False,
            "status": "NOT_CONFIGURED",
        }


class OciVaultKmsAdapterStub(KmsProvider):
    """Production Oracle Cloud Infrastructure (OCI) Vault/KMS adapter blueprint (NOT_CONFIGURED on localhost)."""

    def __init__(self, key_ocid: str = "", crypto_endpoint: str = "") -> None:
        self._key_ocid = key_ocid or os.environ.get("AUTOCA_OCI_KMS_KEY_OCID", "")
        self._endpoint = crypto_endpoint or os.environ.get("AUTOCA_OCI_KMS_CRYPTO_ENDPOINT", "")

    @property
    def key_id(self) -> str:
        return self._key_ocid or "UNCONFIGURED_OCI_VAULT_KMS"

    @property
    def active_version(self) -> int:
        return 1

    def wrap_dek(self, dek: bytes, tenant_id: str) -> str:
        raise KmsError("OCI Vault KMS adapter not configured — attach Instance Principal / oci SDK + key OCID in production.")

    def unwrap_dek(self, wrapped: str, tenant_id: str) -> bytes:
        raise KmsError("OCI Vault KMS adapter not configured — attach Instance Principal / oci SDK + key OCID in production.")

    def describe(self) -> dict[str, Any]:
        return {
            "provider": "OCI_VAULT_KMS_STUB",
            "key_id": self.key_id,
            "crypto_endpoint_configured": bool(self._endpoint),
            "active_version": 1,
            "cloud_kms_configured": False,
            "status": "NOT_CONFIGURED",
        }
