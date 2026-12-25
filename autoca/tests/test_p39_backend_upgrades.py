"""Phase 39 regression tests for statutory backend improvements in advanced_tax_ai, complex_solver & loss_ledger."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.advanced_tax_ai import (  # noqa: E402
    audit_prefiling_red_flags,
    check_clubbing_64_traps,
    classify_gifts_56_2_x,
    optimize_tax_loss_and_112a_harvesting,
)
from autoca.backend.complex_solver import optimize_cg_exemptions  # noqa: E402
from autoca.backend.loss_ledger import LossLedger  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402


class Phase39BackendUpgradesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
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

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        raw = json.dumps(body).encode("utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request("POST", path, body=raw, headers={"Content-Type": "application/json", "Content-Length": str(len(raw))})
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, json.loads(data.decode("utf-8"))

    def test_01_belated_s80_checks_all_forfeitable_loss_heads(self) -> None:
        eng = {"by_regime": {"NEW": {"gross_total_income": "1200000.00", "chapter_via_deductions": "0.00"}}, "comparison": {}, "filing_type": "BELATED"}
        for head, key in (("capital_gains", "stcg_111a"), ("capital_gains", "ltcg_112a"), ("business", "fno_net_profit"), ("business", "regular_net_profit")):
            req = {head: {key: "-25000.00"}}
            rf = audit_prefiling_red_flags(req, eng)
            self.assertTrue(any(f["code"] == "S80_BELATED_LOSS_FORFEITURE" for f in rf["flags"]), f"Missed {head}.{key}")

    def test_02_s44ad_2cr_to_3cr_cash_5pct_and_over_3cr_checks(self) -> None:
        eng = {"by_regime": {"NEW": {"gross_total_income": "1500000.00", "chapter_via_deductions": "0.00"}}, "comparison": {}, "filing_type": "ORIGINAL"}
        r_over = audit_prefiling_red_flags({"business": {"ad_digital_turnover": "29000000.00", "ad_cash_turnover": "2000000.00"}}, eng)
        self.assertTrue(any(f["code"] == "S44AD_INELIGIBLE_OVER_3CR" for f in r_over["flags"]))

        r_cash = audit_prefiling_red_flags({"business": {"ad_digital_turnover": "23000000.00", "ad_cash_turnover": "2000000.00"}}, eng)  # 8% cash!
        self.assertTrue(any(f["code"] == "S44AD_CASH_OVER_5PCT_BREACH" for f in r_cash["flags"]))

        r_ok_band = audit_prefiling_red_flags({"business": {"ad_digital_turnover": "24000000.00", "ad_cash_turnover": "1000000.00"}}, eng)  # 4% cash
        self.assertTrue(any(f["code"] == "S44AD_TURNOVER_CHECK" for f in r_ok_band["flags"]))

    def test_03_multi_employer_rent_sum_and_per_child_10_32(self) -> None:
        eng = {"by_regime": {"NEW": {"gross_total_income": "2000000.00", "chapter_via_deductions": "0.00"}}, "comparison": {}, "filing_type": "ORIGINAL"}
        req = {"employers": [{"rent_paid": "360000.00"}, {"rent_paid": "360000.00"}]}  # combined 7.2L > 6L
        rf = audit_prefiling_red_flags(req, eng, meta={"landlord_pan_available": False})
        codes = {f["code"] for f in rf["flags"]}
        self.assertIn("HRA_194IB_TDS_RISK", codes)
        self.assertIn("HRA_LANDLORD_PAN_REQUIRED", codes)

        c_old = check_clubbing_64_traps({"minor_child_incomes": ["1000.00", "20000.00"]}, "OLD")
        self.assertEqual(c_old["clubbed_income_estimate"], "18500.00")  # exempt 1000 + 1500 = 2500 (NOT 3000!)
        c_new = check_clubbing_64_traps({"minor_child_incomes": ["1000.00", "20000.00"]}, "NEW")
        self.assertEqual(c_new["clubbed_income_estimate"], "21000.00")

    def test_04_commas_stt_false_and_s54_two_house_note(self) -> None:
        g = classify_gifts_56_2_x([{"occasion": "OTHER", "amount": "55,000.00"}])
        self.assertEqual(g["taxable_gift_income"], "55000.00")
        hv = optimize_tax_loss_and_112a_harvesting(
            [{"symbol": "NO_STT", "asset_type": "EQUITY", "stt_paid": False, "buy_date": "2024-01-01", "quantity": "100", "cost_per_share": "100.00", "current_price": "500.00"}],
            realized_ltcg_112a="-20,000.00",
        )
        self.assertEqual(hv["tax_free_112a_gain_harvested"], "0.00")
        self.assertEqual(hv["ltcg_112a_headroom_available"], "125000.00")

        e54 = optimize_cg_exemptions({
            "asset_sold": "RESIDENTIAL_HOUSE",
            "net_sale_consideration": "1,50,00,000.00",
            "ltcg_gain": "1,50,00,000.00",
            "reinvested_residential_house": "1,50,00,000.00",
        })
        self.assertTrue(any("TWO residential houses" in n for n in e54["notes"]))

    def test_05_loss_ledger_unabsorbed_depreciation_indefinite_belated_non_salary(self) -> None:
        led = LossLedger()
        lot = led.register_loss(lot_id="DEP_1", origin_fy="FY2014-15", loss_type="UNABSORBED_DEPRECIATION", amount="1,20,000.00", filed_within_due_date=False)
        self.assertEqual(lot["expiry_fy"], "INDEFINITE")
        # Blocked against Salary
        s_res = led.apply_setoff(claim_id="CD1", target_fy="FY2025-26", target_head="SALARY", available_gain="200000.00", regime="NEW")
        self.assertEqual(s_res["total_utilized"], "0.00")
        # Allowed against LTCG even after 11 years and belated return!
        l_res = led.apply_setoff(claim_id="CD2", target_fy="FY2025-26", target_head="LTCG", available_gain="80000.00", regime="NEW")
        self.assertEqual(l_res["total_utilized"], "80000.00")
        self.assertEqual(l_res["trace"][0]["remaining"], "40000.00")

        # SQLite WAL persistence via /api/v2/losses returns INDEFINITE cleanly
        st, created = self._post("/api/v2/losses", {"origin_fy": "FY2014-15", "loss_type": "UNABSORBED_DEPRECIATION", "amount": "120000.00", "filed_within_due_date": False})
        self.assertEqual(st, 201)
        self.assertEqual(created["entry"]["expiry_fy"], "INDEFINITE")
        self.assertEqual(created["entry"]["expiry_fy_start"], 9999)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/v2/losses")
        lr = conn.getresponse()
        ldata = json.loads(lr.read().decode("utf-8"))
        conn.close()
        self.assertEqual(lr.status, 200)
        self.assertTrue(any(it["loss_type"] == "UNABSORBED_DEPRECIATION" and it["expiry_fy"] == "INDEFINITE" for it in ldata["items"]))

    def test_06_complex_solver_stage9_tds_reconciliation_escalates_discrepancy(self) -> None:
        st, res = self._post("/api/v2/complex/solve", {
            "period": "FY2025-26",
            "return_data": {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1800000.00"}]},
            "tds_recon_input": {
                "taxpayer_pan": "AAAAA0000A",
                "claimed_records": [{"deductor_tan": "BLRA12345B", "pan": "AAAAA0000A", "section": "192", "period": "FY2025-26", "cert_no": "F1", "amount": "150000.00"}],
                "authoritative_records": [{"deductor_tan": "BLRA12345B", "pan": "AAAAA0000A", "section": "192", "period": "FY2025-26", "cert_no": "A1", "amount": "120000.00"}],
            },
        })
        self.assertEqual(st, 200)
        self.assertIn("tds_reconciliation", res["stages_executed"])
        self.assertIn("TDS_RECON_DISCREPANCY", res["advisory_flags"])
        self.assertTrue(res["ca_required"])
        self.assertEqual(res["resolution_tier"], "CA_REVIEW_REQUIRED_0_001_PCT")
        self.assertEqual(res["tds_reconciliation"]["held_unmatched_claimed_total"], "30000.00")
        self.assertFalse(res["claims"]["independent_ca_approved"])


if __name__ == "__main__":
    unittest.main()
