"""Phase 30 tests: Unified Very-High-Complexity Auto-Solver, s.89(1) Rule 21A, s.54/54EC/54F, FA 2026 buyback estimator, and web wiring."""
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

from autoca.backend.complex_solver import (  # noqa: E402
    DEMO_COMPLEX_PAYLOAD,
    compute_relief_89_1_rule21a,
    estimate_fa2026_promoter_buyback,
    optimize_cg_exemptions,
)
from autoca.backend.server import create_server  # noqa: E402


class Phase30ComplexSolverTests(unittest.TestCase):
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

    def _req_h(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], dict]:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
            hdrs["Content-Length"] = str(len(raw))
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        rh = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, rh, (json.loads(data.decode("utf-8")) if data else {})

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        st, _rh, data = self._req_h(method, path, body, headers)
        return st, data

    def test_01_rule21a_relief_89_1_exact_math_and_non_negative(self) -> None:
        rel = compute_relief_89_1_rule21a({
            "current_fy": "FY2025-26",
            "current_regime": "NEW",
            "current_income_excl_arrears": "3200000.00",
            "arrears_by_year": [
                {"fy": "FY2023-24", "regime": "NEW", "taxable_income_excl_arrears": "1000000.00", "arrears_amount": "200000.00"},
            ],
        })
        # Current: +2L in 30% slab -> 62,400; FY23-24: +2L in 15% slab -> 31,200; Relief = 31,200
        self.assertEqual(rel["current_year_diff_x"], "62400.00")
        self.assertEqual(rel["prior_years_total_diff_y"], "31200.00")
        self.assertEqual(rel["relief_89_1"], "31200.00")
        self.assertTrue(rel["form_10e_required"])
        self.assertFalse(rel["claims"]["form_10e_filed"])

        # Negative diff clamps cleanly to 0.00
        rel0 = compute_relief_89_1_rule21a({
            "current_fy": "FY2025-26",
            "current_regime": "NEW",
            "current_income_excl_arrears": "1000000.00",
            "arrears_by_year": [
                {"fy": "FY2023-24", "regime": "OLD", "taxable_income_excl_arrears": "1500000.00", "arrears_amount": "200000.00"},
            ],
        })
        self.assertEqual(rel0["relief_89_1"], "0.00")
        self.assertFalse(rel0["form_10e_required"])

        # Unsupported historical FY without explicit tax diff fails closed
        with self.assertRaises(ValueError):
            compute_relief_89_1_rule21a({
                "current_fy": "FY2025-26",
                "current_regime": "NEW",
                "current_income_excl_arrears": "1500000.00",
                "arrears_by_year": [{"fy": "FY2014-15", "regime": "OLD", "taxable_income_excl_arrears": "500000.00", "arrears_amount": "50000.00"}],
            })

    def test_02_cg_exemptions_54_54ec_54f_and_fa2026_promoter_buyback(self) -> None:
        e54 = optimize_cg_exemptions({
            "asset_sold": "RESIDENTIAL_HOUSE",
            "net_sale_consideration": "15000000.00",
            "ltcg_gain": "8000000.00",
            "reinvested_residential_house": "2000000.00",
            "reinvested_54ec_bonds": "7000000.00",  # capped at 50L!
        })
        self.assertEqual(e54["exemption_54_or_54f"], "2000000.00")
        self.assertEqual(e54["exemption_54ec"], "5000000.00")
        self.assertEqual(e54["taxable_ltcg_after_exemption"], "1000000.00")

        e54f = optimize_cg_exemptions({
            "asset_sold": "LAND",
            "net_sale_consideration": "10000000.00",
            "ltcg_gain": "4000000.00",
            "reinvested_residential_house": "5000000.00",
            "reinvested_54ec_bonds": "0.00",
        })
        self.assertEqual(e54f["exemption_54_or_54f"], "2000000.00")
        self.assertEqual(e54f["taxable_ltcg_after_exemption"], "2000000.00")

        bb_co = estimate_fa2026_promoter_buyback("2500000.00", "1000000.00", "PROMOTER_DOMESTIC_CO")
        self.assertEqual(bb_co["net_capital_gain"], "1500000.00")
        self.assertEqual(bb_co["estimated_aggregate_tax"], "330000.00")
        self.assertTrue(bb_co["ca_confirmation_required"])
        bb_ind = estimate_fa2026_promoter_buyback("2500000.00", "1000000.00", "PROMOTER_NON_CORP")
        self.assertEqual(bb_ind["estimated_aggregate_tax"], "450000.00")
        bb_loss = estimate_fa2026_promoter_buyback("800000.00", "1000000.00", "PROMOTER_NON_CORP")
        self.assertEqual(bb_loss["estimated_aggregate_tax"], "0.00")

    def test_03_unified_complex_solve_http_and_0_001_pct_escalation(self) -> None:
        st, demo = self._req("GET", "/api/v2/complex/demo")
        self.assertEqual(st, 200)
        st, res = self._req("POST", "/api/v2/complex/solve", demo["demo"])
        self.assertEqual(st, 200)
        self.assertEqual(
            res["stages_executed"],
            [
                "corporate_actions",
                "broker_fifo_grandfathering",
                "foreign_rsu_rule115",
                "relief_89_1_rule21a",
                "cg_exemptions_54_54ec_54f",
                "dag_15node_dual_engine",
                "loss_ledger_fifo_hydration",
            ],
        )
        self.assertEqual(res["draft_adjustments"]["relief_89_1_rule21a"]["relief_89_1"], "31200.00")
        self.assertEqual(res["draft_adjustments"]["cg_exemptions"]["total_exemption"], "2500000.00")
        self.assertEqual(res["dag_result"]["loss_ledger_plan"]["total_utilized_preview"], "45000.00")
        self.assertIn("SCHEDULE_FA_REQUIRED", res["advisory_flags"])
        self.assertIn("FORM_10E_REQUIRED_BEFORE_ITR", res["advisory_flags"])
        self.assertFalse(res["claims"]["independent_ca_approved"])
        self.assertFalse(res["claims"]["approved"])

        # True 0.001% TY2026-27 promoter buyback STILL escalates to CA even while producing draft estimate!
        prom = {
            "period": "TY2026-27",
            "promoter_kind": "PROMOTER_DOMESTIC_CO",
            "return_data": {
                "taxpayer": {"dob": "1988-01-01", "residency": "ROR"},
                "regime": "NEW",
                "employers": [{"gross_salary": "1800000.00"}],
                "capital_gains": {"buyback_proceeds": "2500000.00", "buyback_cost": "1000000.00", "buyback_is_promoter": True},
            },
        }
        st, rp = self._req("POST", "/api/v2/complex/solve", prom)
        self.assertEqual(st, 200)
        self.assertEqual(rp["resolution_tier"], "CA_REVIEW_REQUIRED_0_001_PCT")
        self.assertTrue(rp["ca_required"])
        self.assertEqual(rp["draft_adjustments"]["fa2026_promoter_buyback_estimate"]["estimated_aggregate_tax"], "330000.00")
        self.assertFalse(rp["claims"]["independent_ca_approved"])

        # Authenticated tenant hydrates persisted DB loss lots automatically
        pw = "P30#" + secrets.token_urlsafe(10)
        st, ha, _ = self._req_h("POST", "/api/v2/auth/register", {"email": "p30@example.invalid", "password": pw, "display_name": "P30", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 201)
        ba = {"Authorization": f"Bearer {ha['x-session-token']}"}
        st, _ = self._req("POST", "/api/v2/losses", {"origin_fy": "FY2023-24", "loss_type": "STCL", "amount": "25000.00", "filed_within_due_date": True}, ba)
        self.assertEqual(st, 201)
        body_no_lots = {k: v for k, v in DEMO_COMPLEX_PAYLOAD.items() if k != "loss_ledger_lots"}
        st, r_auth = self._req("POST", "/api/v2/complex/solve", body_no_lots, ba)
        self.assertEqual(st, 200)
        self.assertEqual(r_auth["dag_result"]["loss_ledger_plan"]["total_utilized_preview"], "25000.00")


if __name__ == "__main__":
    unittest.main()
