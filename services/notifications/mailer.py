"""Identity notification interface, fake sender, anti-phishing & TOTP backup codes (WP C03).

Zero real emails/SMS sent; SMTP credentials must come from environment variables only (H-5).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import secrets
from typing import Any

ANTI_PHISHING_EN = "TaxDesk/LowTax will never ask for your e-filing password or OTP over phone or chat."
ANTI_PHISHING_HI = "TaxDesk/LowTax kabhi bhi phone ya chat par aapka e-filing password ya OTP nahi maangega."
RESET_GENERIC_MSG = "If that email is registered, a recovery notice will arrive shortly."


@dataclass
class SentMessage:
    to_masked: str
    subject: str
    body: str


class FakeNotificationSender:
    """In-memory notification sink for tests (zero outbound network)."""

    def __init__(self) -> None:
        self.outbox: list[SentMessage] = []

    def send_email(self, *, to_email: str, subject: str, body: str, lang: str = "en") -> dict[str, Any]:
        footer = ANTI_PHISHING_HI if lang == "hi" else ANTI_PHISHING_EN
        local, sep, dom = str(to_email or "").strip().partition("@")
        masked = (local[:1] + "***@" + dom) if (sep and dom) else "***"
        self.outbox.append(SentMessage(to_masked=masked, subject=subject, body=f"{body}\n\n--\n{footer}"))
        return {"ok": True, "provider": "FAKE", "to_masked": masked}


def generate_backup_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Return (plaintext_once, sha256_hashes) for single-use TOTP recovery codes."""
    if isinstance(count, bool) or not isinstance(count, int) or count < 1 or count > 20:
        raise ValueError("count must be an integer between 1 and 20")
    plain = [secrets.token_hex(4).upper() for _ in range(count)]
    hashes = [hashlib.sha256(c.encode("ascii")).hexdigest() for c in plain]
    return plain, hashes


def consume_backup_code(code: str, stored_hashes: list[str]) -> tuple[bool, list[str]]:
    if not isinstance(code, str) or not code.strip():
        return False, list(stored_hashes)
    cand = hashlib.sha256(code.strip().upper().encode("ascii")).hexdigest()
    for idx, h in enumerate(stored_hashes):
        if hmac.compare_digest(cand, h):
            return True, stored_hashes[:idx] + stored_hashes[idx + 1:]
    return False, list(stored_hashes)
