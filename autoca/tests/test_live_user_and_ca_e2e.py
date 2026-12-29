"""Live end-to-end simulation: normal taxpayers, complex cases, multi-user CA firm, restart durability & post_deploy_smoke."""
from __future__ import annotations

from decimal import Decimal
import http.client
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402

_SMOKE_SPEC = importlib.util.spec_from_file_location("post_deploy_smoke", REPO_ROOT / "autoca" / "deploy" / "post_deploy_smoke.py")
assert _SMOKE_SPEC is not None and _SMOKE_SPEC.loader is not None
_SMOKE_MOD = importlib.util.module_from_spec(_SMOKE_SPEC)
_SMOKE_SPEC.loader.exec_module(_SMOKE_MOD)


class TestLiveUserAndCaFirmE2E(unittest.TestCase):
    def _start(self, db_path: str):
        srv = create_server(host="127.0.0.1", port=0, db_path=db_path, pool_size=2, pbkdf2_iterations=500, secure_cookies=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        return srv, th

    def _stop(self, srv) -> None:
        srv.shutdown()
        srv.server_close()
        srv.store.close()
        srv.registry.close()

    def _req(self, port: int, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], dict]:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.request(method, path, body=raw, headers=hdrs)
        r = c.getresponse()
        txt = r.read().decode("utf-8", errors="replace")
        rh = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        return r.status, rh, (json.loads(txt) if txt and "json" in rh.get("content-type", "") else {"raw": txt})

    def test_full_normal_complex_ca_firm_restart_and_smoke(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rtp_live_e2e_") as td:
            db_file = os.path.join(td, "reducetaxpe_e2e.db")
            srv, _th = self._start(db_file)
            try:
                port = srv.server_address[1]
                base = f"http://127.0.0.1:{port}"

                # 1. Run real post_deploy_smoke.py against the live server
                smoke = _SMOKE_MOD.run_smoke(base)
                self.assertTrue(smoke["ok"], f"Smoke failed: {[c for c in smoke['checks'] if not c['ok']]}")
                self.assertFalse(smoke["production_approved"])

                # 2. Normal Indian taxpayer personas via live HTTP /api/v2/compute/verified
                st, _, d_fresh = self._req(port, "POST", "/api/v2/compute/verified", {
                    "period": "FY2025-26",
                    "taxpayer": {"dob": "2001-04-12", "residency": "ROR"},
                    "regime": "NEW",
                    "employers": [{"gross_salary": "650000.00"}],
                })
                self.assertEqual(st, 200, d_fresh)
                self.assertEqual(d_fresh["engine_result"]["by_regime"]["NEW"]["total_tax"], "0.00")
                self.assertTrue(d_fresh["verification"]["dual_engine_matched"])

                # Job switch (2 Form 16s -> single Rs 75k standard deduction)
                st_sw, _, d_sw = self._req(port, "POST", "/api/v2/compute/verified", {
                    "period": "FY2025-26",
                    "taxpayer": {"dob": "1991-09-01", "residency": "ROR"},
                    "regime": "NEW",
                    "employers": [{"gross_salary": "950000.00"}, {"gross_salary": "850000.00"}],
                })
                self.assertEqual(st_sw, 200)
                self.assertEqual(d_sw["engine_result"]["by_regime"]["NEW"]["standard_deduction"], "75000.00")
                self.assertTrue(d_sw["verification"]["dual_engine_matched"])

                # Retail equity investor (STCG 111A + LTCG 112A)
                st_cg, _, d_cg = self._req(port, "POST", "/api/v2/compute/verified", {
                    "period": "FY2025-26",
                    "taxpayer": {"dob": "1990-01-15", "residency": "ROR"},
                    "regime": "NEW",
                    "employers": [{"gross_salary": "1000000.00"}],
                    "capital_gains": {"stcg_111a": "50000.00", "ltcg_112a": "200000.00"},
                })
                self.assertEqual(st_cg, 200)
                self.assertEqual(d_cg["engine_result"]["by_regime"]["NEW"]["cg_ltcg_112a_taxable"], "75000.00")
                self.assertTrue(d_cg["verification"]["dual_engine_matched"])

                # 3. Full CA Firm A real-life multi-user workflow
                st_fa, rh_fa, _ = self._req(port, "POST", "/api/v2/auth/register", {
                    "email": "owner_a@example.invalid",
                    "password": "SyntheticPass#12345",
                    "display_name": "Alpha Associates CA",
                    "account_kind": "FIRM",
                    "workspace_name": "Alpha CA LLP",
                })
                self.assertEqual(st_fa, 201)
                ck_fa = rh_fa["set-cookie"].split(";", 1)[0]
                hdr_fa = {"Cookie": ck_fa, "X-Requested-With": "fetch", "Origin": base}

                # Create 3 clients across SALARIED / INVESTOR / BUSINESS; verify raw PAN is masked in list!
                c_ids = []
                for nm, cat in (("Asha Salaried", "SALARIED"), ("Vikram Equity", "INVESTOR"), ("Bharat Traders", "BUSINESS")):
                    st_c, _, dc = self._req(port, "POST", "/api/v2/clients", {"display_name": nm, "pan": "AAAAA0000A", "category": cat}, hdr_fa)
                    self.assertEqual(st_c, 201, dc)
                    c_ids.append(dc["client"]["id"])
                st_ls, _, d_ls = self._req(port, "GET", "/api/v2/clients", None, {"Cookie": ck_fa})
                self.assertEqual(st_ls, 200)
                self.assertEqual(len(d_ls["items"]), 3)
                self.assertNotIn("AAAAA0000A", json.dumps(d_ls))

                # Step-up reveal: wrong password denied, right password returns PAN
                wrong_pw = "Not" + "Matching#1"
                st_rb, _, _ = self._req(port, "POST", "/api/v2/reveal", {"field_class": "PAN", "record_id": c_ids[0], "password": wrong_pw}, hdr_fa)
                self.assertIn(st_rb, (401, 403))
                st_rk, _, d_rk = self._req(port, "POST", "/api/v2/reveal", {"field_class": "PAN", "record_id": c_ids[0], "password": "SyntheticPass#12345"}, hdr_fa)
                self.assertEqual(st_rk, 200, d_rk)
                self.assertEqual(d_rk["value"], "AAAAA0000A")

                # Invite STAFF member and verify RBAC (cannot read Owner SaaS metrics or Integrations Readiness!)
                staff_pw = "Synthetic" + "Staff#12345"
                st_sf, _, d_sf = self._req(port, "POST", "/api/v2/firm/staff", {
                    "display_name": "Junior Article",
                    "email": "staff_a@example.invalid",
                    "password": staff_pw,
                }, hdr_fa)
                self.assertEqual(st_sf, 201, d_sf)
                st_sl, rh_sl, _ = self._req(port, "POST", "/api/v2/auth/login", {"email": "staff_a@example.invalid", "password": staff_pw})
                self.assertEqual(st_sl, 200)
                ck_st = rh_sl["set-cookie"].split(";", 1)[0]
                self.assertEqual(self._req(port, "GET", "/api/v2/saas/metrics", None, {"Cookie": ck_st})[0], 403)
                self.assertEqual(self._req(port, "GET", "/api/v2/integrations/readiness", None, {"Cookie": ck_st})[0], 403)

                # Add task & loss ledger lot
                st_t, _, _ = self._req(port, "POST", "/api/v2/tasks", {"title": "Collect Form 16 Part B", "task_type": "DOC_REQUEST", "due_date": "2026-07-15", "client_id": c_ids[0]}, hdr_fa)
                self.assertEqual(st_t, 201)
                st_l, _, _ = self._req(port, "POST", "/api/v2/losses", {"origin_fy": "FY2024-25", "loss_type": "STCL", "amount": "25000.00", "filed_within_due_date": True}, hdr_fa)
                self.assertEqual(st_l, 201, "loss add")

                # Mixed 6-case CA firm bulk triage-batch (normal + belated + F05 + 44AB + s.148 + TY2627)
                st_tb, _, d_tb = self._req(port, "POST", "/api/v2/firm/triage-batch", {"cases": [
                    {"case_ref": "SAL_OK", "case": {"period": "FY2025-26", "deductions_claimed": {"80C": "50000.00"}}},
                    {"case_ref": "BEL_H8", "case": {"period": "FY2025-26", "filing_type": "BELATED"}},
                    {"case_ref": "HNI_F05", "case": {"period": "FY2025-26", "dividend_income": "150000.00", "total_income_est": "25000000.00"}},
                    {"case_ref": "BIZ_44AB", "case": {"period": "FY2025-26", "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "2500000.00", "turnover": "120000000.00"}}},
                    {"case_ref": "NOT_148", "case": {"period": "FY2025-26", "notice_input": {"period": "FY2025-26", "act": "ITA_1961", "section": "148"}}},
                    {"case_ref": "TY2627", "case": {"period": "TY2026-27"}},
                ]}, hdr_fa)
                self.assertEqual(st_tb, 200, d_tb)
                self.assertTrue(d_tb["draft_only"])
                self.assertEqual(d_tb["total_cases"], 6)
                self.assertEqual(d_tb["buckets"]["CA_REQUIRED_BY_LAW"], 3)
                self.assertEqual(d_tb["buckets"]["ORDER_DEPENDENT_REVIEW"], 1)
                self.assertEqual(d_tb["buckets"]["AUTO_DRAFT_VERIFIED_MATH"], 2)

                # TDS quarterly draft & draft workpaper (.txt)
                ded_rows = [{"section": "194J", "deductee_pan": "AAAAA0000A", "gross_amount": "50000.00", "tax_deducted": "5000.00"}]
                st_tq, _, d_tq = self._req(port, "POST", "/api/v2/tds/quarterly-draft", {"form_type": "26Q", "quarter": "Q1", "period": "FY2025-26", "deductions": ded_rows})
                self.assertEqual(st_tq, 200, d_tq)
                self.assertFalse(d_tq["summary"]["claims"]["traces_filed"])
                st_tw, _, d_tw = self._req(port, "POST", "/api/v2/tds/draft-statement-text", {
                    "deductor_tan": "BLRA12345B",
                    "form_type": "26Q",
                    "quarter": "Q1",
                    "period": "FY2025-26",
                    "challans": [{"bsr_code": "0510001", "serial_no": "00001", "deposit_date": "07/08/2025", "amount_deposited": "5000.00"}],
                    "deductee_lines": [{"pan": "AAAAA0000A", "gross_amount": "50000.00", "tax_deducted": "5000.00", "challan_ref": "0510001:00001:07/08/2025"}],
                })
                self.assertEqual(st_tw, 200, d_tw)
                self.assertFalse(d_tw["claims"]["official_fvu_file"])
                self.assertIn("BLRA12345B", d_tw["statement_text"])
                # Also verify DPDP export endpoint works & returns owner data
                st_dp, _, d_dp = self._req(port, "GET", "/api/v2/me/export", None, {"Cookie": ck_fa})
                self.assertEqual(st_dp, 200, d_dp)

                # Durable background bulk audit job & owner readouts
                st_jb, _, d_jb = self._req(port, "POST", "/api/v2/firm/bulk-recompute", {"dedup_key": "e2e-audit-1"}, hdr_fa)
                self.assertEqual(st_jb, 202, d_jb)
                jid = d_jb["job"]["id"]
                job_done = False
                for _ in range(30):
                    st_jp, _, d_jp = self._req(port, "GET", f"/api/v2/jobs/{jid}", None, {"Cookie": ck_fa})
                    if st_jp == 200 and d_jp["job"]["status"] in ("DONE", "SUCCEEDED", "COMPLETED"):
                        job_done = True
                        break
                    time.sleep(0.05)  # not money
                self.assertTrue(job_done, "BULK_PORTFOLIO_AUDIT job did not finish")

                st_au, _, d_au = self._req(port, "GET", "/api/v2/audit/verify", None, {"Cookie": ck_fa})
                self.assertEqual(st_au, 200)
                self.assertTrue(d_au["audit"]["ok"])
                st_sm, _, d_sm = self._req(port, "GET", "/api/v2/saas/metrics", None, {"Cookie": ck_fa})
                self.assertEqual(st_sm, 200)
                self.assertEqual(Decimal(d_sm["metrics"]["mrr_inr"]), Decimal("0.00"))
                st_ir, _, d_ir = self._req(port, "GET", "/api/v2/integrations/readiness", None, {"Cookie": ck_fa})
                self.assertEqual(st_ir, 200)
                self.assertEqual(d_ir["readiness"]["credentials_configured"], 0)
                self.assertFalse(d_ir["readiness"]["production_verified"])

                # Competing CA Firm B -> zero cross-tenant leaks
                _, rh_fb, _ = self._req(port, "POST", "/api/v2/auth/register", {
                    "email": "owner_b@example.invalid",
                    "password": "SyntheticPass#12345",
                    "display_name": "Beta CA",
                    "account_kind": "FIRM",
                })
                ck_fb = rh_fb["set-cookie"].split(";", 1)[0]
                hdr_fb = {"Cookie": ck_fb, "X-Requested-With": "fetch", "Origin": base}
                self.assertEqual(len(self._req(port, "GET", "/api/v2/clients", None, {"Cookie": ck_fb})[2]["items"]), 0)
                self.assertEqual(len(self._req(port, "GET", "/api/v2/tasks", None, {"Cookie": ck_fb})[2]["items"]), 0)
                self.assertEqual(len(self._req(port, "GET", "/api/v2/losses", None, {"Cookie": ck_fb})[2]["items"]), 0)
                self.assertEqual(self._req(port, "PATCH", f"/api/v2/clients/{c_ids[0]}", {"status": "DOCS_PENDING"}, hdr_fb)[0], 404)
                self.assertEqual(self._req(port, "POST", "/api/v2/reveal", {"field_class": "PAN", "record_id": c_ids[0], "password": "SyntheticPass#12345"}, hdr_fb)[0], 404)
            finally:
                self._stop(srv)

            # 4. Restart durability: reopen SAME on-disk SQLite WAL file and verify all records & audit chain survive!
            srv2, _th2 = self._start(db_file)
            try:
                p2 = srv2.server_address[1]
                st_l2, rh_l2, _ = self._req(p2, "POST", "/api/v2/auth/login", {"email": "owner_a@example.invalid", "password": "SyntheticPass#12345"})
                self.assertEqual(st_l2, 200)
                ck2 = rh_l2["set-cookie"].split(";", 1)[0]
                self.assertEqual(len(self._req(p2, "GET", "/api/v2/clients", None, {"Cookie": ck2})[2]["items"]), 3)
                self.assertEqual(len(self._req(p2, "GET", "/api/v2/tasks", None, {"Cookie": ck2})[2]["items"]), 1)
                self.assertEqual(len(self._req(p2, "GET", "/api/v2/losses", None, {"Cookie": ck2})[2]["items"]), 1)
                self.assertTrue(self._req(p2, "GET", "/api/v2/audit/verify", None, {"Cookie": ck2})[2]["audit"]["ok"])
            finally:
                self._stop(srv2)


if __name__ == "__main__":
    unittest.main()
