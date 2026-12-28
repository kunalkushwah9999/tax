"""Tests for DOCS_CANON_FY2526 (WP B02)."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
PACK_DIR = Path(__file__).resolve().parent; sys.path.insert(0, str(PACK_DIR))
import reference_model as rm
class T(unittest.TestCase):
    def test_scenarios(self):
        for s in json.loads((PACK_DIR / "scenarios.json").read_text())["scenarios"]:
            out = rm.run(s["input"]); self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", s["id"]); self.assertTrue(all(v is False for v in out["claims"].values()))
    def test_blocks(self):
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "doc_type": "NOPE"})["errors"][0]["code"], "UNKNOWN_DOC_TYPE")
        self.assertEqual(rm.run({"period": "FY2025-26", "act": "ITA_1961", "doc_type": "FORM16", "doc_status": "APPROVED"})["errors"][0]["code"], "INVALID_DOC_STATUS")
        self.assertEqual(rm.run({"period": "FY2024-25", "act": "ITA_1961", "doc_type": "FORM16"})["errors"][0]["code"], "UNSUPPORTED_PERIOD")
if __name__ == "__main__": unittest.main()
