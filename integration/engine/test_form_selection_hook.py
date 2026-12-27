"""WP A08 tests: advisory ITR form selection hook, 50L boundary, and F01..F12 evaluation."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from form_selection_hook import suggest_itr_form  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402


def _make_ri(gross_sal: str = "1200000.00", **overrides) -> dict:
    doc = {
        "return_input_version": "1.0",
        "period": {"act": "ITA_1961", "income_fy": "2025-26", "assessment_year": "2026-27", "tax_year": None},
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1992-01-01"},
        "regime": "BOTH",
        "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
        "salary_by_employer": [{"id": "E1", "gross_salary_before_standard_deduction": gross_sal}],
        "interest": {"eligible_savings": "0.00", "eligible_bank_fd": "0.00", "nonqualifying_deposit": "0.00"},
        "house_properties": [],
        "other_sources": {
            "interest_savings": "0.00", "interest_deposits": "0.00", "interest_refund": "0.00",
            "dividends": "0.00", "family_pension": "0.00", "gifts_non_relative_total": "0.00", "winnings": "0.00",
        },
        "deductions": {"80C": "0.00", "80D": "0.00", "80CCD_1B": "0.00"},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        "fact_status": {
            "salary": "CONFIRMED", "interest": "CONFIRMED", "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED", "deductions": "CONFIRMED", "credits": "CONFIRMED",
        },
        "completeness": {"income_completeness": "CONFIRMED", "deduction_inventory_complete": True},
        "screening": {
            "business_income": False, "capital_gains": False, "house_property_income": False,
            "family_pension": False, "foreign_income": False, "foreign_assets": False,
            "foreign_signing_authority": False, "company_director": False, "unlisted_equity": False,
            "deferred_esop_tax": False, "tds_194N": False, "brought_forward_losses": False,
            "carry_forward_losses": False, "vda_income": False, "lottery_or_special_rate_income": False,
            "agricultural_income": False, "salary_exemptions_or_professional_tax": False,
            "employer_nps_deduction": False, "other_unmodelled_income_or_deduction": False,
        },
        "unmodelled_income": None,
    }
    doc.update(overrides)
    return doc


class TestFormSelectionHook(unittest.TestCase):
    def test_50l_exact_boundary_and_draft_claims(self) -> None:
        ri_at = _make_ri("5075000.00")
        adv_at = suggest_itr_form(ri_at, {"by_regime": {"NEW": {"total_income_rounded": "5000000.00"}, "OLD": {"total_income_rounded": "5000000.00"}}})
        self.assertTrue(adv_at["draft_only"])
        self.assertEqual(adv_at["claims"], {"ca_approved": False, "filing_ready": False})
        self.assertEqual(adv_at["suggested_form"], "ITR-1")

        # 50,00,000.01 must NEVER suggest ITR-1
        adv_over = suggest_itr_form(ri_at, {"by_regime": {"NEW": {"total_income_rounded": "5000000.01"}, "OLD": {"total_income_rounded": "4900000.00"}}})
        self.assertNotEqual(adv_over["suggested_form"], "ITR-1")
        self.assertEqual(adv_over["suggested_form"], "ITR-2")

    def test_never_changes_engine_tax_and_covers_f01_to_f12(self) -> None:
        orch = Orchestrator(repo_root=REPO_ROOT)
        golden = json.loads((REPO_ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"), parse_float=Decimal)
        g24 = [c for c in golden["cases"] if c["case_id"] == "G24"][0]
        g25 = [c for c in golden["cases"] if c["case_id"] == "G25"][0]
        eng24 = orch.asm_mod.run_golden_case(g24)
        eng25 = orch.asm_mod.run_golden_case(g25)
        snap24 = json.dumps(eng24, sort_keys=True)
        a24 = suggest_itr_form(_make_ri("5075000.00"), eng24)
        a25 = suggest_itr_form(_make_ri("5075010.00"), eng25)
        self.assertEqual(snap24, json.dumps(eng24, sort_keys=True))
        self.assertEqual(a24["suggested_form"], "ITR-1")
        self.assertNotEqual(a25["suggested_form"], "ITR-1")

        # Evaluate all 12 ITR reviewer cases through form_selection_hook
        itr_cases = json.loads((REPO_ROOT / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"))["cases"]
        suggested_map = {}
        for row in itr_cases:
            f = row["facts"]
            ri = _make_ri("5100000.00" if f["income_above_50_lakh"] == "YES" else "1200000.00")
            ri["taxpayer"]["residency"] = "NON_RESIDENT" if f["residency"] == "NON_RESIDENT" else "ROR"
            ri["screening"]["company_director"] = (f["director"] == "YES")
            ri["screening"]["foreign_assets"] = (f["foreign_assets"] == "YES")
            ri["screening"]["foreign_income"] = (f["foreign_income"] == "YES")
            ri["screening"]["capital_gains"] = (f["capital_gains"] != "NONE")
            ri["screening"]["business_income"] = (f["business_profession"] != "NONE")
            ctx: dict = {"total_income": "5000010.00" if f["income_above_50_lakh"] == "YES" else "1125000.00"}
            if f["house_property"] == "TWO":
                ctx["house_property_count"] = 2
            if f["capital_gains"] == "LTCG_112A_WITHIN_LIMIT":
                ctx["ltcg_112a_amount"] = "100000.00"
                ctx["has_other_capital_gains"] = False
            elif f["capital_gains"] == "OTHER":
                ctx["has_other_capital_gains"] = True
            if f["agricultural_income"] == "UP_TO_5000":
                ctx["agricultural_income"] = "5000.00"
            if f["business_profession"] == "PRESUMPTIVE_ONLY":
                ctx["business_mode"] = "PRESUMPTIVE_44ADA"
                ctx["business_turnover_or_receipts"] = "1200000.00"
            elif f["business_profession"] == "REGULAR_OR_OTHER":
                ctx["business_mode"] = "REGULAR_BOOKS"
            out = suggest_itr_form(ri, {}, ctx)
            suggested_map[row["case_id"]] = out
            self.assertEqual(out["pack_status"], "CALCULATED_UNAPPROVED", msg=row["case_id"])
            self.assertIsNotNone(out["suggested_form"], msg=row["case_id"])
            self.assertTrue(out["draft_only"])
        self.assertEqual(len(suggested_map), 12)
        self.assertEqual(suggested_map["F01"]["suggested_form"], "ITR-1")
        # ADR-011: F02 surfaces ORDER_DEPENDENT (Notif 45/2026) with ITR-2 alternative
        self.assertTrue(suggested_map["F02"]["order_dependent"])
        self.assertEqual(suggested_map["F02"]["alternative_recommended_form"], "ITR-2")
        self.assertEqual(suggested_map["F06"]["suggested_form"], "ITR-2")
        self.assertEqual(suggested_map["F11"]["suggested_form"], "ITR-3")
        self.assertEqual(suggested_map["F12"]["suggested_form"], "ITR-2")


if __name__ == "__main__":
    unittest.main()
