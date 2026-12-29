"""Stdlib-only RFC 6238 TOTP 2FA and single-use backup recovery codes (zero external deps)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

TOTP_PERIOD_S = 30
TOTP_DIGITS = 6
_BACKUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_totp_secret(nbytes: int = 20) -> str:
    """Return unpadded uppercase Base32 CSPRNG secret (160-bit default)."""
    if nbytes < 16:
        raise ValueError("TOTP secret must be at least 16 bytes")
    return base64.b32encode(secrets.token_bytes(nbytes)).decode("ascii").rstrip("=")


def _decode_b32(secret_b32: str) -> bytes:
    clean = str(secret_b32 or "").strip().replace(" ", "").upper()
    if not clean:
        raise ValueError("Empty TOTP secret")
    pad = (-len(clean)) % 8
    return base64.b32decode(clean + ("=" * pad), casefold=False)


def totp_code(secret_b32: str, *, for_time: int | None = None, period: int = TOTP_PERIOD_S, digits: int = TOTP_DIGITS) -> str:
    """Compute RFC 6238 HMAC-SHA1 TOTP code."""
    key = _decode_b32(secret_b32)
    ts = int(time.time()) if for_time is None else int(for_time)
    step = ts // period
    msg = struct.pack(">Q", step)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    truncated = struct.unpack(">I", digest[off : off + 4])[0] & 0x7FFFFFFF
    return str(truncated % (10 ** digits)).zfill(digits)


def verify_totp_code(
    secret_b32: str,
    code: str,
    *,
    last_step: int = 0,
    window: int = 1,
    for_time: int | None = None,
    period: int = TOTP_PERIOD_S,
) -> tuple[bool, int]:
    """Constant-time RFC 6238 check with strict monotonic replay protection (step > last_step)."""
    cand = str(code or "").strip().replace(" ", "").replace("-", "")
    if len(cand) != TOTP_DIGITS or not cand.isascii() or not cand.isdigit():
        return False, 0
    ts = int(time.time()) if for_time is None else int(for_time)
    cur_step = ts // period
    key = _decode_b32(secret_b32)
    matched_step = 0
    ok = False
    for delta in range(-window, window + 1):
        step = cur_step + delta
        if step < 0:
            continue
        msg = struct.pack(">Q", step)
        digest = hmac.new(key, msg, hashlib.sha1).digest()
        off = digest[-1] & 0x0F
        truncated = struct.unpack(">I", digest[off : off + 4])[0] & 0x7FFFFFFF
        expected = str(truncated % (10 ** TOTP_DIGITS)).zfill(TOTP_DIGITS)
        if hmac.compare_digest(expected, cand):
            matched_step = step
            ok = True
    if not ok or matched_step <= int(last_step):
        return False, 0
    return True, matched_step


def build_otpauth_uri(secret_b32: str, account_email: str, *, issuer: str = "ReduceTaxPe") -> str:
    """Build standard otpauth:// URI for authenticator apps (Google Authenticator, Authy, etc.)."""
    iss = str(issuer or "ReduceTaxPe").strip()
    acct = str(account_email or "user").strip()
    label = quote(f"{iss}:{acct}", safe=":")
    return f"otpauth://totp/{label}?secret={quote(secret_b32)}&issuer={quote(iss)}&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_PERIOD_S}"


def _hash_backup(norm_code: str, salt_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(salt_hex) + b":" + norm_code.encode("ascii")).hexdigest()


def generate_backup_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Generate single-use recovery codes and salted SHA-256 hashes (only hashes stored)."""
    plain: list[str] = []
    hashed: list[str] = []
    for _ in range(max(1, min(16, int(count)))):
        raw = "".join(secrets.choice(_BACKUP_ALPHABET) for _ in range(8))
        plain.append(f"{raw[:4]}-{raw[4:]}")
        salt = secrets.token_bytes(16).hex()
        hashed.append(f"{salt}:{_hash_backup(raw, salt)}")
    return plain, hashed


def consume_backup_code(code: str, stored_hashes: list[str]) -> tuple[bool, list[str]]:
    """Verify and atomically remove a matching backup code hash (constant-time scan)."""
    norm = str(code or "").strip().upper().replace("-", "").replace(" ", "")
    if len(norm) != 8 or not norm.isascii() or not norm.isalnum():
        return False, list(stored_hashes)
    matched_idx = -1
    for i, entry in enumerate(stored_hashes):
        salt_hex, sep, exp_hex = str(entry).partition(":")
        if not sep or len(salt_hex) != 32 or len(exp_hex) != 64:
            continue
        try:
            got_hex = _hash_backup(norm, salt_hex)
        except ValueError:
            continue
        if hmac.compare_digest(got_hex, exp_hex) and matched_idx == -1:
            matched_idx = i
    if matched_idx == -1:
        return False, list(stored_hashes)
    return True, [h for j, h in enumerate(stored_hashes) if j != matched_idx]
