"""Tests for BUSINESS_BP_FY2526 (WP B14)."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
PACK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PACK_DIR))
import reference_model as rm
class T(unittest.TestCase):
    def test_scenarios(self):
        for s in json.loads((PACK_DIR / "scenarios.json").read_text())["scenarios"]:
            out = rm.run(s["input"])
            self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", s["id"])
            self.assertEqual(out["results"]["taxable_business_income"], s["exp"], s["id"])
            self.assertEqual(out["results"]["tax_audit_44ab_required"], s["aud"], s["id"])
            self.assertTrue(all(v is False for v in out["claims"].values()))
    def test_blocks(self):
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961"})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "x": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "turnover": "-1.00"})["status"], "SCOPE_BLOCKED")
if __name__ == "__main__": unittest.main()
