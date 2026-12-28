"""Live HTTP tests for POST /api/v2/orchestrate/deep-check and /api/v2/firm/triage-batch."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402


class TestOrchestrateV2Endpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.store.close()
        cls.srv.registry.close()

    def _req(self, meth: str, path: str, body: dict | None = None, tok: str | None = None) -> tuple[int, dict, str]:
        h = {}
        b = None
        if body is not None:
            h["Content-Type"] = "application/json"
            b = json.dumps(body).encode("utf-8")
        if tok:
            h["Authorization"] = f"Bearer {tok}"
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request(meth, path, body=b, headers=h)
        r = c.getresponse()
        raw = r.read().decode("utf-8", errors="replace")
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        return r.status, hdrs, raw

    def test_deep_check_routes_optimizer_h8_44ab_notice_and_rejects_unknown_keys(self) -> None:
        st, _, raw = self._req("POST", "/api/v2/orchestrate/deep-check", {
            "period": "FY2025-26",
            "filing_type": "ORIGINAL",
            "deductions_claimed": {"80C": "50000.00"},
        })
        self.assertEqual(st, 200, raw)
        d = json.loads(raw)
        self.assertEqual(d["route"], "AUTO_DRAFT_VERIFIED_MATH")
        self.assertTrue(d["draft_only"])
        self.assertTrue(all(v is False for v in d["claims"].values()))
        self.assertEqual(d["tax_optimizer"]["opportunities"][0]["headroom_inr"], "100000.00")

        # Belated H8 suppression
        st_b, _, raw_b = self._req("POST", "/api/v2/orchestrate/deep-check", {"period": "FY2025-26", "filing_type": "BELATED"})
        self.assertEqual(st_b, 200)
        self.assertTrue(json.loads(raw_b)["tax_optimizer"]["belated_guard_applied"])

        # s.44AB audit escalation
        st_a, _, raw_a = self._req("POST", "/api/v2/orchestrate/deep-check", {
            "period": "FY2025-26",
            "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "1000000.00", "turnover": "150000000.00"},
        })
        self.assertEqual(st_a, 200)
        self.assertEqual(json.loads(raw_a)["route"], "CA_REQUIRED_BY_LAW")

        # Closed schema rejects unknown key (e.g., PAN injected) & malformed age/deductions/NaN
        for bad_body in (
            {"period": "FY2025-26", "pan": "AAAAA0000A"},
            {"period": "FY2025-26", "deductions_claimed": "bad"},
            {"period": "FY2025-26", "age_years": 200},
            {"period": "FY2025-26", "age_years": True},
            {"period": "FY2025-26", "deductions_claimed": {"80C": "NaN"}},
        ):
            st_bad, _, _ = self._req("POST", "/api/v2/orchestrate/deep-check", bad_body)
            self.assertIn(st_bad, (400, 422), f"Should reject {bad_body}")

        # TY2026-27 strictly SCOPE_BLOCKED
        st_ty, _, raw_ty = self._req("POST", "/api/v2/orchestrate/deep-check", {"period": "TY2026-27"})
        self.assertEqual(st_ty, 200)
        self.assertEqual(json.loads(raw_ty)["status"], "SCOPE_BLOCKED")

    def test_firm_triage_batch_authz_buckets_and_no_pii(self) -> None:
        # Anonymous -> 401
        self.assertEqual(self._req("POST", "/api/v2/firm/triage-batch", {"cases": [{"case_ref": "C1", "case": {"period": "FY2025-26"}}]})[0], 401)

        # INDIVIDUAL -> 403 (using X-Auth-Mode: bearer to confirm role check, not CSRF)
        ci = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        ci.request("POST", "/api/v2/auth/register", body=json.dumps({
            "email": "ind_tr@example.invalid",
            "password": "SyntheticPass#12345",
            "account_kind": "INDIVIDUAL",
        }).encode("utf-8"), headers={"Content-Type": "application/json", "X-Auth-Mode": "bearer"})
        ri_resp = ci.getresponse()
        ri_resp.read()
        ind_tok = ri_resp.getheader("X-Session-Token")
        ci.close()
        self.assertEqual(ri_resp.status, 201)
        self.assertIsNotNone(ind_tok)
        self.assertEqual(self._req("POST", "/api/v2/firm/triage-batch", {"cases": [{"case_ref": "C1", "case": {"period": "FY2025-26"}}]}, tok=ind_tok)[0], 403)

        # FIRM_OWNER -> 200 with bucket summary (use X-Client-Mode header or cookie+Origin)
        h_reg = {"Content-Type": "application/json", "X-Auth-Mode": "bearer"}
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("POST", "/api/v2/auth/register", body=json.dumps({
            "email": "firm_tr@example.invalid",
            "password": "SyntheticPass#12345",
            "account_kind": "FIRM",
            "workspace_name": "Scale CA LLP",
        }).encode("utf-8"), headers=h_reg)
        resp = c.getresponse()
        r_body = resp.read().decode("utf-8")
        cookie = resp.getheader("Set-Cookie", "").split(";", 1)[0]
        c.close()
        self.assertEqual(resp.status, 201, r_body)

        payload = {
            "cases": [
                {"case_ref": "CLI-001", "case": {"period": "FY2025-26"}},
                {"case_ref": "CLI-002", "case": {"period": "FY2025-26", "recon_ais_input": {"period": "FY2025-26", "act": "ITA_1961", "ais_entries": [{"key": "TDS_1", "amount": "500.00"}], "return_entries": []}}},
                {"case_ref": "CLI-003", "case": {"period": "FY2025-26", "notice_input": {"period": "FY2025-26", "act": "ITA_1961", "section": "148", "as_of_date": "2026-08-10", "response_due_date": "2026-08-05"}}},
            ]
        }
        # Missing CSRF header on cookie mutation must fail closed with 403.
        c_csrf = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c_csrf.request("POST", "/api/v2/firm/triage-batch", body=json.dumps(payload).encode("utf-8"), headers={
            "Content-Type": "application/json",
            "Cookie": cookie,
            "Origin": f"http://127.0.0.1:{self.port}",
        })
        r_csrf = c_csrf.getresponse()
        r_csrf.read()
        c_csrf.close()
        self.assertEqual(r_csrf.status, 403)

        c2 = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c2.request("POST", "/api/v2/firm/triage-batch", body=json.dumps(payload).encode("utf-8"), headers={
            "Content-Type": "application/json",
            "Cookie": cookie,
            "Origin": f"http://127.0.0.1:{self.port}",
            "X-Requested-With": "fetch",
        })
        r2 = c2.getresponse()
        raw2 = r2.read().decode("utf-8")
        c2.close()
        self.assertEqual(r2.status, 200, raw2)
        out2 = json.loads(raw2)
        self.assertEqual(out2["total_cases"], 3)
        self.assertEqual(out2["buckets"]["AUTO_DRAFT_VERIFIED_MATH"], 1)
        self.assertEqual(out2["buckets"]["NEEDS_INFO"], 1)
        self.assertEqual(out2["buckets"]["CA_REQUIRED_BY_LAW"], 1)
        self.assertEqual(out2["auto_draft_ratio_pct"], "33.33")
        self.assertEqual(out2["label"], "DRAFT_UNAPPROVED_NOT_CA_SIGNED")
        self.assertTrue(all(v is False for v in out2["claims"].values()))
        self.assertNotIn("firm_tr@example.invalid", raw2)


if __name__ == "__main__":
    unittest.main()
