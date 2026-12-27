"""Tests for FOREIGN_FY2526 (WP B10)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402


class TestForeignPack(unittest.TestCase):
    def test_all_12_scenarios_exact(self) -> None:
        for sc in json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]:
            with self.subTest(id=sc["id"]):
                out = rm.run(sc["input"])
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertEqual(out["results"]["ftc_allowed_total"], sc["expected_ftc"])
                self.assertEqual(out["results"]["schedule_fa_required"], sc["expected_fa"])
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_blocks_missing_and_invalid(self) -> None:
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961"})["errors"][0]["code"], "NEEDS_INFO_FOREIGN_ENTRIES")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "foreign_entries": [{"country": "US", "income_inr": "1000.00", "foreign_tax_inr": "100.00"}]})["errors"][0]["code"], "NEEDS_INFO_FORM67")
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "foreign_entries": []})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "foreign_entries": [], "extra": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "residency": "BAD", "foreign_entries": []})["errors"][0]["code"], "INVALID_RESIDENCY")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "foreign_entries": [{"country": "US", "income_inr": "1000.00", "foreign_tax_inr": "10.00", "treaty_section": "99"}], "form67_filed": True})["errors"][0]["code"], "INVALID_TREATY_SECTION")

    def test_from_return_input_and_to_ici(self) -> None:
        out = rm.from_return_input({"taxpayer": {"residency": "ROR"}}, {"indian_total_income": "1000000.00", "indian_total_tax": "200000.00", "foreign_entries": [{"country": "US", "income_inr": "100000.00", "foreign_tax_inr": "12000.00", "treaty_section": "90"}], "form67_filed": True})
        self.assertEqual(rm.to_ici_part(out), {"credits": {"foreign_tax_credit": "12000.00"}})


if __name__ == "__main__":
    unittest.main()
