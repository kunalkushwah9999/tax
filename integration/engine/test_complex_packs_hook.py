"""Tests for WP A16 complex_packs_hook.py."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import complex_packs_hook as cph  # noqa: E402


class TestComplexPacksHook(unittest.TestCase):
    def test_residency_propagates_to_foreign_ftc_denial_for_rnor(self) -> None:
        ri = {"regime": "NEW", "taxpayer": {"residency": "ROR"}, "exempt_income_for_rate": {"agricultural": "200000.00"}}
        out = cph.run_complex_packs(
            ri,
            {
                "residency_facts": {"days_in_india_fy": 0, "is_indian_citizen": True, "indian_income_non_foreign": "2000000.00", "liable_to_tax_abroad": False},
                "osrc_ext": {"online_games_net_115bbj": "10000.00"},
                "agri_non_agri_income": "1000000.00",
                "foreign_ctx": {"indian_total_income": "2000000.00", "indian_total_tax": "400000.00", "foreign_entries": [{"country": "US", "income_inr": "100000.00", "foreign_tax_inr": "15000.00", "treaty_section": "90"}], "form67_filed": True},
            },
        )
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
        # Deemed resident s.6(1A) -> RNOR -> FTC strictly 0.00!
        self.assertEqual(out["resolved_residency"], "RNOR")
        self.assertEqual(out["stages"]["FOREIGN_FY2526"]["results"]["ftc_allowed_total"], "0.00")
        self.assertEqual(out["stages"]["OSRC_FY2526"]["results"]["special_tax_total"], "3000.00")
        self.assertEqual(out["stages"]["AGRI_FY2526"]["results"]["step3_slab_tax"], "50000.00")
        self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_blocked_residency_halts_pipeline(self) -> None:
        out = cph.run_complex_packs({"taxpayer": {}}, {"residency_facts": {"is_indian_citizen": True}})
        self.assertEqual(out["status"], "SCOPE_BLOCKED")
        self.assertEqual(out["blocked_pack"], "RESIDENCY_FY2526")


if __name__ == "__main__":
    unittest.main()
