"""Unit, HTTP, AuthZ & webhook security tests for autoca/backend/saas_billing.py."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import hmac
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.saas_billing import (  # noqa: E402
    LIVE_PAYMENTS_ENABLED,
    check_entitlement,
    compute_plan_invoice,
    compute_proration_credit,
    compute_saas_metrics,
    list_public_plans,
    verify_webhook_event,
)
from autoca.backend.server import create_server  # noqa: E402


class TestSaasBillingUnit(unittest.TestCase):
    def test_plans_and_invoices_are_decimal_and_live_off(self) -> None:
        self.assertFalse(LIVE_PAYMENTS_ENABLED)
        cat = list_public_plans()
        self.assertEqual(len(cat["plans"]), 6)
        self.assertFalse(cat["live_payments_enabled"])
        self.assertTrue(all(v is False for v in cat["claims"].values()))

        inv = compute_plan_invoice("DUKAAN_GST_ANNUAL", "ANNUAL")
        self.assertEqual(inv["taxable_value"], "2999.00")
        self.assertEqual(inv["gst_amount"], "539.82")
        self.assertEqual(inv["total_inr"], "3538.82")
        self.assertEqual(inv["gst_rate_status"], "NEEDS_VERIFICATION")
        self.assertFalse(inv["card_data_stored"])
        self.assertFalse(inv["live_payments_enabled"])

        for bad_rate in (Decimal("-0.01"), Decimal("1.5"), Decimal("NaN"), True, 0.18):  # not money
            with self.assertRaises(ValueError):
                compute_plan_invoice("PRO_ANNUAL", gst_rate=bad_rate)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            compute_plan_invoice("NO_SUCH_PLAN")

    def test_entitlements_proration_webhook_and_metrics(self) -> None:
        e1 = check_entitlement("FREE", "RETURNS_QUOTA", 2)
        self.assertFalse(e1["allowed"])
        self.assertEqual(e1["upgrade_to"], "PRO_ANNUAL")

        e2 = check_entitlement("FREE", "BULK_TRIAGE", 0)
        self.assertFalse(e2["allowed"])
        self.assertEqual(e2["upgrade_to"], "CA_STARTER_ANNUAL")

        e3 = check_entitlement("CA_FIRM_ANNUAL", "BULK_JOBS", 0)
        self.assertTrue(e3["allowed"])

        with self.assertRaises(ValueError):
            check_entitlement("FREE", "RETURNS_QUOTA", -1)

        pr = compute_proration_credit("PRO_ANNUAL", "ELITE_ANNUAL", 182, 365)
        self.assertEqual(pr["account_credit_inr"], "0.00")
        self.assertTrue(Decimal(pr["net_payable_inr"]) > Decimal("0.00"))
        self.assertTrue(pr["draft_only"])

        sec = b"synthetic_webhook_key_only"
        seen: set[str] = set()
        raw = json.dumps({"event_id": "evt_1", "type": "PAYMENT_SUCCEEDED"}).encode("utf-8")
        sig = hmac.new(sec, raw, hashlib.sha256).hexdigest()
        self.assertEqual(verify_webhook_event(sec, raw, "00" * 32, seen)["code"], "INVALID_SIGNATURE")
        self.assertEqual(verify_webhook_event(sec, raw, sig, seen)["code"], "VERIFIED")
        self.assertEqual(verify_webhook_event(sec, raw, sig, seen)["code"], "DUPLICATE_IGNORED")

        m_empty = compute_saas_metrics([], data_source="LIVE_LEDGER")
        self.assertEqual(m_empty["mrr_inr"], "0.00")
        self.assertEqual(m_empty["active_accounts"], 0)
        self.assertFalse(m_empty["projected"])

        m_demo = compute_saas_metrics([
            {"status": "ACTIVE", "plan_id": "DUKAAN_GST_ANNUAL", "billing_cycle": "MONTHLY"},
            {"status": "ACTIVE", "plan_id": "CA_FIRM_ANNUAL", "billing_cycle": "ANNUAL"},
            {"status": "CHURNED", "plan_id": "PRO_ANNUAL", "payment_failed": True, "refunded_inr": "100.00"},
        ], data_source="SYNTHETIC_DEMO")
        self.assertEqual(m_demo["active_accounts"], 2)
        self.assertEqual(m_demo["churned_accounts"], 1)
        self.assertEqual(m_demo["failed_payments"], 1)
        self.assertEqual(m_demo["refunded_inr"], "100.00")
        self.assertEqual(m_demo["mrr_inr"], "3298.92")  # 299.00 + 2999.92


class TestSaasBillingHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.store.close()
        cls.srv.registry.close()

    def _req(self, method: str, path: str, body: dict | None = None, cookie: str | None = None) -> tuple[int, dict, dict]:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {"Content-Type": "application/json", "X-Requested-With": "fetch"}
        if cookie:
            hdrs["Cookie"] = cookie
        c.request(method, path, body=json.dumps(body).encode("utf-8") if body is not None else None, headers=hdrs)
        r = c.getresponse()
        raw = r.read().decode("utf-8")
        rh = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        return r.status, rh, json.loads(raw)

    def test_public_endpoints_and_owner_only_metrics(self) -> None:
        st_p, _, dp = self._req("GET", "/api/v2/saas/plans")
        self.assertEqual(st_p, 200)
        self.assertEqual(len(dp["plans"]), 6)

        st_i, _, di = self._req("POST", "/api/v2/saas/invoice-preview", {"plan_id": "CA_STARTER_ANNUAL", "billing_cycle": "ANNUAL"})
        self.assertEqual(st_i, 200)
        self.assertEqual(di["invoice"]["total_inr"], "17698.82")

        st_e, _, de = self._req("POST", "/api/v2/saas/entitlement-check", {"plan_id": "FREE", "feature": "CLIENTS_QUOTA", "current_usage": 0})
        self.assertEqual(st_e, 200)
        self.assertFalse(de["entitlement"]["allowed"])

        # Anon -> 401
        st_anon, _, _ = self._req("GET", "/api/v2/saas/metrics")
        self.assertEqual(st_anon, 401)

        # Individual -> 403
        _, hi, _ = self._req("POST", "/api/v2/auth/register", {
            "email": "ind_saas@example.invalid",
            "password": "SyntheticPassword#123",
            "display_name": "Ind",
            "account_kind": "INDIVIDUAL",
        })
        ck_ind = hi["set-cookie"].split(";", 1)[0]
        self.assertEqual(self._req("GET", "/api/v2/saas/metrics", cookie=ck_ind)[0], 403)

        # Firm Owner -> 200 with honest zero live metrics
        _, hf, _ = self._req("POST", "/api/v2/auth/register", {
            "email": "owner_saas@example.invalid",
            "password": "SyntheticPassword#123",
            "display_name": "Firm",
            "account_kind": "FIRM",
        })
        ck_firm = hf["set-cookie"].split(";", 1)[0]
        st_ok, _, dm = self._req("GET", "/api/v2/saas/metrics", cookie=ck_firm)
        self.assertEqual(st_ok, 200)
        self.assertEqual(dm["metrics"]["data_source"], "LIVE_LEDGER")
        self.assertEqual(dm["metrics"]["mrr_inr"], "0.00")


if __name__ == "__main__":
    unittest.main()
