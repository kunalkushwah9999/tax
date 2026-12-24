"""Regression tests for Phase 25 completion fixes (BUG-P24-09/10/11, s.194S non-specified, UI wiring)."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import unittest

from autoca.backend.engine_pool import CppEngineRegistry
from autoca.backend.gst_engine import compute_tds_compliance
from autoca.backend.practice_v8 import build_compliance_calendar
from autoca.backend.verifier import cross_verify_return

ROOT = Path(__file__).resolve().parents[2]


class TestPhase25CompletionFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry()

    def test_bug_p24_10_calendar_prior_year_act_label(self) -> None:
        ty_items = build_compliance_calendar("TY2026-27")
        itr_july = [x for x in ty_items if x["category"] == "ITR" and x["due_date"] == "2026-07-31"][0]
        self.assertIn("FY2025-26 / ITA_1961", itr_july["title"])
        fy_items = build_compliance_calendar("FY2025-26")
        fy_july = [x for x in fy_items if x["category"] == "ITR" and x["due_date"] == "2025-07-31"][0]
        self.assertIn("FY2024-25 / ITA_1961", fy_july["title"])

    def test_s194s_non_specified_person_10k_threshold(self) -> None:
        spec = compute_tds_compliance("194S", Decimal("25000.00"), is_specified_person=True)
        self.assertFalse(spec["applicable"])
        self.assertEqual(spec["threshold"], "50000.00")
        non_spec = compute_tds_compliance("194S", Decimal("25000.00"), is_specified_person=False)
        self.assertTrue(non_spec["applicable"])
        self.assertEqual(non_spec["threshold"], "10000.00")
        self.assertEqual(non_spec["tds_payable"], "250.00")

    def test_bug_p24_11_promoter_buyback_ty2627_escalates_to_ca(self) -> None:
        req = {
            "taxpayer": {"dob": "1988-05-01", "residency": "ROR"},
            "employers": [{"gross_salary": "1200000.00"}],
            "capital_gains": {"buyback_proceeds": "500000.00", "buyback_cost": "200000.00", "buyback_is_ltcg": True, "buyback_is_promoter": True},
        }
        res = cross_verify_return(req, self.reg, period="TY2026-27")
        self.assertEqual(res["case_state"], "CA_REVIEW_REQUIRED")
        self.assertTrue(res["escalation"]["required"])
        codes = {r["code"] for r in res["escalation"]["reasons"]}
        self.assertIn("PROMOTER_BUYBACK_FA2026", codes)
        self.assertFalse(res["claims"]["independent_ca_approved"])

    def test_bug_p24_09_filing_date_after_due_date_warns_original_label(self) -> None:
        req = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-10-15", "due_date": "2026-07-31"},
            "employers": [{"gross_salary": "1500000.00"}],
        }
        res = cross_verify_return(req, self.reg, period="FY2025-26")
        self.assertIn("filing_type_mismatch", res["classification"])
        self.assertIn("BELATED", res["classification"]["filing_type_mismatch"])

    def test_autoca_web_wires_dag_rules_and_aria_label(self) -> None:
        html = (ROOT / "autoca/web/index.html").read_text(encoding="utf-8")
        js = (ROOT / "autoca/web/src/app.js").read_text(encoding="utf-8")
        rv8 = (ROOT / "autoca/web/src/render_v8.js").read_text(encoding="utf-8")
        self.assertIn('id="btn-run-dag"', html)
        self.assertIn('id="btn-load-rules"', html)
        self.assertIn("/api/v2/dag/execute", js)
        self.assertIn("/api/v2/rules/catalog", js)
        self.assertIn("dag_stats", js)
        self.assertIn("ruleset_sha256", js)
        self.assertIn('aria-label', rv8)


if __name__ == "__main__":
    unittest.main()
