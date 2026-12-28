"""Tests for NOTICE_FY2526 (WP B06)."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
PACK_DIR = Path(__file__).resolve().parent; sys.path.insert(0, str(PACK_DIR))
import reference_model as rm
class T(unittest.TestCase):
    def test_scenarios(self):
        for s in json.loads((PACK_DIR / "scenarios.json").read_text())["scenarios"]:
            out = rm.run(s["input"]); r = out["results"]
            self.assertEqual(r["urgency"], s["u"], s["id"]); self.assertEqual(r["route"], "EXPERT_REVIEW"); self.assertFalse(r["is_legal_representation"]); self.assertTrue(all(v is False for v in out["claims"].values()))
    def test_blocks(self):
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "section": "999", "as_of_date": "2026-08-01", "response_due_date": "2026-08-05"})["errors"][0]["code"], "UNKNOWN_NOTICE_SECTION")
if __name__ == "__main__": unittest.main()
