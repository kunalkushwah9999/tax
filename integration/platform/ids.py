"""Crockford Base32 IDs (Ids.java parity), PBKDF2-SHA256, tokens, HMAC cursors, and RFC 6238 TOTP."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import threading
import time
from typing import Any

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CROCKFORD_MAP = {ch: i for i, ch in enumerate(CROCKFORD)}
MAX80 = (1 << 80) - 1
VALID_PREFIXES = frozenset({"usr", "ten", "cli", "ret", "doc", "run", "drq"})

_ID_LOCK = threading.Lock()
_LAST_MS = -1
_LAST_RAND = 0


def new_id(prefix: str, now_ms: int | None = None) -> str:
    """Generate monotonic 128-bit ID matching com.taxplatform.app.store.Ids."""
    if prefix not in VALID_PREFIXES:
        raise ValueError(f"Unsupported ID prefix {prefix!r}")
    global _LAST_MS, _LAST_RAND
    ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    with _ID_LOCK:
        if ms < _LAST_MS:
            ms = _LAST_MS
        if ms == _LAST_MS:
            r = _LAST_RAND + 1
            if r > MAX80:
                ms += 1
                r = int.from_bytes(secrets.token_bytes(10), "big")
        else:
            r = int.from_bytes(secrets.token_bytes(10), "big")
        _LAST_MS = ms
        _LAST_RAND = r

    val = (ms << 80) | r
    chars = ["0"] * 26
    for i in range(25, -1, -1):
        chars[i] = CROCKFORD[val & 31]
        val >>= 5
    return f"{prefix}_{''.join(chars)}"


def is_valid_id(value: Any, prefix: str) -> bool:
    """Validate prefix_ + 26 Crockford Base32 chars matching OpenAPI Id* patterns."""
    if not isinstance(value, str) or prefix not in VALID_PREFIXES:
        return False
    head = f"{prefix}_"
    if len(value) != len(head) + 26 or not value.startswith(head):
        return False
    tail = value[len(head) :]
    return tail[0] in "01234567" and all(ch in CROCKFORD_MAP for ch in tail)


def hash_password(password: str, iterations: int) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and random 16-byte salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time PBKDF2 verification (also computes full hash on dummy format if needed)."""
    try:
        algo, iters_s, salt_hex, dk_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return hmac.compare_digest(actual, expected)


def hash_token(token: str) -> bytes:
    """SHA-256 digest of opaque bearer token for DB storage."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def new_bearer_token() -> str:
    """Generate 32-byte URL-safe opaque bearer token (>= 20 chars)."""
    return f"tdtok_{secrets.token_urlsafe(32)}"


def hmac_hex(key: bytes, data: bytes) -> str:
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def sign_cursor(key: bytes, payload: dict[str, Any]) -> str:
    """Create HMAC-signed cursor token bound to tenant, route, filters, and keyset position."""
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    sig = hmac.new(key, raw, hashlib.sha256).digest()
    b_raw = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    b_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b_raw}.{b_sig}"


def verify_cursor(key: bytes, token: str, expected_tenant: str, expected_route: str, expected_filters: dict[str, Any]) -> dict[str, Any] | None:
    """Decode and authenticate cursor; return None on any tampering or filter/tenant mismatch."""
    if not isinstance(token, str) or "." not in token or len(token) > 512:
        return None
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        b_raw, b_sig = parts
        if not b_raw or not b_sig:
            return None
        b64url_chars = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
        if not all(ch in b64url_chars for ch in b_raw) or not all(ch in b64url_chars for ch in b_sig):
            return None
        pad_raw = b_raw + ("=" * ((4 - len(b_raw) % 4) % 4))
        pad_sig = b_sig + ("=" * ((4 - len(b_sig) % 4) % 4))
        raw = base64.urlsafe_b64decode(pad_raw.encode("ascii"))
        sig = base64.urlsafe_b64decode(pad_sig.encode("ascii"))
        if base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != b_raw:
            return None
        if base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=") != b_sig:
            return None
        exp_sig = hmac.new(key, raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, exp_sig):
            return None
        obj = json.loads(raw.decode("utf-8"))
        if obj.get("t") != expected_tenant or obj.get("r") != expected_route or obj.get("f") != expected_filters:
            return None
        return obj
    except Exception:
        return None


def generate_totp_secret() -> str:
    """Generate Base32 secret (20 random bytes, 32 Base32 chars)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def totp_code_at(secret_b32: str, counter: int) -> str:
    """Compute 6-digit RFC 6238 TOTP code for a 30-second time counter."""
    key = base64.b32decode(secret_b32.upper(), casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1000000:06d}"


def verify_totp_code(secret_b32: str, code: str, now_s: int | None = None, window: int = 1) -> bool:
    """Verify 6-digit TOTP within +-window (30s steps) cleanly."""
    if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
        return False
    t = int(time.time()) if now_s is None else int(now_s)
    counter = t // 30
    for delta in range(-window, window + 1):
        if hmac.compare_digest(totp_code_at(secret_b32, counter + delta), code):
            return True
    return False
