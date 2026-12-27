"""Tests for WP A13 WHATIF_FY2526 hook and H8 belated guard."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import whatif_hook as wh  # noqa: E402


class TestWhatifHook(unittest.TestCase):
    def test_valid_fixture_on_time_runs_draft(self) -> None:
        v01 = json.loads((REPO_ROOT / "rulepacks" / "WHATIF_FY2526" / "examples" / "valid" / "V01_what-01.input.json").read_text(encoding="utf-8"))
        out = wh.run_whatif(v01)
        self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
        self.assertFalse(out["suppress_regime_savings_hint"])
        self.assertTrue(out["draft_only"])
        self.assertTrue(all(v is False for v in out["claims"].values()))

    def test_belated_unknown_revised_suppress_regime_hint(self) -> None:
        v01 = json.loads((REPO_ROOT / "rulepacks" / "WHATIF_FY2526" / "examples" / "valid" / "V01_what-01.input.json").read_text(encoding="utf-8"))
        for mode in ("BELATED", "UNKNOWN", "REVISED"):
            with self.subTest(mode=mode):
                doc = dict(v01, filing_timeliness=mode)
                out = wh.run_whatif(doc)
                self.assertEqual(out["status"], "CALCULATED_UNAPPROVED", out)
                self.assertTrue(out["suppress_regime_savings_hint"])
                self.assertIsNone(out["results"]["recommended_regime"])
                self.assertTrue(out["results"]["regime_switch_suppressed"])


if __name__ == "__main__":
    unittest.main()
