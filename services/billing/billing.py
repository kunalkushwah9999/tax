"""Billing, plans, GST-ready draft invoices & fake payment adapter (WP C12).

Zero live payment gateway calls, zero card data stored, Decimal money only.
GST rate is a parameter marked NEEDS_VERIFICATION (H-4/H-5 pending).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
from typing import Any

LIVE_PAYMENTS_ENABLED = False
GST_RATE_STATUS = "NEEDS_VERIFICATION"  # Verify HSN/SAC & GST registration with CA/lawyer (H-4/H-5)

PLANS: dict[str, dict[str, Any]] = {
    "FREE": {"price_inr": Decimal("0.00"), "max_returns": 2, "max_clients": 0},
    "INDIVIDUAL": {"price_inr": Decimal("499.00"), "max_returns": 5, "max_clients": 0},
    "CA_FIRM": {"price_inr": Decimal("2999.00"), "max_returns": 200, "max_clients": 100},
}


def _money(val: Decimal) -> str:
    return f"{val.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def compute_draft_invoice(plan_id: str, *, gst_rate: Decimal = Decimal("0.18"), sac: str = "998314") -> dict[str, Any]:
    if plan_id not in PLANS:
        raise ValueError(f"UNKNOWN_PLAN: {plan_id}")
    if isinstance(gst_rate, bool) or not isinstance(gst_rate, Decimal) or gst_rate < Decimal("0") or gst_rate > Decimal("1"):
        raise ValueError("INVALID_GST_RATE: must be Decimal in [0, 1]")
    if not isinstance(sac, str) or not sac.isdigit():
        raise ValueError("INVALID_SAC: digits only")
    base = PLANS[plan_id]["price_inr"]
    tax = (base * gst_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = base + tax
    return {
        "draft_only": True,
        "live_payment_released": False,
        "plan_id": plan_id,
        "sac": sac,
        "gst_rate_status": GST_RATE_STATUS,
        "taxable_value": _money(base),
        "gst_amount": _money(tax),
        "total_inr": _money(total),
        "card_data_stored": False,
    }


def sign_webhook(secret: bytes, payload: bytes) -> str:
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


class FakePaymentGateway:
    """Idempotent deterministic fake gateway with HMAC webhook & replay protection."""

    def __init__(self, webhook_secret: bytes) -> None:
        self._secret = webhook_secret
        self._seen_events: set[str] = set()
        self.orders: dict[str, str] = {}  # order_id -> CREATED | PAID | REFUNDED

    def create_order(self, order_id: str) -> str:
        if order_id in self.orders:
            return self.orders[order_id]
        self.orders[order_id] = "CREATED"
        return "CREATED"

    def handle_webhook(self, payload: bytes, signature_hex: str) -> dict[str, Any]:
        if not isinstance(payload, (bytes, bytearray)) or not isinstance(signature_hex, str):
            return {"ok": False, "code": "INVALID_SIGNATURE"}
        expected = sign_webhook(self._secret, bytes(payload))
        if not hmac.compare_digest(expected, signature_hex):
            return {"ok": False, "code": "INVALID_SIGNATURE"}
        try:
            evt = json.loads(bytes(payload).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {"ok": False, "code": "INVALID_PAYLOAD"}
        if not isinstance(evt, dict):
            return {"ok": False, "code": "INVALID_PAYLOAD"}
        eid = evt.get("event_id")
        oid = evt.get("order_id")
        kind = evt.get("type")
        if not all(isinstance(x, str) and x.strip() for x in (eid, oid, kind)):
            return {"ok": False, "code": "INVALID_PAYLOAD"}
        if eid in self._seen_events:
            return {"ok": True, "code": "DUPLICATE_IGNORED", "event_id": eid}
        cur = self.orders.get(oid)
        if cur is None:
            return {"ok": False, "code": "UNKNOWN_ORDER"}
        if kind == "PAYMENT_SUCCEEDED":
            if cur == "CREATED":
                self.orders[oid] = "PAID"
            elif cur == "PAID":
                self._seen_events.add(eid)
                return {"ok": True, "code": "ALREADY_PAID", "event_id": eid, "state": cur}
            elif cur == "REFUNDED":
                self._seen_events.add(eid)
                return {"ok": True, "code": "OUT_OF_ORDER_IGNORED", "state": cur}
        elif kind == "REFUND_SUCCEEDED":
            if cur != "PAID":
                return {"ok": False, "code": "INVALID_STATE_TRANSITION", "state": cur}
            self.orders[oid] = "REFUNDED"
        else:
            return {"ok": False, "code": "UNSUPPORTED_EVENT"}
        self._seen_events.add(eid)
        return {"ok": True, "code": "APPLIED", "event_id": eid, "state": self.orders[oid]}
