"""WP D09 / D11 tests: Simple Mode shell guard, whole-rupee hero, zero prefills, P4 reveal hygiene."""
from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "autoca" / "web"


class TestD09D11PrivacyUX(unittest.TestCase):
    def test_simple_mode_nav_cap_and_header_debloat(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        css = (WEB / "styles" / "app.css").read_text(encoding="utf-8")
        js = (WEB / "src" / "app.js").read_text(encoding="utf-8")

        tabs = re.findall(r'<button[^>]*data-tab="([^"]+)"[^>]*>', html)
        pro_tabs = re.findall(r'<button[^>]*data-tab="([^"]+)"[^>]*data-tier="pro"[^>]*>', html)
        simple_tabs = [t for t in tabs if t not in pro_tabs]
        self.assertLessEqual(len(simple_tabs), 5, f"Simple Mode must have <= 5 destinations, got {simple_tabs}")
        self.assertIn("body.easy-mode .pro-only-hdr { display: none; }", css)
        self.assertIn('body.easy-mode [data-tier="pro"] { display: none; }', css)
        self.assertIn('class="pill pill-mint pro-only-hdr"', html)
        self.assertIn('class="period-select pro-only-hdr"', html)
        # Code-level route guard, not CSS only
        self.assertIn("if (isEasyMode && PRO_ONLY_TABS.has(name))", js)

    def test_zero_prefilled_sensitive_values_and_server_masked_email(self) -> None:
        html = (WEB / "index.html").read_text(encoding="utf-8")
        js = (WEB / "src" / "app.js").read_text(encoding="utf-8")

        for fid in ("in-dob", "pf-pan", "pf-ifsc", "pf-acct", "cli-pan", "reg-name", "reg-email"):
            m = re.search(rf'id="{fid}"[^>]*>', html)
            self.assertIsNotNone(m, f"Missing input #{fid}")
            tag = m.group(0)
            self.assertIn('value=""', tag, f"Sensitive input #{fid} must not carry a prefilled value: {tag}")
            self.assertIn('autocomplete="off"', tag, f"Input #{fid} must disable autocomplete")

        self.assertIn("currentUser.email_masked", js)
        self.assertIn("r.staff.email_masked", js)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        self.assertNotIn("document.cookie", js)

    def test_reveal_auto_hide_and_whole_rupee_hero(self) -> None:
        js = (WEB / "src" / "app.js").read_text(encoding="utf-8")
        render_js = (WEB / "src" / "render.js").read_text(encoding="utf-8")
        fmt_js = (WEB / "src" / "format.js").read_text(encoding="utf-8")

        self.assertIn("hideAllRevealedSecrets", js)
        self.assertIn("visibilitychange", js)
        self.assertIn("pagehide", js)
        self.assertIn("30000", js)
        self.assertIn("export function formatInrWhole", fmt_js)
        self.assertIn("formatInrWhole(rn.total_tax", render_js)
        self.assertNotIn("0.001% CA Escalation Router", render_js)


if __name__ == "__main__":
    unittest.main()
