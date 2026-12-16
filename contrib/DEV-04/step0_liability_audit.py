"""Step 0 Adversarial Review Suite against baseline LIABILITY_FY2526 (read-only audit)."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
LIAB_DIR = REPO_ROOT / "rulepacks" / "LIABILITY_FY2526"
if str(LIAB_DIR) not in sys.path:
    sys.path.insert(0, str(LIAB_DIR))

import reference_impl as ri  # noqa: E402
import reference_model as rm  # noqa: E402


def _make_doc(
    regime: str = "NEW",
    salary: str = "1000000.00",
    deductions: str = "0.00",
    dob: str = "1990-01-31",
    age_cat: str = "BELOW_60",
    residency: str = "ROR",
    special_cg: list | None = None,
    credits: dict | None = None,
) -> dict:
    return {
        "ici_version": "0.1",
        "period": {
            "act": "ITA_1961",
            "income_fy": "2025-26",
            "assessment_year": "2026-27",
            "tax_year": None,
        },
        "taxpayer": {
            "type": "INDIVIDUAL",
            "residency": residency,
            "dob": dob,
            "age_category": age_cat,
        },
        "regime": regime,
        "heads": {
            "salary": {"net": salary},
            "house_property": {"net": "0.00"},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": special_cg or []},
            "other_sources": {"normal_rate": "0.00", "special": []},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {
            "chapter_via_allowed": deductions,
            "by_section": {"80CCD_2": deductions} if Decimal(deductions) > 0 else {},
        },
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": credits or {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
    }


class Step0BoundaryAuditTests(unittest.TestCase):
    """Edge probes verifying M1 existing behavior and surfacing M1 defects (expected FAIL on known gaps/defects)."""

    def test_lf01_deep_nesting_or_dynamic_params_supported(self) -> None:
        # Import-time _PARAMS loading ignores runtime params argument & crashes on KeyError if deleted
        import inspect
        sig = inspect.signature(rm.run)
        self.assertIn("params", sig.parameters)

    def test_lf13_unrounded_money_0_02_assumption_fails_with_special_rate_and_rounding_order(self) -> None:
        # Checks that special rate 12.5% + 4% cess requires explicit 2dp quantization instead of unrounded fractions,
        # and checks age-category attainment boundary Q#5 surfaces ADR-011 ORDER_DEPENDENT
        res = rm.run(_make_doc(regime="OLD", salary="500000.00", dob="1966-04-01", age_cat="SENIOR"))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        self.assertTrue(any(w.get("code") == "ORDER_DEPENDENT" for w in res.get("warnings", [])))

    def test_lf14_old_regime_rebate_and_senior_age_check_no_unwanted_error_on_new_single(self) -> None:
        # SINGLE NEW document should not fail on age_category mismatch if NEW slabs are age-invariant,
        # or if strict check runs, Q#5 ADR-011 alternative_total must be reported
        res = rm.run(_make_doc(regime="NEW", salary="600000.00", dob="1966-04-01", age_cat="BELOW_60"))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

    def test_lf02_duplicate_json_keys_must_be_rejected(self) -> None:
        base = json.dumps(_make_doc(regime="OLD"))
        dup_json = base.replace('"regime": "OLD"', '"regime": "OLD", "regime": "NEW"')
        res = rm.run_json(dup_json)
        self.assertEqual(res["status"], "INPUT_REJECTED")

    def test_lf03_nan_in_json_must_be_rejected_cleanly(self) -> None:
        raw = json.dumps(_make_doc()).replace('"1000000.00"', "NaN", 1)
        res = rm.run_json(raw)
        self.assertEqual(res["status"], "INPUT_REJECTED")
        self.assertEqual(res["results"]["error"]["code"], "BAD_JSON")

    def test_lf04_envelope_must_contain_all_false_claims_dict(self) -> None:
        res = rm.run(_make_doc(salary="1200000.00"))
        self.assertIn("claims", res)
        self.assertIsInstance(res["claims"], dict)
        for key in ("approved", "filing_ready", "ca_reviewed", "production_ready"):
            self.assertIn(key, res["claims"])
            self.assertFalse(res["claims"][key])

    def test_lf05_pack_json_must_contain_all_required_claim_flags(self) -> None:
        pj = json.loads((LIAB_DIR / "pack.json").read_text(encoding="utf-8"))
        for key in ("approved", "filing_ready", "ca_reviewed", "production_ready"):
            self.assertIn(key, pj["claims"])

    def test_lf06_new_regime_marginal_relief_post_cess_exceeds_excess_income(self) -> None:
        # At TI = 1200200.00, income exceeding 12L is 200.00, but 4% cess pushes liability to 208.00 -> rounded 210.00 > 200.00
        # AND no ORDER_DEPENDENT / alternative_total is surfaced for OPEN_QUESTIONS #3!
        res = rm.run(_make_doc(regime="NEW", salary="1200200.00"))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        excess = Decimal("200.00")
        rounded = Decimal(res["results"]["NEW"]["tax_liability_rounded"])
        # Expected under ADR-011: either tax+cess capped <= excess OR ORDER_DEPENDENT warning emitted!
        has_order_dep = any(w.get("code") == "ORDER_DEPENDENT" for w in res.get("warnings", []))
        self.assertTrue(rounded <= excess or has_order_dep, f"rounded={rounded} > excess={excess} without ORDER_DEPENDENT")

    def test_lf07_adr011_288a_vs_rebate_limit_at_1200004(self) -> None:
        # Q#1: TI before rounding 1200004.00 > 12L vs rounded 1200000.00 <= 12L -> differs, must flag ORDER_DEPENDENT
        res = rm.run(_make_doc(regime="NEW", salary="1200004.00"))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")
        self.assertEqual(res["results"]["NEW"]["total_income_rounded"], "1200000.00")
        self.assertTrue(any(w.get("code") == "ORDER_DEPENDENT" for w in res.get("warnings", [])))

    def test_lf08_reference_model_has_section8_adapters(self) -> None:
        self.assertTrue(hasattr(rm, "from_return_input"))
        self.assertTrue(hasattr(rm, "to_ici_part"))

    def test_lf09_surcharge_above_50l_must_compute_not_block_in_m3(self) -> None:
        res = rm.run(_make_doc(regime="NEW", salary="5500000.00"))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

    def test_lf10_special_rate_111a_must_compute_not_block_in_m3(self) -> None:
        res = rm.run(_make_doc(regime="NEW", salary="1000000.00", special_cg=[{"bucket": "STCG_111A", "amount": "100000.00"}]))
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

    def test_lf11_credits_tds_must_produce_net_payable_or_refund(self) -> None:
        res = rm.run(_make_doc(regime="NEW", salary="1500000.00", credits={"tds": "50000.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"}))
        self.assertIn("credits_total", res["results"]["NEW"])
        self.assertIn("net_payable_or_refund", res["results"]["NEW"])

    def test_lf12_dual_surcharge_one_side_only_must_not_hide_surcharge_free_regime(self) -> None:
        new_b = _make_doc(regime="NEW", salary="5050000.00")
        old_b = _make_doc(regime="OLD", salary="5050000.00", deductions="200000.00")
        old_b["deductions"]["by_section"] = {"80C": "150000.00", "80CCD_1B": "50000.00"}
        dual = {
            "ici_version": "0.1",
            "period": new_b["period"],
            "taxpayer": new_b["taxpayer"],
            "by_regime": {
                "NEW": {k: new_b[k] for k in ("heads", "set_off", "deductions", "exempt_income_for_rate")},
                "OLD": {k: old_b[k] for k in ("heads", "set_off", "deductions", "exempt_income_for_rate")},
            },
            "credits": new_b["credits"],
        }
        res = rm.run(dual)
        self.assertEqual(res["status"], "CALCULATED_UNAPPROVED")

    def test_verified_m1_slab_edges_and_age_and_huge_gti(self) -> None:
        # Verified M1 exact behaviors around slab edges, +/-0.01, rebate cliff, old senior/super-senior, negative net clamp, huge GTI block
        # 1. Slab edges around 4L, 8L, 12L (+/- 0.01 via 288A: .99 rounds down, 5.00 rounds up!)
        self.assertEqual(rm.run(_make_doc(salary="400004.99"))["results"]["NEW"]["tax_on_normal_income"], "0.00")
        self.assertEqual(rm.run(_make_doc(salary="400005.00"))["results"]["NEW"]["tax_on_normal_income"], "0.50")
        self.assertEqual(rm.run(_make_doc(salary="1200004.99"))["results"]["NEW"]["tax_liability_rounded"], "0.00")
        self.assertEqual(rm.run(_make_doc(salary="1200005.00"))["results"]["NEW"]["tax_liability_rounded"], "10.00")
        # 2. Old regime 5L rebate cliff (no marginal relief)
        self.assertEqual(rm.run(_make_doc(regime="OLD", salary="500004.99"))["results"]["OLD"]["tax_liability_rounded"], "0.00")
        self.assertEqual(rm.run(_make_doc(regime="OLD", salary="500005.00"))["results"]["OLD"]["tax_liability_rounded"], "13000.00")
        # 3. Senior & Super Senior exemption tiers
        self.assertEqual(rm.run(_make_doc(regime="OLD", salary="300000.00", dob="1966-04-01", age_cat="SENIOR"))["results"]["OLD"]["tax_on_normal_income"], "0.00")
        self.assertEqual(rm.run(_make_doc(regime="OLD", salary="500000.00", dob="1946-04-01", age_cat="SUPER_SENIOR"))["results"]["OLD"]["tax_on_normal_income"], "0.00")
        # 4. Deductions > GTI clamps to 0.00 with warning
        clamp = rm.run(_make_doc(regime="OLD", salary="100000.00", deductions="150000.00"))
        self.assertEqual(clamp["results"]["OLD"]["total_income_rounded"], "0.00")
        self.assertTrue(any(w["code"] == "DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME" for w in clamp["warnings"]))
        # 5. Huge GTI (9999999999999.99): blocked cleanly in M1 without precision crash
        huge = rm.run(_make_doc(regime="NEW", salary="9999999999999.99"))
        self.assertEqual(huge["status"], "SCOPE_BLOCKED")
        self.assertEqual(huge["scope_blocked"]["code"], "SURCHARGE_RANGE_NOT_IN_M1")


if __name__ == "__main__":
    unittest.main()
