"""Overnight Hardening, Extreme Tax Math, Security Regressions & Concurrency Stress Suite (PR #27)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import http.client
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.egress import RESPONSE_SCHEMAS  # noqa: E402
from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.practice_v8 import SlidingWindowRateLimiter  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.totp import totp_code  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402


def _http(
    port: int,
    method: str,
    path: str,
    body: dict | bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    hdrs = dict(headers or {})
    if isinstance(body, (bytes, bytearray)):
        raw = bytes(body)
    elif body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    else:
        raw = b""
    if raw or method in ("POST", "PUT", "PATCH"):
        hdrs["Content-Length"] = str(len(raw))
    if method in ("POST", "PUT", "PATCH", "DELETE") and "X-Requested-With" not in hdrs:
        hdrs["X-Requested-With"] = "AutoCA-Hardening-Test"
    conn.request(method, path, body=raw if (raw or method in ("POST", "PUT", "PATCH")) else None, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    rh = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, rh, data


class TestExtremeDualEngineTaxMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = CppEngineRegistry(size_per_period=2)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.registry.close()

    def _assert_dual_parity(self, label: str, payload: dict, period: str = "FY2025-26") -> dict:
        res = cross_verify_return(payload, self.registry, period=period)
        ver = res.get("verification") or {}
        self.assertTrue(
            ver.get("dual_engine_matched", False),
            msg=f"{label} ({period}): C++20 vs Python mismatch: {json.dumps(ver, indent=2)[:1200]}",
        )
        self.assertEqual(ver.get("discrepancies"), [])
        # Honesty invariant: automated math parity never claims CA sign-off
        self.assertFalse((res.get("claims") or {}).get("approved", True))
        self.assertFalse((res.get("claims") or {}).get("production_ready", True))
        return res

    def test_rebate_87a_and_surcharge_cliffs_zero_paise_parity(self) -> None:
        cases = [
            ("zero_income", {"period": "FY2025-26", "employers": [{"gross_salary": "0.00"}]}),
            ("tiny_income", {"period": "FY2025-26", "other_sources": {"interest_deposits": "10.00"}}),
            # Exact s.87A cliff under New Regime (12L taxable + 75k std ded = 12.75L gross)
            ("cliff_12_75L", {"period": "FY2025-26", "employers": [{"gross_salary": "1275000.00"}]}),
            ("cliff_12_75L_plus_10", {"period": "FY2025-26", "employers": [{"gross_salary": "1275010.00"}]}),
            ("cliff_13L", {"period": "FY2025-26", "employers": [{"gross_salary": "1300000.00"}]}),
            # Surcharge cliffs & marginal relief: 50L, 1Cr, 2Cr, 5Cr (above +75k std ded)
            ("sc_50L_below", {"period": "FY2025-26", "employers": [{"gross_salary": "5075000.00"}]}),
            ("sc_50L_marginal", {"period": "FY2025-26", "employers": [{"gross_salary": "5076000.00"}]}),
            ("sc_1Cr_below", {"period": "FY2025-26", "employers": [{"gross_salary": "10075000.00"}]}),
            ("sc_1Cr_marginal", {"period": "FY2025-26", "employers": [{"gross_salary": "10085000.00"}]}),
            ("sc_2Cr_below", {"period": "FY2025-26", "employers": [{"gross_salary": "20075000.00"}]}),
            ("sc_2Cr_marginal", {"period": "FY2025-26", "employers": [{"gross_salary": "20090000.00"}]}),
            ("sc_5Cr_below", {"period": "FY2025-26", "employers": [{"gross_salary": "50075000.00"}]}),
            ("sc_5Cr_marginal", {"period": "FY2025-26", "employers": [{"gross_salary": "50100000.00"}]}),
            # Senior & Super-Senior citizens (old regime threshold differences)
            (
                "senior_8L",
                {
                    "period": "FY2025-26",
                    "taxpayer": {"age_category": "SENIOR", "residency": "ROR"},
                    "other_sources": {"interest_deposits": "800000.00", "interest_savings": "45000.00"},
                    "deductions": {"80TTB": "50000.00"},
                },
            ),
            (
                "super_senior_12L",
                {
                    "period": "FY2025-26",
                    "taxpayer": {"age_category": "SUPER_SENIOR", "residency": "ROR"},
                    "other_sources": {"interest_deposits": "1200000.00"},
                    "deductions": {"80C": "150000.00", "80D": "50000.00"},
                },
            ),
        ]
        for label, p in cases:
            self._assert_dual_parity(label, p, period="FY2025-26")

    def test_ultra_complex_multi_head_and_ty2026_27_parity(self) -> None:
        # Multi-employer + HRA + let-out HP + 44AD + 44ADA + CG 111A/112A/112 + VDA + 115BBJ + dividends (15% surcharge cap!)
        complex_payload = {
            "taxpayer": {"age_category": "NORMAL", "residency": "ROR"},
            "employers": [
                {
                    "gross_salary": "2850000.00",
                    "perquisites": "150000.00",
                    "basic_plus_da": "1200000.00",
                    "hra_received": "480000.00",
                    "rent_paid": "420000.00",
                    "professional_tax": "2500.00",
                    "employer_nps_80ccd2": "120000.00",
                },
                {
                    "gross_salary": "920000.00",
                    "basic_plus_da": "450000.00",
                    "professional_tax": "200.00",
                },
            ],
            "house_properties": [
                {
                    "kind": "LET_OUT",
                    "annual_rent": "600000.00",
                    "municipal_taxes": "40000.00",
                    "interest_paid": "320000.00",
                }
            ],
            "business": {
                "ad_digital_turnover": "4000000.00",
                "ad_cash_turnover": "500000.00",
                "ada_gross_receipts": "1800000.00",
            },
            "capital_gains": {
                "stcg_111a": "18000000.00",
                "ltcg_112a": "4500000.00",
                "ltcg_112_no_index": "2500000.00",
                "vda_proceeds": "500000.00",
                "vda_cost": "200000.00",
            },
            "other_sources": {
                "interest_savings": "35000.00",
                "interest_deposits": "240000.00",
                "dividends": "1500000.00",
                "winnings_115bb": "100000.00",
                "online_games_115bbj": "75000.00",
            },
            "deductions": {
                "80C": "150000.00",
                "80D": "25000.00",
                "80D_parents": "50000.00",
                "parents_senior": True,
                "80CCD_1B": "50000.00",
                "80E": "60000.00",
            },
        }
        self._assert_dual_parity("ultra_complex_fy2526", {**complex_payload, "period": "FY2025-26"}, period="FY2025-26")
        self._assert_dual_parity("ultra_complex_ty2627", {**complex_payload, "period": "TY2026-27"}, period="TY2026-27")

        # TY2026-27 buyback treated as CG check (0-paise parity)
        buyback_payload = {
            "period": "TY2026-27",
            "employers": [{"gross_salary": "1800000.00"}],
            "capital_gains": {"buyback_proceeds": "600000.00", "buyback_cost": "250000.00"},
        }
        self._assert_dual_parity("ty2627_buyback", buyback_payload, period="TY2026-27")


class TestSecurityHardeningAndPerfPr27(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "pr27.db")
        self.srv = create_server(
            host="127.0.0.1",
            port=0,
            db_path=self.db_path,
            pool_size=2,
            pbkdf2_iterations=1000,
            secure_cookies=False,
        )
        self.port = self.srv.server_address[1]
        self._t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self._t.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.srv.registry.close()
        self.srv.store.close()
        self._tmp.cleanup()

    def _register(self, email: str, pwd: str, kind: str = "FIRM") -> str:
        st, rh, _ = _http(
            self.port,
            "POST",
            "/api/v2/auth/register",
            {"email": email, "password": pwd, "display_name": "PR27 User", "account_kind": kind},
            {"X-Auth-Mode": "bearer"},
        )
        self.assertEqual(st, 201)
        return rh["x-session-token"]

    def _login(self, email: str, pwd: str, totp: str | None = None) -> tuple[int, str | None]:
        body: dict = {"email": email, "password": pwd}
        if totp is not None:
            body["totp_code"] = totp
        st, rh, _ = _http(self.port, "POST", "/api/v2/auth/login", body, {"X-Auth-Mode": "bearer"})
        return st, rh.get("x-session-token")

    def test_01_reveal_pii_lockout_and_totp_setup_lockout(self) -> None:
        pw = "Lock#" + secrets.token_urlsafe(10)
        tok = self._register("lockprobe@example.invalid", pw)
        hdrs = {"Authorization": f"Bearer {tok}"}

        # 5 wrong step-up passwords on /api/v2/reveal must trigger 15-min ACCOUNT_LOCKED
        for i in range(5):
            st, _, raw = _http(
                self.port,
                "POST",
                "/api/v2/reveal",
                {"field_class": "email", "record_id": "me", "password": f"WrongPass!{i}"},
                hdrs,
            )
            self.assertEqual(st, 403, msg=f"attempt {i}: {raw!r}")

        st_locked, _, raw_locked = _http(
            self.port,
            "POST",
            "/api/v2/reveal",
            {"field_class": "email", "record_id": "me", "password": pw},
            hdrs,
        )
        self.assertEqual(st_locked, 429)
        self.assertEqual(json.loads(raw_locked)["code"], "ACCOUNT_LOCKED")

        # Locked user cannot overwrite pending TOTP secret via /auth/totp/setup
        st_setup, _, raw_setup = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, hdrs)
        self.assertEqual(st_setup, 429)
        self.assertEqual(json.loads(raw_setup)["code"], "ACCOUNT_LOCKED")

    def test_02_totp_enable_and_disable_revoke_other_sessions(self) -> None:
        pw = "Sess#" + secrets.token_urlsafe(10)
        tok_active = self._register("sess2fa@example.invalid", pw)
        st_l, tok_stale = self._login("sess2fa@example.invalid", pw)
        self.assertEqual(st_l, 200)
        assert tok_stale is not None

        h_active = {"Authorization": f"Bearer {tok_active}"}
        h_stale = {"Authorization": f"Bearer {tok_stale}"}

        st_s, _, raw_s = _http(self.port, "POST", "/api/v2/auth/totp/setup", {}, h_active)
        self.assertEqual(st_s, 200)
        secret = json.loads(raw_s)["secret_b32"]
        code1 = totp_code(secret)

        st_en, _, raw_en = _http(self.port, "POST", "/api/v2/auth/totp/enable", {"password": pw, "code": code1}, h_active)
        self.assertEqual(st_en, 200)
        backup = json.loads(raw_en)["backup_codes"][0]

        # Other (possibly stolen) session MUST be revoked; active caller session stays alive!
        self.assertEqual(_http(self.port, "GET", "/api/v2/clients", headers=h_stale)[0], 401)
        self.assertEqual(_http(self.port, "GET", "/api/v2/clients", headers=h_active)[0], 200)

        # Login again after 2FA enable to obtain a second session, then disable using backup code
        st_l2, tok_stale2 = self._login("sess2fa@example.invalid", pw, totp=backup)
        self.assertEqual(st_l2, 200)
        assert tok_stale2 is not None
        h_stale2 = {"Authorization": f"Bearer {tok_stale2}"}

        backup2 = json.loads(raw_en)["backup_codes"][1]
        st_dis, _, _ = _http(self.port, "POST", "/api/v2/auth/totp/disable", {"password": pw, "code": backup2}, h_active)
        self.assertEqual(st_dis, 200)
        self.assertEqual(_http(self.port, "GET", "/api/v2/clients", headers=h_stale2)[0], 401)
        self.assertEqual(_http(self.port, "GET", "/api/v2/clients", headers=h_active)[0], 200)

    def test_03_dpdp_export_includes_loss_ledger_and_billing_orders(self) -> None:
        pw = "Dpdp#" + secrets.token_urlsafe(10)
        tok = self._register("dpdpfull@example.invalid", pw)
        hdrs = {"Authorization": f"Bearer {tok}"}

        # Add a statutory loss lot
        st_loss, _, _ = _http(
            self.port,
            "POST",
            "/api/v2/losses",
            {"origin_fy": "FY2023-24", "loss_type": "LTCL", "amount": "125000.00", "filed_within_due_date": True},
            hdrs,
        )
        self.assertEqual(st_loss, 201)

        # Insert a billing order directly via store so no external PG call is needed
        u = self.srv.store.authenticate(tok)
        assert u is not None
        self.srv.store.create_billing_order(
            u["tenant_id"],
            u["id"],
            plan_id="CA_FIRM",
            billing_cycle="ANNUAL",
            amount_paise=1999900,
            tax_paise=359982,
            total_paise=2359882,
            receipt="rcpt_dpdp_01",
            pg_order_id="order_dpdp_01",
        )

        st_ex, rh_ex, raw_ex = _http(self.port, "GET", "/api/v2/me/export", headers=hdrs)
        self.assertEqual(st_ex, 200)
        self.assertEqual(rh_ex.get("x-contains-personal-data"), "true")
        exp = json.loads(raw_ex)
        self.assertEqual(set(exp.keys()), RESPONSE_SCHEMAS["dpdp_export"])
        self.assertEqual(len(exp["loss_ledger"]), 1)
        self.assertEqual(exp["loss_ledger"][0]["loss_type"], "LTCL")
        self.assertEqual(exp["loss_ledger"][0]["original_amount"], "125000.00")
        self.assertEqual(len(exp["billing_orders"]), 1)
        self.assertEqual(exp["billing_orders"][0]["total_paise"], 2359882)
        self.assertNotIn("dpdpfull@example.invalid", raw_ex.decode("utf-8"))
        self.assertNotIn("tenant_id", exp)

    def test_04_task_formula_guard_and_house_properties_validation(self) -> None:
        pw = "Form#" + secrets.token_urlsafe(10)
        tok = self._register("formula@example.invalid", pw)
        hdrs = {"Authorization": f"Bearer {tok}"}

        for bad_title in ("=CMD|' /C calc'!A0", "+1+1", "-2+3", "@SUM(1,2)"):
            st, _, _ = _http(self.port, "POST", "/api/v2/tasks", {"title": bad_title}, hdrs)
            self.assertEqual(st, 422, msg=f"Should reject formula title {bad_title!r}")

        st_a, _, _ = _http(self.port, "POST", "/api/v2/tasks", {"title": "File ITR", "assigned_to": "=HYPERLINK(1)"}, hdrs)
        self.assertEqual(st_a, 422)

        # Negative, float, bool, and non-list house_properties[] must be rejected with 422
        for bad_hp in (
            "not-a-list",
            [{"kind": "LET_OUT", "annual_rent": "-100.00"}],
            [{"kind": "LET_OUT", "interest_paid": 200000.5}],  # not money: intentionally invalid float rejected by API
            [{"kind": "LET_OUT", "municipal_taxes": True}],
            [{"kind": "LET_OUT", "pre_construction_interest_one_fifth": "-50.00"}],
        ):
            st_c, _, _ = _http(self.port, "POST", "/api/v2/compute", {"house_properties": bad_hp})
            self.assertEqual(st_c, 422, msg=f"Should reject house_properties={bad_hp!r}")

    def test_05_static_etag_gzip_headers_and_double_encoded_traversal(self) -> None:
        # Static CSS supports gzip + ETag + 304 + new security headers
        st, rh, gz_body = _http(self.port, "GET", "/styles/app.css", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(st, 200)
        self.assertEqual(rh.get("content-encoding"), "gzip")
        self.assertEqual(rh.get("vary"), "Accept-Encoding")
        self.assertEqual(rh.get("x-permitted-cross-domain-policies"), "none")
        self.assertEqual(rh.get("cross-origin-opener-policy"), "same-origin")
        etag = rh.get("etag", "")
        self.assertTrue(etag.startswith('"') and etag.endswith('"'))
        css_txt = gzip.decompress(gz_body).decode("utf-8")
        self.assertIn("ReduceTaxPe Obsidian", css_txt)

        st_304, rh_304, body_304 = _http(self.port, "GET", "/styles/app.css", headers={"If-None-Match": etag})
        self.assertEqual(st_304, 304)
        self.assertEqual(body_304, b"")
        self.assertEqual(rh_304.get("etag"), etag)

        # API responses MUST NOT be gzipped (BREACH protection)
        st_api, rh_api, _ = _http(self.port, "GET", "/api/v2/presets", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(st_api, 200)
        self.assertIsNone(rh_api.get("content-encoding"))
        self.assertEqual(rh_api.get("x-permitted-cross-domain-policies"), "none")
        self.assertEqual(rh_api.get("cross-origin-opener-policy"), "same-origin")

        # Double-encoded traversal must return 404
        for bad_path in ("/%252e%252e/backend/server.py", "/styles/%2e%2e/%2e%2e/backend/server.py", "/%255cetc/passwd"):
            st_bad, _, _ = _http(self.port, "GET", bad_path)
            self.assertEqual(st_bad, 404, msg=f"path={bad_path}")

        # Razorpay UI mode loosens COOP to same-origin-allow-popups only when configured
        rzp_env = {
            "LIVE_PAYMENTS_ENABLED": "true",
            "PG_PROVIDER": "razorpay",
            "PG_KEY_ID": "rzp_test_coop00001",
            "PG_KEY_SECRET": "synth-coop-secret-01",
            "PG_WEBHOOK_SECRET": "synth-coop-wh-01",
        }
        with patch.dict(os.environ, rzp_env, clear=False):
            st_h, rh_h, _ = _http(self.port, "GET", "/")
            self.assertEqual(st_h, 200)
            self.assertEqual(rh_h.get("cross-origin-opener-policy"), "same-origin-allow-popups")

    def test_06_rate_limiter_bounded_under_6000_ip_flood(self) -> None:
        rl = SlidingWindowRateLimiter(max_requests=5, window_s=60.0)  # not money: rate-limit window seconds
        for i in range(6000):
            ok, _ = rl.allow(f"198.51.100.{i % 256}:{i}")
            self.assertTrue(ok)
        self.assertLessEqual(len(rl._buckets), 4096)

    def test_07_concurrency_stress_30_threads_mixed_workload(self) -> None:
        pw = "Stress#" + secrets.token_urlsafe(10)
        tok = self._register("stress@example.invalid", pw)
        hdrs = {"Authorization": f"Bearer {tok}"}

        def _worker(idx: int) -> tuple[str, int]:
            kind = idx % 4
            if kind == 0:
                st, _, _ = _http(self.port, "POST", "/api/v2/compute", {"employers": [{"gross_salary": f"{800000 + idx * 10000}.00"}]})
                return "compute", st
            if kind == 1:
                st, _, _ = _http(self.port, "POST", "/api/v2/clients", {"display_name": f"Client {idx}", "category": "SALARIED"}, hdrs)
                return "client", st
            if kind == 2:
                st, _, _ = _http(self.port, "POST", "/api/v2/tasks", {"title": f"Review return {idx}", "priority": "HIGH"}, hdrs)
                return "task", st
            st, _, _ = _http(self.port, "GET", "/styles/app.css", headers={"Accept-Encoding": "gzip"})
            return "static", st

        results: list[tuple[str, int]] = []
        with ThreadPoolExecutor(max_workers=12) as ex:
            futs = [ex.submit(_worker, i) for i in range(60)]
            for f in as_completed(futs):
                results.append(f.result())

        self.assertEqual(len(results), 60)
        for kind, st in results:
            self.assertIn(st, (200, 201), msg=f"Unexpected status {st} for {kind}")

        # Audit hash chain MUST remain 100% intact after concurrent writes
        st_av, _, raw_av = _http(self.port, "GET", "/api/v2/audit/verify", headers=hdrs)
        self.assertEqual(st_av, 200)
        aud = json.loads(raw_av)["audit"]
        self.assertTrue(aud["ok"], msg=f"Audit chain corrupted: {aud}")
        self.assertGreaterEqual(aud["checked"], 30)


if __name__ == "__main__":
    unittest.main()
