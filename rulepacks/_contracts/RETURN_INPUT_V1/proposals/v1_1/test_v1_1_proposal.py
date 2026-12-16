"""Tests for RETURN_INPUT v1.1 additive contract proposal."""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

PROPOSAL_DIR = Path(__file__).resolve().parent
CONTRACT_DIR = PROPOSAL_DIR.parent.parent
if str(PROPOSAL_DIR) not in sys.path:
    sys.path.insert(0, str(PROPOSAL_DIR))

from proposal_validator import validate_v1_1  # noqa: E402


class ReturnInputV11ProposalTests(unittest.TestCase):
    """Ensure all existing 1.0 valid examples remain valid and M2 additive blocks validate strictly."""

    def test_all_existing_valid_examples_stay_valid(self) -> None:
        vfiles = sorted((CONTRACT_DIR / "examples" / "valid").glob("*.json"))
        self.assertGreaterEqual(len(vfiles), 16)
        for p in vfiles:
            doc = json.loads(p.read_text(encoding="utf-8"), parse_float=Decimal)
            errs = [f for f in validate_v1_1(doc) if f["severity"] == "ERROR"]
            self.assertEqual(errs, [], msg=f"{p.name}: {errs}")

    def test_additive_v1_1_blocks_accept_valid_and_reject_invalid(self) -> None:
        base = json.loads((CONTRACT_DIR / "examples" / "valid" / "V01_zero_confirmed.json").read_text(encoding="utf-8"))
        # Additive blocks rejected under v1.0
        bad_ver = copy.deepcopy(base)
        bad_ver["vda_transactions"] = {"consideration": "10000.00", "cost_of_acquisition": "4000.00"}
        self.assertGreater(len([f for f in validate_v1_1(bad_ver) if f["severity"] == "ERROR"]), 0)

        # Accepted under v1.1
        v11 = copy.deepcopy(base)
        v11["return_input_version"] = "1.1"
        v11["capital_gains"] = {"stcg_111a": "50000.00", "ltcg_112a": "150000.00", "cg_property_count": 1}
        v11["brought_forward_losses"] = [{"assessment_year": "2024-25", "kind": "STCL", "amount": "20000.00"}]
        v11["business_profession"] = {"scheme": "44ADA", "gross_turnover_digital": "1200000.00", "declared_profit": "600000.00", "opt_out_10iea": False}
        v11["advance_tax_installments"] = {"q1_jun15": "1000.00", "q2_sep15": "2000.00", "q3_dec15": "3000.00", "q4_mar15": "4000.00"}
        v11["salary_perquisites_ext"] = {
            "rpf_contribution": "50000.00",
            "superannuation_contribution": "100000.00",
            "free_meals": {"meal_count": 100, "employer_cost_total": "10000.00", "employee_recovered": "2000.00", "is_tea_snacks_or_remote": False},
            "gift_vouchers": {"non_cash_gift_value": "6000.00", "cash_gift_value": "0.00"},
            "other_perquisites": [],
            "has_accretion_17_2_viia": False,
            "esop_or_rsu_claimed": False,
        }
        v11["salary_exemptions_ext"] = {
            "lta_details": {
                "lta_received": "60000.00",
                "actual_travel_fare_spent": "55000.00",
                "permissible_limit_fare": "48000.00",
                "within_india": True,
                "journey_count_in_block": 1,
                "block_year_prior_claims_count": 1,
            },
            "gratuity_details": {
                "gratuity_received": "700000.00",
                "employee_category": "COVERED_POGA",
                "completed_years_service": 10,
                "excess_months_service": 7,
                "last_drawn_salary_basic_da": "104000.00",
            },
            "form16_details": {
                "salary_17_1": "2000000.00",
                "perquisites_17_2": "0.00",
                "profits_in_lieu_17_3": "0.00",
                "tds_deducted": "0.00",
            },
            "employment_period": {"from_date": "2025-04-01", "to_date": "2026-03-31"},
        }
        v11["other_sources_ext"] = {
            "online_games_net": "0.00",
            "deemed_dividend": "0.00",
            "unmodelled_category": "WINNINGS_115BBJ_ONLINE_GAMING",
        }
        errs = [f for f in validate_v1_1(v11) if f["severity"] == "ERROR"]
        self.assertEqual(errs, [], msg=errs)

        # Reject bad date inside salary_exemptions_ext.employment_period
        bad_ep = copy.deepcopy(v11)
        bad_ep["salary_exemptions_ext"]["employment_period"]["from_date"] = "2025-02-30"
        self.assertGreater(len([f for f in validate_v1_1(bad_ep) if f["severity"] == "ERROR"]), 0)

        # Reject bad meal_count / float inside salary_perquisites_ext
        bad_meal = copy.deepcopy(v11)
        bad_meal["salary_perquisites_ext"]["free_meals"]["meal_count"] = True
        self.assertGreater(len([f for f in validate_v1_1(bad_meal) if f["severity"] == "ERROR"]), 0)

        # Reject float money in additive block
        bad_flt = copy.deepcopy(v11)
        bad_flt["advance_tax_installments"]["q1_jun15"] = 1000.0  # not money
        self.assertGreater(len([f for f in validate_v1_1(bad_flt) if f["severity"] == "ERROR"]), 0)

        # Reject unknown key in additive block
        bad_key = copy.deepcopy(v11)
        bad_key["capital_gains"]["bogus"] = "0.00"
        self.assertGreater(len([f for f in validate_v1_1(bad_key) if f["severity"] == "ERROR"]), 0)

        # Reject invalid unmodelled_category in other_sources_ext
        bad_ucat = copy.deepcopy(v11)
        bad_ucat["other_sources_ext"]["unmodelled_category"] = "INVALID_CAT"
        self.assertGreater(len([f for f in validate_v1_1(bad_ucat) if f["severity"] == "ERROR"]), 0)


if __name__ == "__main__":
    unittest.main()
