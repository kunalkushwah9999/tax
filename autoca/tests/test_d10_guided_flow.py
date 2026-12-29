"""WP D10 tests: Haan / Nahi / Pata nahi gates, H15 NEEDS_INFO, H8 belated guard, EN/HI parity."""
from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "autoca" / "web"


class TestD10GuidedFlow(unittest.TestCase):
    def test_tri_state_gates_and_needs_info_logic(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        js = (WEB / "src" / "app.js").read_text(encoding="utf-8")
        for key in ("other", "ded", "special"):
            for val in ("HAAN", "NAHI", "PATA_NAHI"):
                self.assertIn(f'data-tri-key="{key}" data-tri-val="{val}"', html)
        self.assertIn("Quick Confirm (Yes / No / Not sure)", html)
        self.assertNotIn(">Haan<", html)
        self.assertNotIn(">Nahi<", html)
        self.assertNotIn(">Pata nahi<", html)
        self.assertIn('id="tri-needs-info-host"', html)
        self.assertIn("renderTriNeedsInfo", js)
        self.assertIn('triState.other === "PATA_NAHI"', js)
        self.assertIn('triState.ded === "PATA_NAHI"', js)
        self.assertIn('triState.special === "PATA_NAHI"', js)
        # H8 belated guard in quick-check feedback
        self.assertIn("cmp.recommendation_suppressed === true", js)
        self.assertIn("s.triBelatedNote", js)

    def test_overclaim_scan_clean_on_i18n(self) -> None:
        i18n = (WEB / "src" / "i18n.js").read_text(encoding="utf-8")
        for banned in ("CA-approved", "CA verified", "filing-ready", "guaranteed refund", "100% accurate"):
            self.assertNotIn(banned.lower(), i18n.lower(), f"Banned overclaim found: {banned}")


if __name__ == "__main__":
    unittest.main()
