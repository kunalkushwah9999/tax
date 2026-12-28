"""Tests for WP C03 fake notification sender, anti-phishing footer, and single-use backup codes."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

DIR = Path(__file__).resolve().parent
if str(DIR) not in sys.path:
    sys.path.insert(0, str(DIR))

from mailer import (  # noqa: E402
    ANTI_PHISHING_EN,
    ANTI_PHISHING_HI,
    FakeNotificationSender,
    RESET_GENERIC_MSG,
    consume_backup_code,
    generate_backup_codes,
)


class NotificationTests(unittest.TestCase):
    def test_fake_sender_masks_recipient_and_appends_footer(self) -> None:
        s = FakeNotificationSender()
        r1 = s.send_email(to_email="alice@example.invalid", subject="Reset", body=RESET_GENERIC_MSG, lang="en")
        r2 = s.send_email(to_email="bob@example.invalid", subject="Reset", body=RESET_GENERIC_MSG, lang="hi")
        self.assertEqual(r1["to_masked"], "a***@example.invalid")
        self.assertIn(ANTI_PHISHING_EN, s.outbox[0].body)
        self.assertIn(ANTI_PHISHING_HI, s.outbox[1].body)
        self.assertNotIn("alice@example.invalid", s.outbox[0].to_masked)
        self.assertEqual(r2["provider"], "FAKE")

    def test_totp_backup_codes_are_single_use(self) -> None:
        plain, hashes = generate_backup_codes(4)
        ok1, rem1 = consume_backup_code(plain[0], hashes)
        self.assertTrue(ok1)
        self.assertEqual(len(rem1), 3)
        ok2, rem2 = consume_backup_code(plain[0], rem1)
        self.assertFalse(ok2)
        self.assertEqual(len(rem2), 3)
        ok_ws, rem_ws = consume_backup_code(f"  {plain[1].lower()}  ", rem1)
        self.assertTrue(ok_ws)
        self.assertEqual(len(rem_ws), 2)
        ok_empty, rem_empty = consume_backup_code("   ", rem_ws)
        self.assertFalse(ok_empty)
        self.assertEqual(len(rem_empty), 2)
        ok_nonstr, rem_nonstr = consume_backup_code(None, rem_ws)  # type: ignore[arg-type]
        self.assertFalse(ok_nonstr)
        self.assertEqual(len(rem_nonstr), 2)
        with self.assertRaises(ValueError):
            generate_backup_codes(0)
        with self.assertRaises(ValueError):
            generate_backup_codes(25)
        self.assertEqual(s_mask := FakeNotificationSender().send_email(to_email="bad", subject="S", body="B")["to_masked"], "***")


if __name__ == "__main__":
    unittest.main()
