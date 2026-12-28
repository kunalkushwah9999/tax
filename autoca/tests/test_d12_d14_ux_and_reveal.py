"""WP D12/D13/D14 tests: PDF confirm gate, reveal modal, privacy facts, EN/HI parity."""
from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "web" / "index.html"
APP_JS = ROOT / "web" / "src" / "app.js"
RENDER_V3 = ROOT / "web" / "src" / "render_v3.js"
I18N_JS = ROOT / "web" / "src" / "i18n.js"
APP_CSS = ROOT / "web" / "styles" / "app.css"


class TestD12ToD14UxAndReveal(unittest.TestCase):
    def test_d12_pdf_never_auto_writes_before_confirmation(self) -> None:
        html = INDEX.read_text(encoding="utf-8")
        js = APP_JS.read_text(encoding="utf-8")
        for el_id in ("pdf-review-gate", "pdf-review-banner", "pdf-review-summary", "pdf-confirm-chk", "btn-pdf-confirm-apply", "btn-pdf-discard"):
            self.assertIn(f'id="{el_id}"', html)
        self.assertIn("UNVERIFIED DRAFT", html)
        # runPdfExtract must only set pendingPdfDraft and show gate, NOT assign in-sal-gross directly
        m = re.search(r"async function runPdfExtract\(\) \{(.*?)\n\}", js, re.DOTALL)
        self.assertIsNotNone(m)
        body = m.group(1)
        self.assertIn("pendingPdfDraft =", body)
        self.assertNotIn("in-sal-gross", body)
        self.assertNotIn("in-cr-tds", body)
        self.assertIn("applyConfirmedPdfDraft", js)

    def test_d12_reveal_modal_and_auto_hide(self) -> None:
        html = INDEX.read_text(encoding="utf-8")
        js = APP_JS.read_text(encoding="utf-8")
        rv3 = RENDER_V3.read_text(encoding="utf-8")
        for el_id in ("reveal-modal", "reveal-modal-pass", "btn-reveal-confirm", "btn-reveal-cancel"):
            self.assertIn(f'id="{el_id}"', html)
        self.assertIn('autocomplete="off"', html.split('id="reveal-modal"')[1][:600])
        self.assertIn('POST", "/api/v2/reveal"', js)
        self.assertIn('data-pan-masked', rv3)
        self.assertIn('data-pan-masked', js)
        self.assertIn("30000", js)
        self.assertNotIn("window.prompt", js)

    def test_d13_privacy_facts_and_help_present(self) -> None:
        html = INDEX.read_text(encoding="utf-8")
        for el_id in ("privacy-facts-card", "privacy-facts-title", "help-card", "help-title"):
            self.assertIn(f'id="{el_id}"', html)
        self.assertIn("What we keep about you", html)
        self.assertIn("None (0 keys)", html)
        self.assertIn("15 min", html)

    def test_d14_i18n_en_hi_parity_and_css_tokens(self) -> None:
        i18n = I18N_JS.read_text(encoding="utf-8")
        css = APP_CSS.read_text(encoding="utf-8")
        required = (
            "pdfReviewBanner", "pdfConfirmLbl", "pdfConfirmBtn", "pdfDiscardBtn",
            "privacyFactsTitle", "privacyFactsSub", "pfStorage", "pfStorageVal",
            "pfSession", "pfSessionVal", "pfMask", "pfMaskVal", "pfRights", "pfRightsVal",
            "helpTitle", "revealTitle", "revealCancel", "revealConfirm",
        )
        en_blk = i18n.split("en: {")[1].split("hi: {")[0]
        hi_blk = i18n.split("hi: {")[1]
        for k in required:
            self.assertIn(f"{k}:", en_blk, f"missing EN key {k}")
            self.assertIn(f"{k}:", hi_blk, f"missing HI key {k}")
        for cls in (".doc-review-gate", ".reveal-modal-backdrop", ".reveal-modal", ".privacy-facts-grid"):
            self.assertIn(cls, css)
        # Strict CSP & no browser storage
        for p in (APP_JS, RENDER_V3, I18N_JS):
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("innerHTML", txt)
            self.assertNotIn("localStorage", txt)
            self.assertNotIn("sessionStorage", txt)
            self.assertNotIn("indexedDB", txt)


if __name__ == "__main__":
    unittest.main()
