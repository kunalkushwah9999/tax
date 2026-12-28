"""Tests for WP C12 billing/fake gateway (HMAC, replay, out-of-order, Decimal GST)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

DIR = Path(__file__).resolve().parent
if str(DIR) not in sys.path:
    sys.path.insert(0, str(DIR))

from billing import FakePaymentGateway, LIVE_PAYMENTS_ENABLED, compute_draft_invoice, sign_webhook  # noqa: E402


class BillingTests(unittest.TestCase):
    def test_live_payments_disabled_and_decimal_invoice(self) -> None:
        self.assertFalse(LIVE_PAYMENTS_ENABLED)
        inv = compute_draft_invoice("INDIVIDUAL")
        self.assertEqual(inv["taxable_value"], "499.00")
        self.assertEqual(inv["gst_amount"], "89.82")
        self.assertEqual(inv["total_inr"], "588.82")
        self.assertEqual(inv["gst_rate_status"], "NEEDS_VERIFICATION")
        self.assertFalse(inv["live_payment_released"])
        self.assertFalse(inv["card_data_stored"])

    def test_webhook_signature_replay_and_out_of_order(self) -> None:
        sec = b"synthetic_test_secret_only"
        gw = FakePaymentGateway(sec)
        gw.create_order("ord_1")

        def send(evt: dict) -> dict:
            raw = json.dumps(evt).encode("utf-8")
            return gw.handle_webhook(raw, sign_webhook(sec, raw))

        raw_bad = json.dumps({"event_id": "e0", "order_id": "ord_1", "type": "PAYMENT_SUCCEEDED"}).encode("utf-8")
        self.assertEqual(gw.handle_webhook(raw_bad, "00" * 32)["code"], "INVALID_SIGNATURE")

        self.assertEqual(send({"event_id": "e1", "order_id": "ord_1", "type": "REFUND_SUCCEEDED"})["code"], "INVALID_STATE_TRANSITION")
        self.assertEqual(send({"event_id": "e2", "order_id": "ord_1", "type": "PAYMENT_SUCCEEDED"})["state"], "PAID")
        self.assertEqual(send({"event_id": "e2", "order_id": "ord_1", "type": "PAYMENT_SUCCEEDED"})["code"], "DUPLICATE_IGNORED")
        self.assertEqual(send({"event_id": "e3", "order_id": "ord_1", "type": "REFUND_SUCCEEDED"})["state"], "REFUNDED")
        self.assertEqual(send({"event_id": "e4", "order_id": "ord_1", "type": "PAYMENT_SUCCEEDED"})["code"], "OUT_OF_ORDER_IGNORED")


if __name__ == "__main__":
    unittest.main()
