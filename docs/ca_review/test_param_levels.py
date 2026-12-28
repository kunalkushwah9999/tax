"""Tests for WP B00 docs/ca_review/make_param_levels.py."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import make_param_levels as mpl  # noqa: E402


class TestParamLevels(unittest.TestCase):
    def test_real_repo_all_h7_valid_levels(self) -> None:
        rows, counts = mpl.collect_pack_rows()
        self.assertGreater(len(rows), 50)
        bad = [lvl for lvl in counts if lvl not in mpl.VALID_LEVELS]
        self.assertEqual(bad, [], f"Non-H7 reading levels found: {bad}")
        md = mpl.render_markdown(rows, counts)
        self.assertIn("0/30", md)
        self.assertIn("DRAFT_UNAPPROVED", md)

    def test_synthetic_fixture_flags_non_h7(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "DEMO_FY2526" / "params"
            pdir.mkdir(parents=True)
            (pdir / "FY2025-26.json").write_text(
                '{"parameters": {"P1": {"id": "P1", "reading_level": "BAD_LEVEL", "citation_1961": "s.1"}}}',
                encoding="utf-8",
            )
            rows, counts = mpl.collect_pack_rows(Path(tmp))
            self.assertEqual(len(rows), 1)
            self.assertEqual(counts["BAD_LEVEL"], 1)
            md = mpl.render_markdown(rows, counts)
            self.assertIn("(NON-H7)", md)


if __name__ == "__main__":
    unittest.main()
