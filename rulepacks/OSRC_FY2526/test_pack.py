"""Tests for OSRC_FY2526 (WP B01)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as rm  # noqa: E402


class TestOsrcPack(unittest.TestCase):
    def test_all_12_scenarios_exact(self) -> None:
        data = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        for sc in data["scenarios"]:
            with self.subTest(id=sc["id"]):
                out = rm.run(sc["input"])
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertEqual(out["results"]["normal_rate_total"], sc["expected_normal"])
                self.assertEqual(out["results"]["special_tax_total"], sc["expected_special_tax"])
                self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_blocks_immovable_gift_unknown_period_bad_inputs(self) -> None:
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "has_immovable_property_gift": True})["errors"][0]["code"], "IMMOVABLE_GIFT_NOT_MODELLED")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "extra": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961"})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "regime": "BAD"})["errors"][0]["code"], "INVALID_REGIME")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "has_immovable_property_gift": "yes"})["errors"][0]["code"], "INVALID_BOOL")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "gifts_exempt_marriage_or_will": 1})["errors"][0]["code"], "INVALID_BOOL")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "winnings_115bb": 1000.0})["errors"][0]["code"], "INVALID_MONEY")  # not money

    def test_from_return_input_and_to_ici_part(self) -> None:
        out = rm.from_return_input({"regime": "BOTH"}, {"winnings_115bb": "10000.00", "online_games_net_115bbj": "20000.00", "family_pension_gross": "90000.00"})
        ici = rm.to_ici_part(out)
        self.assertEqual(ici["heads"]["other_sources"]["normal_rate"], "65000.00")
        self.assertEqual(len(ici["heads"]["other_sources"]["special"]), 2)


if __name__ == "__main__":
    unittest.main()
