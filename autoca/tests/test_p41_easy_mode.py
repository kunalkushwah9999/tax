"""Static & bilingual parity regression tests for Phase 41 Simple / CA Pro frontend."""
from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "autoca" / "web"


class TestPhase41EasyMode(unittest.TestCase):
    def test_easy_mode_controls_and_default_class(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        css = (WEB / "styles" / "app.css").read_text(encoding="utf-8")
        js = (WEB / "src" / "app.js").read_text(encoding="utf-8")

        self.assertIn('<body class="easy-mode">', html)
        for token in (
            'id="mode-simple-btn"',
            'id="mode-pro-btn"',
            'id="easy-card"',
            'id="easy-income"',
            'id="easy-cash-income"',
            'id="easy-invest"',
            'id="easy-tds"',
            'id="easy-calc-btn"',
            'data-easy-role="salaried"',
            'data-easy-role="shop"',
            'data-easy-role="freelancer"',
            'data-easy-role="investor"',
        ):
            self.assertIn(token, html, f"Missing {token} in index.html")

        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("body.easy-mode .head-meta", css)
        self.assertIn("body.privacy-hidden .hero-big", css)
        self.assertIn('id="privacy-btn"', html)
        self.assertIn('id="in-dob" type="password"', html)
        self.assertIn('id="pf-pan" type="password"', html)
        self.assertIn('id="pf-acct" type="password"', html)
        self.assertIn('id="pf-ifsc" type="password"', html)
        self.assertIn('id="cli-pan" type="password"', html)
        self.assertIn('id="easy-income-hint"', html)
        self.assertIn('rupee-wrap', html)
        self.assertIn("maskEmailDisplay", js)
        self.assertIn("formatIndianUnitHint", js)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("outerHTML", js)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

    def test_bilingual_easy_keys_en_hi_parity(self) -> None:
        i18n = (WEB / "src" / "i18n.js").read_text(encoding="utf-8")
        en_block = i18n.split("en: {", 1)[1].split("  },", 1)[0]
        hi_block = i18n.split("hi: {", 1)[1].split("  },", 1)[0]
        en_keys = set(re.findall(r"^\s*([a-zA-Z0-9_]+):", en_block, flags=re.MULTILINE))
        hi_keys = set(re.findall(r"^\s*([a-zA-Z0-9_]+):", hi_block, flags=re.MULTILINE))
        self.assertEqual(en_keys, hi_keys, f"EN/HI parity mismatch: {en_keys ^ hi_keys}")
        self.assertIn("easyDoneShop", en_keys)
        self.assertIn("modePro", en_keys)


if __name__ == "__main__":
    unittest.main()
