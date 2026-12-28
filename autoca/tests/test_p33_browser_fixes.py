"""Permanent regression guards for Phase 33 exhaustive browser audit fixes."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.gst_engine import validate_gstin  # noqa: E402


class Phase33BrowserFixesTests(unittest.TestCase):
    def test_default_gstin_input_passes_mod36(self) -> None:
        html = (REPO_ROOT / "autoca" / "web" / "index.html").read_text(encoding="utf-8")
        # WP D15 cleared prefilled value="" per U4; verify synthetic placeholder passes Mod-36
        m = re.search(r'id="gst-in-val"[^>]*placeholder="([^"]+)"', html)
        self.assertIsNotNone(m)
        res = validate_gstin(m.group(1))
        self.assertTrue(res["valid"], f"Placeholder #gst-in-val {m.group(1)} failed Mod-36: {res}")

    def test_no_overclaim_phrase_in_autoca_html(self) -> None:
        html = (REPO_ROOT / "autoca" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("100% deterministic", html)

    def test_autoca_clears_tenant_dom_on_logout_and_erase(self) -> None:
        js = (REPO_ROOT / "autoca" / "web" / "src" / "app.js").read_text(encoding="utf-8")
        self.assertIn("function clearTenantDom()", js)
        for target in ('"firm-clients-list"', '"vault-list"', '"log-pass"', '"reg-pass"', '"staff-pass"'):
            self.assertIn(target, js)
        # Verify both btn-logout and btn-dpdp-erase invoke clearTenantDom()
        logout_idx = js.index('"btn-logout"')
        self.assertIn("clearTenantDom()", js[logout_idx:logout_idx + 400])
        erase_idx = js.index('"btn-dpdp-erase"')
        self.assertIn("clearTenantDom()", js[erase_idx:erase_idx + 400])

    def test_slice1_dynamic_wizard_rows_have_label_for_associations(self) -> None:
        js = (REPO_ROOT / "web" / "src" / "main.js").read_text(encoding="utf-8")
        emp_idx = js.index("function makeEmployerRow(")
        hp_idx = js.index("function makeHpRow(")
        build_idx = js.index("function buildWizardPayload(")
        self.assertIn("l.htmlFor = fid;", js[emp_idx:hp_idx])
        self.assertIn("inp.id = fid;", js[emp_idx:hp_idx])
        self.assertIn("tl.htmlFor = tid;", js[hp_idx:build_idx])
        self.assertIn("sel.id = tid;", js[hp_idx:build_idx])
        self.assertIn("l.htmlFor = fid;", js[hp_idx:build_idx])


if __name__ == "__main__":
    unittest.main()
