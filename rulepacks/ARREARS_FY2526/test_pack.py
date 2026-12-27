"""Tests for ARREARS_FY2526 (WP B12)."""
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
            self.assertEqual(out["results"]["relief_89"], s["exp"], s["id"])
            self.assertTrue(all(v is False for v in out["claims"].values()))
    def test_blocks(self):
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "form10e_filed": True, "prior_years": [{"fy": "FY2023-24", "tax_with_share": "10.00", "tax_without_share": "0.00", "params_verified": False}]})["errors"][0]["code"], "PRIOR_YEAR_PARAMS_UNVERIFIED")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "prior_years": []})["errors"][0]["code"], "NEEDS_INFO_FORM10E")
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "form10e_filed": True, "prior_years": []})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "form10e_filed": True, "prior_years": [], "extra": 1})["errors"][0]["code"], "UNKNOWN_FIELD")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "form10e_filed": True, "current_tax_with_arrears": "10.00", "current_tax_without_share": "20.00", "prior_years": []})["status"], "SCOPE_BLOCKED")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "form10e_filed": True, "current_tax_with_arrears": "10.00", "current_tax_without_arrears": "20.00", "prior_years": []})["errors"][0]["code"], "INVALID_TAX_PAIR")
if __name__ == "__main__": unittest.main()
