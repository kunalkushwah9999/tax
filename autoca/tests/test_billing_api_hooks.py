"""Adversarial & lifecycle tests for fail-closed Razorpay billing API, orders, verify & webhooks."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402

SYNTH_KEY_ID = "rzp_test_synth00001"
SYNTH_KEY_SEC = "synth-unit-key-secret-value-001"
SYNTH_WH_SEC = "synth-unit-webhook-secret-value-001"

LIVE_ENV = {
    "LIVE_PAYMENTS_ENABLED": "true",
    "PG_PROVIDER": "razorpay",
    "PG_KEY_ID": SYNTH_KEY_ID,
    "PG_KEY_SECRET": SYNTH_KEY_SEC,
    "PG_WEBHOOK_SECRET": SYNTH_WH_SEC,
}


def _http(port: int, method: str, path: str, body: dict | bytes | None = None, headers: dict[str, str] | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = dict(headers or {})
    if isinstance(body, (bytes, bytearray)):
        raw = bytes(body)
    elif body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    else:
        raw = b""
    if method in ("POST", "PUT", "PATCH") and "X-Requested-With" not in hdrs and "skip_csrf" not in hdrs:
        hdrs["X-Requested-With"] = "AutoCA"
    hdrs.pop("skip_csrf", None)
    conn.request(method, path, body=raw if (raw or method in ("POST", "PUT", "PATCH")) else None, headers=hdrs)
    r = conn.getresponse()
    out = r.read()
    rh = {k.lower(): v for k, v in r.getheaders()}
    conn.close()
    return r.status, (json.loads(out.decode("utf-8")) if out else None), rh


class TestBillingApiHooksSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._td.name) / "bill.db")
        self.srv = create_server(host="127.0.0.1", port=0, db_path=self.db_path, pool_size=1, pbkdf2_iterations=1000, secure_cookies=False)
        self.port = self.srv.server_address[1]
        self.counter = 0

        def _fake_opener(req, _timeout):
            self.counter += 1
            payload = json.loads(req.data.decode("utf-8"))
            self.last_pg_req = payload
            return 200, json.dumps({"id": f"order_synth_{self.counter:04d}", "amount": payload["amount"], "currency": "INR"}).encode("utf-8")

        self.srv.pg_http_opener = _fake_opener
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()

        # Register Firm A owner, Staff A, Firm B owner
        _, _, hA = _http(self.port, "POST", "/api/v2/auth/register", {
            "email": "billA@example.invalid", "password": "Synthetic" + "BillA#999",
            "display_name": "Bill Firm A", "account_kind": "FIRM",
        }, {"X-Auth-Mode": "bearer"})
        self.tokA = hA["x-session-token"]
        self.ckA = hA["set-cookie"].split(";", 1)[0]
        _http(self.port, "POST", "/api/v2/firm/staff", {
            "email": "staffB@example.invalid", "password": "Synthetic" + "StaffB#99", "display_name": "Staff B",
        }, {"Authorization": f"Bearer {self.tokA}"})
        _, _, hS = _http(self.port, "POST", "/api/v2/auth/login", {
            "email": "staffB@example.invalid", "password": "Synthetic" + "StaffB#99",
        }, {"X-Auth-Mode": "bearer"})
        self.tokS = hS["x-session-token"]
        _, _, hB = _http(self.port, "POST", "/api/v2/auth/register", {
            "email": "billB@example.invalid", "password": "Synthetic" + "BillB#999",
            "display_name": "Bill Firm B", "account_kind": "FIRM",
        }, {"X-Auth-Mode": "bearer"})
        self.tokB = hB["x-session-token"]

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.srv.registry.close()
        self.srv.store.close()
        self._td.cleanup()

    def test_01_fail_closed_when_flag_off_or_creds_missing(self) -> None:
        with patch.dict(os.environ, {"LIVE_PAYMENTS_ENABLED": "false"}, clear=False):
            st, d, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 503)
            self.assertFalse(d["external_call_made"])
            self.assertEqual(self.counter, 0)
            st_w, dw, _ = _http(self.port, "POST", "/api/v2/saas/webhook", b'{"event_id":"e0"}', {"Content-Type": "application/json", "X-Razorpay-Signature": "0" * 64})
            self.assertEqual(st_w, 503)
            self.assertEqual(dw["code"], "LIVE_FLAG_DISABLED")
        with patch.dict(os.environ, {"LIVE_PAYMENTS_ENABLED": "true", "PG_WEBHOOK_SECRET": "REPLACE_WITH_SECRET", "PG_KEY_ID": "", "PG_KEY_SECRET": ""}, clear=False):
            st, d, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 503)
            self.assertEqual(d["code"], "CREDENTIALS_REQUIRED")
            st_w, dw, _ = _http(self.port, "POST", "/api/v2/saas/webhook", b'{"event_id":"e1"}', {"Content-Type": "application/json", "X-Razorpay-Signature": "0" * 64})
            self.assertEqual(st_w, 503)
            self.assertEqual(dw["code"], "CREDENTIALS_REQUIRED")

    def test_02_tamper_price_free_plan_rbac_csrf_and_no_secret_leak(self) -> None:
        with patch.dict(os.environ, LIVE_ENV, clear=False):
            # Caller trying to forge Rs 1.00 price MUST fail 422
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "CA_FIRM_ANNUAL", "billing_cycle": "ANNUAL", "amount": "1.00"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 422)
            # FREE plan cannot create paid order
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "FREE", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 422)
            # STAFF blocked 403
            st, _, _ = _http(self.port, "GET", "/api/v2/saas/orders", headers={"Authorization": f"Bearer {self.tokS}"})
            self.assertEqual(st, 403)
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL"}, {"Authorization": f"Bearer {self.tokS}"})
            self.assertEqual(st, 403)
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": "x", "pg_payment_id": "y", "signature": "0" * 64}, {"Authorization": f"Bearer {self.tokS}"})
            self.assertEqual(st, 403)
            # Cookie mutation missing CSRF header blocked 403
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL"}, {"Cookie": self.ckA, "skip_csrf": "1"})
            self.assertEqual(st, 403)
            # Valid order uses exact server-side INR 999 + 18% GST = 1178.82 = 117882 paise & never leaks secrets
            st, d, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 201)
            self.assertEqual(self.last_pg_req["amount"], 117882)
            self.assertEqual(d["order"]["total_paise"], 117882)
            self.assertEqual(d["checkout"]["key_id"], SYNTH_KEY_ID)
            self.assertFalse(d["card_data_stored"])
            raw_json = json.dumps(d)
            self.assertNotIn(SYNTH_KEY_SEC, raw_json)
            self.assertNotIn(SYNTH_WH_SEC, raw_json)

    def test_03_signature_verify_idor_and_idempotency(self) -> None:
        with patch.dict(os.environ, LIVE_ENV, clear=False):
            _, od, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            pg_oid = od["order"]["pg_order_id"]
            pg_pid = "pay_synth_0001"
            good_sig = hmac.new(SYNTH_KEY_SEC.encode("utf-8"), f"{pg_oid}|{pg_pid}".encode("utf-8"), hashlib.sha256).hexdigest()

            # Forged signature -> 401
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": pg_oid, "pg_payment_id": pg_pid, "signature": "a" * 64}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 401)
            # Cross-tenant IDOR (Firm B has valid sig for Firm A's order) -> 404
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": pg_oid, "pg_payment_id": pg_pid, "signature": good_sig}, {"Authorization": f"Bearer {self.tokB}"})
            self.assertEqual(st, 404)
            # Owner A verifies -> PAID (idempotent repeat stays PAID)
            st1, v1, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": pg_oid, "pg_payment_id": pg_pid, "signature": good_sig}, {"Authorization": f"Bearer {self.tokA}"})
            st2, v2, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": pg_oid, "pg_payment_id": pg_pid, "signature": good_sig}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual((st1, st2), (200, 200))
            self.assertEqual((v1["order"]["status"], v2["order"]["status"]), ("PAID", "PAID"))
            # Live metrics accurately report 1 active paid account
            _, met, _ = _http(self.port, "GET", "/api/v2/saas/metrics", headers={"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(met["metrics"]["active_accounts"], 1)

    def test_04_webhook_hmac_amount_guard_monotonic_fsm_restart_replay_and_dpdp_erase(self) -> None:
        with patch.dict(os.environ, LIVE_ENV, clear=False):
            _, od, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "CA_FIRM_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            pg_oid = od["order"]["pg_order_id"]
            total_p = od["order"]["total_paise"]

            def _send_wh(payload_dict: dict, *, eid: str | None = None, sig_override: str | None = None):
                raw = json.dumps(payload_dict).encode("utf-8")
                sig = sig_override if sig_override is not None else hmac.new(SYNTH_WH_SEC.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                hdrs = {"Content-Type": "application/json", "X-Razorpay-Signature": sig}
                if eid:
                    hdrs["X-Razorpay-Event-Id"] = eid
                return _http(self.port, "POST", "/api/v2/saas/webhook", raw, hdrs)

            # 1. Forged signature rejected 401
            st, _, _ = _send_wh({"event_id": "ev_bad", "type": "payment.captured", "order_id": pg_oid}, sig_override="f" * 64)
            self.assertEqual(st, 401)
            # 2. Invalid CREATED -> REFUNDED refused
            st, r_inv, _ = _send_wh({"event_id": "ev_ref_early", "type": "refund.processed", "order_id": pg_oid})
            self.assertEqual(st, 200)
            self.assertEqual(r_inv["code"], "INVALID_STATE_TRANSITION")
            # 3. Underpayment attack (amount = 100 paise instead of total_p!) refused
            st, r_amt, _ = _send_wh({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"id": "pay_low", "order_id": pg_oid, "amount": 100, "currency": "INR"}}},
            }, eid="ev_underpay")
            self.assertEqual(st, 200)
            self.assertEqual(r_amt["code"], "AMOUNT_MISMATCH")
            # 4. Wrong currency attack (USD instead of INR) refused
            st, r_cur, _ = _send_wh({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"id": "pay_usd", "order_id": pg_oid, "amount": total_p, "currency": "USD"}}},
            }, eid="ev_usd")
            self.assertEqual(st, 200)
            self.assertEqual(r_cur["code"], "CURRENCY_MISMATCH")
            # 5. Valid Razorpay native nested payment.captured marks PAID
            st, r_ok, _ = _send_wh({
                "event": "payment.captured",
                "payload": {"payment": {"entity": {"id": "pay_real_1", "order_id": pg_oid, "amount": total_p, "currency": "INR"}}},
            }, eid="ev_cap_1")
            self.assertEqual(st, 200)
            self.assertEqual((r_ok["code"], r_ok["state"]), ("APPLIED", "PAID"))
            # 6. Replay survives brand-new store connection (restart durability!)
            st2 = AutoCAStoreV3(self.db_path, pbkdf2_iterations=1000)
            try:
                dup = st2.apply_billing_webhook_event(event_id="ev_cap_1", event_type="payment.captured", pg_order_id=pg_oid)
                self.assertEqual(dup["code"], "DUPLICATE_IGNORED")
            finally:
                st2.close()
            # 7. refund.processed lookup by payment_id (no order_id in payload!) transitions PAID -> REFUNDED
            st, r_ref, _ = _send_wh({
                "event": "refund.processed",
                "payload": {"refund": {"entity": {"id": "rfnd_1", "payment_id": "pay_real_1"}}},
            }, eid="ev_ref_ok")
            self.assertEqual(st, 200)
            self.assertEqual((r_ref["code"], r_ref["state"]), ("APPLIED", "REFUNDED"))
            # 8. Refunded order CANNOT be resurrected by verify-payment!
            good_sig = hmac.new(SYNTH_KEY_SEC.encode("utf-8"), f"{pg_oid}|pay_real_1".encode("utf-8"), hashlib.sha256).hexdigest()
            st, _, _ = _http(self.port, "POST", "/api/v2/saas/verify-payment", {"pg_order_id": pg_oid, "pg_payment_id": "pay_real_1", "signature": good_sig}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 409)
            # 9. DPDP erase deletes billing_orders & unlinks pg_order_id from webhook log
            st, _, _ = _http(self.port, "DELETE", "/api/v2/me/erase", headers={"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st, 200)
            with self.srv.store._lock:
                cnt_ord = self.srv.store._conn.execute("SELECT COUNT(*) FROM billing_orders WHERE pg_order_id = ?", (pg_oid,)).fetchone()[0]
                cnt_lnk = self.srv.store._conn.execute("SELECT COUNT(*) FROM billing_webhook_events WHERE pg_order_id = ?", (pg_oid,)).fetchone()[0]
            self.assertEqual((cnt_ord, cnt_lnk), (0, 0))

    def test_05_billing_queries_use_indexes_no_full_scan(self) -> None:
        with self.srv.store._lock:
            for lbl, sql, params in (
                ("list_orders", "SELECT order_id FROM billing_orders WHERE tenant_id = ? ORDER BY created_at DESC, order_id DESC LIMIT 50", ("t",)),
                ("by_pg_order", "SELECT order_id FROM billing_orders WHERE pg_order_id = ?", ("order_1",)),
                ("by_pg_payment", "SELECT order_id FROM billing_orders WHERE pg_payment_id = ?", ("pay_1",)),
            ):
                rows = [str(r[3]) for r in self.srv.store._conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()]
                joined = " | ".join(rows).upper()
                self.assertNotIn("TEMP B-TREE", joined, f"{lbl}: {joined}")
                self.assertFalse(any("SCAN " in x.upper() and "INDEX" not in x.upper() for x in rows), f"{lbl}: {joined}")

    def test_06_conditional_csp_and_checkout_ui_mode(self) -> None:
        def _get_root():
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request("GET", "/")
            r = conn.getresponse()
            body = r.read().decode("utf-8")
            csp = r.getheader("Content-Security-Policy", "")
            conn.close()
            return r.status, csp, body

        # 1. Default / flag OFF -> zero Razorpay domains in CSP header or <meta>, checkout_ui_enabled=False
        with patch.dict(os.environ, {"LIVE_PAYMENTS_ENABLED": "false"}, clear=False):
            st, csp, html = _get_root()
            self.assertEqual(st, 200)
            self.assertIn("script-src 'self'", csp)
            self.assertNotIn("razorpay.com", csp)
            self.assertNotIn("razorpay.com", html)
            self.assertIn("frame-ancestors 'none'", csp)
            st_o, o_d, _ = _http(self.port, "GET", "/api/v2/saas/orders", headers={"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st_o, 200)
            self.assertFalse(o_d["checkout_ui_enabled"])
            self.assertEqual(o_d["checkout_mode"], "disabled")

        # 2. Flag ON with garbage PG_KEY_ID -> CSP stays locked down!
        bad_env = {**LIVE_ENV, "PG_KEY_ID": "not_a_rzp_key"}
        with patch.dict(os.environ, bad_env, clear=False):
            _, csp, html = _get_root()
            self.assertNotIn("razorpay.com", csp)
            self.assertNotIn("razorpay.com", html)
            _, o_d, _ = _http(self.port, "GET", "/api/v2/saas/orders", headers={"Authorization": f"Bearer {self.tokA}"})
            self.assertFalse(o_d["checkout_ui_enabled"])
            self.assertEqual(o_d["checkout_mode"], "disabled")

        # 3. Flag ON with valid rzp_test_ key -> conditional allowlist active on HTTP header & <meta>
        with patch.dict(os.environ, LIVE_ENV, clear=False):
            st, csp, html = _get_root()
            self.assertEqual(st, 200)
            self.assertIn("script-src 'self' https://checkout.razorpay.com", csp)
            self.assertIn("frame-src https://api.razorpay.com https://checkout.razorpay.com", csp)
            self.assertIn("frame-ancestors 'none'", csp)
            self.assertIn("script-src 'self' https://checkout.razorpay.com", html)
            self.assertNotIn("frame-ancestors", html.split("</head>", 1)[0])
            _, o_d, _ = _http(self.port, "GET", "/api/v2/saas/orders", headers={"Authorization": f"Bearer {self.tokA}"})
            self.assertTrue(o_d["checkout_ui_enabled"])
            self.assertEqual(o_d["checkout_mode"], "test")
            st_c, cd, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {self.tokA}"})
            self.assertEqual(st_c, 201)
            self.assertEqual(cd["checkout"]["script_url"], "https://checkout.razorpay.com/v1/checkout.js")
            self.assertEqual(cd["checkout"]["mode"], "test")


if __name__ == "__main__":
    unittest.main()
