"""Tests for RESIDENCY_FY2526 (WP B09)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402


class TestResidencyPack(unittest.TestCase):
    def test_all_scenarios_match_expected(self) -> None:
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        for sc in data["scenarios"]:
            with self.subTest(id=sc["id"]):
                out = rm.run(sc["input"])
                self.assertEqual(out["status"], sc["expected_status"], out)
                self.assertEqual(out["results"]["residency"], sc["expected_residency"])
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_missing_facts_emit_needs_info_blocks(self) -> None:
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "is_indian_citizen": True})["errors"][0]["code"], "NEEDS_INFO_STAY_DAYS")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 10})["errors"][0]["code"], "NEEDS_INFO_CITIZENSHIP")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 120, "is_indian_citizen": True, "is_visiting_india": True})["errors"][0]["code"], "NEEDS_INFO_INDIAN_INCOME")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 0, "is_indian_citizen": True, "indian_income_non_foreign": "1600000.00"})["errors"][0]["code"], "NEEDS_INFO_TAX_LIABILITY_ABROAD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 182, "is_indian_citizen": True})["errors"][0]["code"], "NEEDS_INFO_RNOR_HISTORY")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 60, "is_indian_citizen": False})["errors"][0]["code"], "NEEDS_INFO_PREV_4Y_DAYS")

    def test_rejects_unknown_keys_bad_period_and_floats(self) -> None:
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 10, "is_indian_citizen": True, "extra": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "days_in_india_fy": 10, "is_indian_citizen": True})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 367, "is_indian_citizen": True})["status"], "SCOPE_BLOCKED")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": True, "is_indian_citizen": True})["status"], "SCOPE_BLOCKED")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "days_in_india_fy": 10, "is_indian_citizen": True, "indian_income_non_foreign": 1200000.0})["status"], "SCOPE_BLOCKED")  # not money

    def test_from_return_input_and_to_ici_part(self) -> None:
        self.assertEqual(rm.from_return_input({}, None)["status"], "SCOPE_BLOCKED")
        res = rm.from_return_input({}, {"days_in_india_fy": 182, "days_in_india_prev_7y": 730, "nr_years_in_prev_10": 0, "is_indian_citizen": True})
        self.assertEqual(rm.to_ici_part(res), {"taxpayer": {"residency": "ROR"}})


if __name__ == "__main__":
    unittest.main()
