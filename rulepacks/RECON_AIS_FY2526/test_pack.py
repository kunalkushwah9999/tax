"""Tests for RECON_AIS_FY2526 (WP B05)."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
PACK_DIR = Path(__file__).resolve().parent; sys.path.insert(0, str(PACK_DIR))
import reference_model as rm
class T(unittest.TestCase):
    def test_scenarios(self):
        for s in json.loads((PACK_DIR / "scenarios.json").read_text())["scenarios"]:
            out = rm.run(s["input"]); self.assertEqual(out["results"]["mismatch_count"], s["mc"], s["id"]); self.assertFalse(out["results"]["auto_corrected"]); self.assertTrue(all(v is False for v in out["claims"].values()))
    def test_blocks(self):
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "ais_entries": [], "return_entries": []})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
if __name__ == "__main__": unittest.main()
