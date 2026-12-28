"""Phase 29 regression tests: BUG-P29-01..04, DAG LossLedger hydration, corporate actions, Rule 115 TTBR, GST cess/GSTR-9/INV-01, TDS FVU precheck."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import secrets
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry, from_return_input_v1  # noqa: E402
from autoca.backend.gst_engine import DEMO_BUYER_KA, DEMO_SUPPLIER_GSTIN, build_gstr9_annual_summary, build_tds_draft_statement_text, validate_einvoice_inv01_draft, validate_tds_fvu_draft_lines  # noqa: E402
from autoca.backend.importers import apply_corporate_actions_to_lots, compute_foreign_rsu_ttbr  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402
from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case  # noqa: E402

GOLDEN_PATH = REPO_ROOT / "taxdesk" / "golden_cases_v0.json"


class Phase29ComplexBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=2)
        cls.reg.warm()
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def _req_h(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], dict]:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
            hdrs["Content-Length"] = str(len(raw))
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        rh = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, rh, (json.loads(data.decode("utf-8")) if data else {})

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        st, _rh, data = self._req_h(method, path, body, headers)
        return st, data

    def test_01_bug_p29_01_g30_suppresses_best_regime_when_deductions_unknown(self) -> None:
        golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        g30 = next(c for c in golden["cases"] if c["case_id"] == "G30")
        ri = from_golden_case(g30)
        res = cross_verify_return(from_return_input_v1(ri), self.reg, return_input_v1=ri, period="FY2025-26")
        self.assertEqual(res["case_state"], "CA_REVIEW_REQUIRED")
        cmp_obj = res["engine_result"]["comparison"]
        self.assertIsNone(cmp_obj["cheaper_regime"])
        self.assertTrue(cmp_obj["recommendation_suppressed"])
        self.assertEqual(cmp_obj["suppression_reason"], "INCOMPLETE_DEDUCTION_INVENTORY")
        self.assertTrue(any(r["code"] == "DEDUCTION_INVENTORY_INCOMPLETE" for r in res["escalation"]["reasons"]))
        self.assertFalse(res["claims"]["independent_ca_approved"])

    def test_02_bug_p29_02_g27_preserves_unmodelled_112a_ltcg(self) -> None:
        golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        g27 = next(c for c in golden["cases"] if c["case_id"] == "G27")
        ri = from_golden_case(g27)
        res = cross_verify_return(from_return_input_v1(ri), self.reg, return_input_v1=ri, period="FY2025-26")
        self.assertEqual(res["engine_result"]["by_regime"]["NEW"]["cg_ltcg_112a_raw"], "5000.00")
        self.assertEqual(res["engine_result"]["itr_form"], "ITR-1 (Sahaj)")
        # Unmapped capital_gains=true with zero amounts escalates instead of vanishing
        res_u = cross_verify_return(
            {"taxpayer": {"dob": "1995-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "900000.00"}], "screening": {"capital_gains": True}},
            self.reg,
            period="FY2025-26",
        )
        self.assertEqual(res_u["case_state"], "CA_REVIEW_REQUIRED")
        self.assertTrue(any(r["code"] == "UNMODELED_CAPITAL_GAINS_FLAG" for r in res_u["escalation"]["reasons"]))

    def test_03_bug_p29_03_and_04_itr_form_notif_45_2026_and_itr4_112a(self) -> None:
        pool = self.reg.get("FY2025-26")
        base = {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1000000.00"}]}
        # 2 HPs allowed in ITR-1 (Notif 45/2026); 3 HPs -> ITR-2
        out_2hp = pool.compute({**base, "house_properties": [{"type": "SELF_OCCUPIED"}, {"type": "LET_OUT", "annual_rent": "180000.00"}]})
        out_3hp = pool.compute({**base, "house_properties": [{"type": "SELF_OCCUPIED"}, {"type": "SELF_OCCUPIED"}, {"type": "LET_OUT", "annual_rent": "180000.00"}]})
        self.assertEqual(out_2hp["itr_form"], "ITR-1 (Sahaj)")
        self.assertEqual(out_3hp["itr_form"], "ITR-2")
        # 44AD + LTCG 112A <= 1.25L -> ITR-4 (Sugam); NR or >1.25L -> ITR-3
        out_f10 = pool.compute({"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}, "capital_gains": {"ltcg_112a": "90000.00"}})
        out_over = pool.compute({"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}, "capital_gains": {"ltcg_112a": "125001.00"}})
        out_nr = pool.compute({"taxpayer": {"dob": "1995-06-15", "residency": "NR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}})
        self.assertEqual(out_f10["itr_form"], "ITR-4 (Sugam)")
        self.assertEqual(out_over["itr_form"], "ITR-3")
        self.assertEqual(out_nr["itr_form"], "ITR-3")

    def test_04_dag_loss_ledger_hydration_and_tenant_isolation(self) -> None:
        pw = "L#" + secrets.token_urlsafe(10)
        st, ha, _ = self._req_h("POST", "/api/v2/auth/register", {"email": "l1@example.invalid", "password": pw, "display_name": "L1", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 201)
        ba = {"Authorization": f"Bearer {ha['x-session-token']}"}
        st, hb, _ = self._req_h("POST", "/api/v2/auth/register", {"email": "l2@example.invalid", "password": pw, "display_name": "L2", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 201)
        bb = {"Authorization": f"Bearer {hb['x-session-token']}"}

        st, _ = self._req("POST", "/api/v2/losses", {"origin_fy": "FY2023-24", "loss_type": "STCL", "amount": "50000.00", "filed_within_due_date": True}, ba)
        self.assertEqual(st, 201)
        payload = {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1992-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1000000.00"}], "capital_gains": {"stcg_111a": "80000.00"}}}
        st, d1 = self._req("POST", "/api/v2/dag/execute", payload, ba)
        self.assertEqual(st, 200)
        self.assertEqual(d1["loss_ledger_plan"]["total_utilized_preview"], "50000.00")
        self.assertFalse(d1["loss_ledger_plan"]["claims"]["db_mutated"])
        # Repeat hit caches cleanly
        st, d2 = self._req("POST", "/api/v2/dag/execute", payload, ba)
        self.assertEqual(st, 200)
        self.assertGreater(d2["dag_stats"]["cache_hits"], 0)
        # Tenant B sees ZERO lots from Tenant A
        st, db = self._req("POST", "/api/v2/dag/execute", payload, bb)
        self.assertEqual(st, 200)
        self.assertIsNone(db["loss_ledger_plan"])

    def test_05_corporate_actions_and_foreign_rsu_rule115(self) -> None:
        ca = apply_corporate_actions_to_lots(
            [{"symbol": "ACME", "buy_date": "2017-01-10", "quantity": "100", "total_cost": "100000.00", "fmv_2018_total": "120000.00"}],
            [
                {"symbol": "ACME", "action_type": "BONUS", "event_date": "2017-12-01", "ratio_new": "1", "ratio_old": "1", "fmv_2018_per_share": "600.00"},
                {"symbol": "ACME", "action_type": "BONUS", "event_date": "2024-02-01", "ratio_new": "1", "ratio_old": "2", "fmv_2018_per_share": "999.00"},
                {"symbol": "ACME", "action_type": "DEMERGER", "event_date": "2025-01-15", "resulting_symbol": "ACME2", "cost_ratio_pct": "30", "ratio_new": "1", "ratio_old": "1"},
            ],
        )
        self.assertEqual(ca["total_adjusted_cost"], "100000.00")
        post_bonus = [l for l in ca["lots"] if l["symbol"] == "ACME" and l["buy_date"] == "2024-02-01"][0]
        self.assertEqual(post_bonus["fmv_2018_total"], "0.00")  # post-Jan-2018 bonus gets NO grandfathering
        pre_bonus = [l for l in ca["lots"] if l["symbol"] == "ACME" and l["buy_date"] == "2017-12-01"][0]
        self.assertEqual(pre_bonus["fmv_2018_total"], "42000.00")  # 70% remaining of 100 * 600
        with self.assertRaises(ValueError):
            apply_corporate_actions_to_lots(
                [{"symbol": "ACME", "buy_date": "2020-01-01", "quantity": "10", "total_cost": "1000.00"}],
                [{"symbol": "ACME", "action_type": "DEMERGER", "event_date": "2024-01-01", "resulting_symbol": "X", "cost_ratio_pct": "100", "ratio_new": "1", "ratio_old": "1"}],
            )
        fx = compute_foreign_rsu_ttbr([
            {"event_type": "CAPITAL_GAIN_SALE", "event_date": "2024-03-05", "gross_amount_fx": "1000", "cost_basis_fx": "600", "foreign_tax_withheld_fx": "40", "sbi_ttbr_rate": "83.00"}
        ])
        self.assertEqual(fx["events"][0]["rule115_specified_ttbr_date"], "2024-02-29")
        self.assertEqual(fx["totals_inr"]["foreign_gain_inr_raw"], "33200.00")
        self.assertTrue(fx["form_67_required_for_ftc"])
        self.assertFalse(fx["claims"]["fx_rate_fetched_live"])
        with self.assertRaises(ValueError):
            compute_foreign_rsu_ttbr([{"event_type": "DIVIDEND", "event_date": "2025-05-10", "gross_amount_fx": "100"}])

    def test_06_gst_inv01_gstr9_and_tds_fvu_negative_guards(self) -> None:
        bad_inv = {
            "Version": "1.1",
            "TranDtls": {"SupTyp": "B2B"},
            "DocDtls": {"Typ": "INV", "No": "BAD1", "Dt": "15/07/2025"},
            "SellerDtls": {"Gstin": DEMO_SUPPLIER_GSTIN, "LglNm": "S", "Addr1": "A", "Loc": "L", "Pin": "560001", "Stcd": "29"},
            "BuyerDtls": {"Gstin": DEMO_BUYER_KA, "LglNm": "B", "Addr1": "A", "Loc": "L", "Pin": "560001", "Stcd": "29", "Pos": "29"},
            "ItemList": [{"HsnCd": "998314", "AssAmt": "1000.00", "GstRt": "18", "IgstAmt": "180.00", "CgstAmt": "90.00", "SgstAmt": "90.00", "TotItemVal": "1360.00"}],
            "ValDtls": {"AssVal": "1000.00", "IgstVal": "180.00", "CgstVal": "90.00", "SgstVal": "90.00", "TotInvVal": "1360.00"},
        }
        ev = validate_einvoice_inv01_draft(bad_inv)
        self.assertFalse(ev["valid"])
        self.assertTrue(any("both IGST and CGST/SGST" in e["message"] for e in ev["errors"]))
        self.assertFalse(ev["claims"]["irp_signed"])

        with self.assertRaises(ValueError):
            build_gstr9_annual_summary([{}] * 13, [])
        with self.assertRaises(ValueError):
            build_gstr9_annual_summary([], [], fy="<script>alert(1)</script>")
        with self.assertRaises(ValueError):
            build_gstr9_annual_summary([], [{"itc_igst": "-1.00"}])
        with self.assertRaises(ValueError):
            build_gstr9_annual_summary([], [{"cash_paid": "-50.00"}])

        fvu_over = validate_tds_fvu_draft_lines(
            "BLRA12345B",
            [{"bsr_code": "0510001", "serial_no": "00001", "deposit_date": "07/08/2025", "amount_deposited": "1000.00"}],
            [{"pan": "AAAAA0000A", "gross_amount": "50000.00", "tax_deducted": "1500.00", "challan_ref": "0510001:00001:07/08/2025"}],
        )
        self.assertFalse(fvu_over["valid"])
        self.assertTrue(any(e["code"] == "CHALLAN_OVER_ALLOCATED" for e in fvu_over["errors"]))
        self.assertFalse(fvu_over["claims"]["fvu_validated"])

        # Draft TDS statement fails closed on invalid challan allocation (no file emitted)
        bad_txt = build_tds_draft_statement_text(
            "BLRA12345B",
            [{"bsr_code": "0510001", "serial_no": "00001", "deposit_date": "07/08/2025", "amount_deposited": "1000.00"}],
            [{"pan": "AAAAA0000A", "gross_amount": "50000.00", "tax_deducted": "1500.00", "challan_ref": "0510001:00001:07/08/2025"}],
        )
        self.assertFalse(bad_txt["ok"])
        self.assertEqual(bad_txt["statement_text"], "")
        self.assertTrue(all(v is False for v in bad_txt["claims"].values()))

        # Valid draft statement generates deterministic caret-delimited workpaper & rejects delimiter injection
        ok_txt = build_tds_draft_statement_text(
            "BLRA12345B",
            [{"bsr_code": "0510001", "serial_no": "00001", "deposit_date": "07/08/2025", "amount_deposited": "5000.00"}],
            [{"pan": "AAAAA0000A", "section": "194J", "gross_amount": "50000.00", "tax_deducted": "5000.00", "challan_ref": "0510001:00001:07/08/2025"}],
            form_type="26Q",
            quarter="Q2",
            period="FY2025-26",
        )
        self.assertTrue(ok_txt["ok"])
        self.assertIn("DRAFT_WORKPAPER_NOT_OFFICIAL_NSDL_FVU_FILE", ok_txt["statement_text"])
        self.assertEqual(ok_txt["line_count"], 5)
        self.assertTrue(all(v is False for v in ok_txt["claims"].values()))

        with self.assertRaises(ValueError):
            build_tds_draft_statement_text(
                "BLRA12345B",
                [{"bsr_code": "0510001", "serial_no": "00001", "deposit_date": "07/08/2025", "amount_deposited": "5000.00"}],
                [{"pan": "AAAAA0000A", "section": "194J^INJ", "gross_amount": "50000.00", "tax_deducted": "5000.00", "challan_ref": "0510001:00001:07/08/2025"}],
            )


if __name__ == "__main__":
    unittest.main()
