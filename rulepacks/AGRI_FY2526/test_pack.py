"""Tests for AGRI_FY2526 (WP B11)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402


class TestAgriPack(unittest.TestCase):
    def test_all_12_scenarios_exact(self) -> None:
        for sc in json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]:
            with self.subTest(id=sc["id"]):
                out = rm.run(sc["input"])
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertEqual(out["results"]["integration_applied"], sc["expected_applied"])
                self.assertEqual(out["results"]["step3_slab_tax"], sc["expected_step3"])
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_blocks_bad_inputs(self) -> None:
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "non_agri_income": "100.00", "net_agri_income": "0.00"})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "non_agri_income": "100.00", "net_agri_income": "0.00", "extra": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "BAD", "non_agri_income": "100.00", "net_agri_income": "0.00"})["errors"][0]["code"], "INVALID_REGIME")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "age_category": "BAD", "non_agri_income": "100.00", "net_agri_income": "0.00"})["errors"][0]["code"], "INVALID_AGE_CATEGORY")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "non_agri_income": "-10.00", "net_agri_income": "0.00"})["errors"][0]["code"], "INVALID_MONEY")

    def test_from_return_input_and_to_ici(self) -> None:
        out = rm.from_return_input({"regime": "BOTH", "exempt_income_for_rate": {"agricultural": "200000.00"}}, "1000000.00")
        self.assertEqual(rm.to_ici_part(out), {"exempt_income_for_rate": {"integration_applied": True, "slab_tax_with_integration": "50000.00"}})


if __name__ == "__main__":
    unittest.main()
