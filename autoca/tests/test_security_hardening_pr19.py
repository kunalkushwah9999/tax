"""Defensive regression tests for PR #19 hardening fixes:
1. Dedicated 10/min rate limiter + failed-attempt lockout on TOTP endpoints.
2. Fail-closed webhook amount_paise / currency presence checks + 256 KB body cap.
3. AUTOCA_REQUIRE_KEK=true startup guard blocking raw SQLite DEK fallback.
"""
from __future__ import annotations

import base64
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

from autoca.backend.server import WEBHOOK_MAX_BODY_BYTES, create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402
from autoca.backend.totp import totp_code  # noqa: E402

SYNTH_KEY_ID = "rzp_test_hard00001"
SYNTH_KEY_SEC = "synth-hard-key-secret-001"
SYNTH_WH_SEC = "synth-hard-webhook-secret-001"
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
    if method in ("POST", "PUT", "PATCH") and "X-Requested-With" not in hdrs:
        hdrs["X-Requested-With"] = "AutoCA"
    conn.request(method, path, body=raw if (raw or method in ("POST", "PUT", "PATCH")) else None, headers=hdrs)
    r = conn.getresponse()
    out = r.read()
    rh = {k.lower(): v for k, v in r.getheaders()}
    conn.close()
    return r.status, (json.loads(out.decode("utf-8")) if out else None), rh


class TestSecurityHardeningPr19(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._td.name) / "hard.db")
        self.srv = create_server(host="127.0.0.1", port=0, db_path=self.db_path, pool_size=1, pbkdf2_iterations=1000, secure_cookies=False)
        self.port = self.srv.server_address[1]
        self.seq = 0

        def _fake_pg(req, _t):
            self.seq += 1
            p = json.loads(req.data.decode("utf-8"))
            return 200, json.dumps({"id": f"order_hard_{self.seq:04d}", "amount": p["amount"], "currency": "INR"}).encode("utf-8")

        self.srv.pg_http_opener = _fake_pg
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.srv.registry.close()
        self.srv.store.close()
        self._td.cleanup()

    def _register(self, email: str, pwd: str) -> str:
        _, _, h = _http(self.port, "POST", "/api/v2/auth/register", {
            "email": email, "password": pwd, "display_name": "Hardening Firm", "account_kind": "FIRM",
        }, {"X-Auth-Mode": "bearer"})
        return h["x-session-token"]

    def test_01_totp_enable_lockout_and_audit_trail(self) -> None:
        pwd = "Synth" + "Lockout#99"
        tok = self._register("h_lock@example.invalid", pwd)
        auth = {"Authorization": f"Bearer {tok}"}
        st, sup, _ = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, auth)
        self.assertEqual(st, 200)
        sec = sup["secret_b32"]
        # 5 wrong OTP codes MUST lock the account (429 ACCOUNT_LOCKED on 6th even with valid code!)
        for _ in range(5):
            st_bad, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": pwd, "code": "000000"}, auth)
            self.assertEqual(st_bad, 401)
        st_lock, d_lock, _ = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": pwd, "code": totp_code(sec)}, auth)
        self.assertEqual(st_lock, 429)
        self.assertEqual(d_lock["code"], "ACCOUNT_LOCKED")
        st_aud, aud, _ = _http(self.port, "GET", "/api/v2/audit/verify", headers=auth)
        self.assertEqual(st_aud, 200)
        self.assertTrue(aud["ok"])
        with self.srv.store._lock:
            dets = " ".join(str(r[0]) for r in self.srv.store._conn.execute("SELECT detail FROM audit_events").fetchall())
        self.assertNotIn(sec, dets)

    def test_02_totp_endpoint_dedicated_rate_limiter(self) -> None:
        pwd = "Synth" + "RateLim#99"
        tok = self._register("h_rate@example.invalid", pwd)
        auth = {"Authorization": f"Bearer {tok}"}
        statuses = []
        retry_after = None
        for _ in range(12):
            st, _, rh = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, auth)
            statuses.append(st)
            if st == 429:
                retry_after = rh.get("retry-after")
        self.assertEqual(statuses[:10], [200] * 10)
        self.assertEqual(statuses[10:], [429, 429])
        self.assertIsNotNone(retry_after)

    def test_03_webhook_fail_closed_missing_amount_currency_and_256kb_cap(self) -> None:
        with patch.dict(os.environ, LIVE_ENV, clear=False):
            tok = self._register("h_wh@example.invalid", "Synth" + "WhHard#999")
            _, od, _ = _http(self.port, "POST", "/api/v2/saas/orders", {"plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL"}, {"Authorization": f"Bearer {tok}"})
            pg_oid = od["order"]["pg_order_id"]
            total_p = od["order"]["total_paise"]

            def _send_wh(payload_dict: dict, eid: str):
                raw = json.dumps(payload_dict).encode("utf-8")
                sig = hmac.new(SYNTH_WH_SEC.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                return _http(self.port, "POST", "/api/v2/saas/webhook", raw, {
                    "Content-Type": "application/json", "X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": eid,
                })

            # Missing amount_paise -> AMOUNT_REQUIRED (never skips check!)
            st1, d1, _ = _send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_na", "order_id": pg_oid, "currency": "INR"}}}}, "ev_no_amt")
            self.assertEqual(st1, 200)
            self.assertEqual(d1["code"], "AMOUNT_REQUIRED")

            # Missing currency -> CURRENCY_REQUIRED (never skips check!)
            st2, d2, _ = _send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_nc", "order_id": pg_oid, "amount": total_p}}}}, "ev_no_cur")
            self.assertEqual(st2, 200)
            self.assertEqual(d2["code"], "CURRENCY_REQUIRED")

            # Oversized webhook (>256 KB) -> 413 PAYLOAD_TOO_LARGE
            big_raw = b'{"pad":"' + (b"x" * (WEBHOOK_MAX_BODY_BYTES + 128)) + b'"}'
            big_sig = hmac.new(SYNTH_WH_SEC.encode("utf-8"), big_raw, hashlib.sha256).hexdigest()
            st_big, d_big, _ = _http(self.port, "POST", "/api/v2/saas/webhook", big_raw, {
                "Content-Type": "application/json", "X-Razorpay-Signature": big_sig, "X-Razorpay-Event-Id": "ev_big",
            })
            self.assertEqual(st_big, 413)
            self.assertEqual(d_big["code"], "PAYLOAD_TOO_LARGE")

            # Valid payload with both amount + INR succeeds
            st_ok, d_ok, _ = _send_wh({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_ok_h", "order_id": pg_oid, "amount": total_p, "currency": "INR"}}}}, "ev_hard_ok")
            self.assertEqual((st_ok, d_ok["code"], d_ok["state"]), (200, "APPLIED", "PAID"))

    def test_04_require_kek_guard_blocks_raw_dek_fallback(self) -> None:
        with patch.dict(os.environ, {"AUTOCA_REQUIRE_KEK": "true", "AUTOCA_MASTER_KEK_B64": "", "AUTOCA_KEK_HEX": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                AutoCAStoreV3(":memory:", pbkdf2_iterations=1000)
        good_kek = base64.b64encode(bytes(range(32))).decode("ascii")
        with patch.dict(os.environ, {"AUTOCA_REQUIRE_KEK": "true", "AUTOCA_MASTER_KEK_B64": good_kek, "AUTOCA_KEK_HEX": ""}, clear=False):
            st = AutoCAStoreV3(":memory:", pbkdf2_iterations=1000)
            try:
                self.assertIsNotNone(st.kms)
            finally:
                st.close()


if __name__ == "__main__":
    unittest.main()
