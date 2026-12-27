"""KeyProvider interface, FileKeyProvider (0600 env path), and CloudKms hook (WP C04).

IMPORTANT: Python stdlib has NO AES cipher. This module NEVER hand-rolls AES
or XOR ciphers. It provides:
- Versioned symmetric key custody & HMAC integrity / blind-index hashing (`hmac-sha256`).
- FileKeyProvider enforcing mode 0600 and refusing key paths inside the repo.
- CloudKmsProvider hook raising NOT_CONFIGURED until AWS/GCP KMS SDK is approved.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat


class KeyProviderError(RuntimeError):
    """Raised on insecure permissions, missing key, or unconfigured KMS."""


@dataclass(frozen=True)
class KeyRecord:
    version: int
    material: bytes


class FileKeyProvider:
    """Single-VM file-based keyring stored outside the repository with mode 0600."""

    def __init__(self, key_path: Path, *, repo_root: Path | None = None) -> None:
        self.key_path = key_path.resolve()
        if repo_root is not None:
            rr = repo_root.resolve()
            if rr == self.key_path or rr in self.key_path.parents:
                raise KeyProviderError("KEY_INSIDE_REPO_FORBIDDEN")
        if not self.key_path.exists():
            raise KeyProviderError(f"KEY_FILE_MISSING: {self.key_path}")
        mode = stat.S_IMODE(os.stat(self.key_path).st_mode)
        if mode & 0o077:
            raise KeyProviderError(f"INSECURE_KEY_MODE: {oct(mode)} (must be 0600)")
        self._load()

    def _load(self) -> None:
        raw = json.loads(self.key_path.read_text(encoding="utf-8"))
        self.active_version = int(raw["active_version"])
        self._keys: dict[int, bytes] = {int(k): bytes.fromhex(v) for k, v in raw["keys"].items()}
        if self.active_version not in self._keys:
            raise KeyProviderError("ACTIVE_KEY_VERSION_MISSING")

    def active_key(self) -> KeyRecord:
        return KeyRecord(version=self.active_version, material=self._keys[self.active_version])

    def get_key(self, version: int) -> KeyRecord:
        if version not in self._keys:
            raise KeyProviderError(f"UNKNOWN_KEY_VERSION: {version}")
        return KeyRecord(version=version, material=self._keys[version])

    def compute_hmac(self, data: bytes, *, version: int | None = None) -> tuple[int, str]:
        rec = self.active_key() if version is None else self.get_key(version)
        return rec.version, hmac.new(rec.material, data, hashlib.sha256).hexdigest()

    def verify_hmac(self, data: bytes, mac_hex: str, *, version: int) -> bool:
        _, calc = self.compute_hmac(data, version=version)
        return hmac.compare_digest(calc, mac_hex)

    def rotate(self) -> int:
        next_v = max(self._keys.keys()) + 1
        self._keys[next_v] = secrets.token_bytes(32)
        self.active_version = next_v
        payload = {"active_version": next_v, "keys": {str(k): v.hex() for k, v in sorted(self._keys.items())}}
        tmp = self.key_path.with_suffix(".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(tmp, self.key_path)
        return next_v


class CloudKmsProvider:
    """Placeholder interface for future AWS/GCP KMS envelope encryption (H-5)."""

    def __init__(self, key_arn_env: str = "TAXDESK_KMS_KEY_ARN") -> None:
        self.key_arn_env = key_arn_env

    def active_key(self) -> KeyRecord:
        raise KeyProviderError(f"CLOUD_KMS_NOT_CONFIGURED (env {self.key_arn_env} / H-5 pending)")
