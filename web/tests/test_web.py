"""Static CSP/security/i18n/DOM hygiene tests and same-origin HTTP asset checks for web/."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import unittest

WEB_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = WEB_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


def _collect_keys(obj: dict, prefix: str = "") -> set[str]:
    out: set[str] = set()
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(_collect_keys(v, path))
        else:
            out.add(path)
    return out


def validate_web_static(web_root: Path = WEB_DIR) -> list[str]:
    """Run all strict CSP, hygiene, money-formatting, R16, and i18n checks on web_root."""
    issues: list[str] = []
    html_path = web_root / "index.html"
    if not html_path.is_file():
        return ["missing index.html"]
    html = html_path.read_text(encoding="utf-8")

    # 1. Strict CSP & no inline scripts/styles/handlers
    if 'http-equiv="Content-Security-Policy"' not in html or "script-src 'self'" not in html or "style-src 'self'" not in html:
        issues.append("missing strict CSP meta tag")
    if "<style" in html.lower() or " style=" in html.lower():
        issues.append("inline <style> or style= forbidden")
    if re.search(r"<script\b(?![^>]*\bsrc=['\"][^'\"]+['\"][^>]*>\s*</script>)", html, re.I):
        issues.append("inline <script> forbidden")
    if re.search(r"\bon[a-z]+\s*=", html, re.I):
        issues.append("inline on*= handler forbidden")
    if "DRAFT - not reviewed by a CA - not for filing" not in html:
        issues.append("missing permanent DRAFT disclaimer")
    if "<noscript>" not in html:
        issues.append("missing <noscript> fallback for JS-disabled pricing/disclaimer")
    for req_sc in ("SC01: Anonymous Draft Tax Calculator", "SC04: Transparent Plan Summary", "SC05: Full Guided Preparation Wizard", "SC08: DPDP Privacy"):
        if req_sc not in html:
            issues.append(f"missing {req_sc} landmark in index.html")
    for req_s3 in (
        "Haan",
        "Nahi",
        "Pata nahi",
        "Suggestion only, not professional advice",
        "CA fee + platform fee - eligible credit",
        "grievance-placeholder@example.invalid",
        "DRAFT_NOT_LAUNCHED",
    ):
        if req_s3 not in html:
            issues.append(f"missing Section 3 disclosure/control {req_s3!r} in index.html")

    # 2. Scan all JS & CSS files for unsafe sinks, external requests, float math on money, or overclaims
    js_files = sorted((web_root / "src").glob("*.js"))
    if len(js_files) < 5:
        issues.append("expected modular ES modules in web/src/")

    combined_src = ""
    for fpath in [*js_files, web_root / "styles" / "main.css", html_path]:
        txt = fpath.read_text(encoding="utf-8")
        combined_src += "\n" + txt
        if re.search(r"https?://", txt, re.I):
            issues.append(f"external URL forbidden in {fpath.name}")
        for pat in (r"\bCA-approved\b", r"100%\s*accurate", r"guaranteed\s+refund"):
            if re.search(pat, txt, re.I):
                issues.append(f"overclaim {pat} in {fpath.name}")

    for js_path in js_files:
        js = js_path.read_text(encoding="utf-8")
        for sink in (r"\.innerHTML\s*=", r"\beval\s*\(", r"\bnew\s+Function\b", r"document\.write\s*\("):
            if re.search(sink, js):
                issues.append(f"unsafe JS sink {sink} in {js_path.name}")
        for fmath in (r"\bparseFloat\s*\(", r"\.toFixed\s*\(", r"\bNumber\s*\("):
            if re.search(fmath, js):
                issues.append(f"float money risk {fmath} in {js_path.name}")
        if not js_path.name == "api.js" and "Math.random" in js:
            issues.append(f"unexpected Math.random outside api.js in {js_path.name}")

    # Check format.js & payload.js contracts
    fmt_js = (web_root / "src" / "format.js").read_text(encoding="utf-8")
    if "BigInt(" not in fmt_js or "intDigits.slice(-3)" not in fmt_js:
        issues.append("format.js must use BigInt paise arithmetic and Indian -3 tail grouping")
    pay_js = (web_root / "src" / "payload.js").read_text(encoding="utf-8")
    if 'if (filingTimeliness !== "BELATED")' not in pay_js or "sanitizeSummaryLineForTimeliness" not in pay_js:
        issues.append("payload.js missing R16 belated guard")
    if "asm.workings" not in pay_js or "asm.scope_blocked" not in pay_js or "asm.warnings" not in pay_js:
        issues.append("payload.js extractAssemblerSummary must forward workings/warnings/scope_blocked")
    if "triStateToWizardFlags" not in pay_js or "UNKNOWN" not in pay_js or "BigInt(" not in pay_js:
        issues.append("payload.js missing safe Pata nahi UNKNOWN mapping or BigInt paise what-if helpers")
    css_txt = (web_root / "styles" / "main.css").read_text(encoding="utf-8")
    if "minmax(0, 1fr)" not in css_txt or "overflow-wrap: anywhere" not in css_txt or "p.money" not in css_txt:
        issues.append("main.css missing responsive minmax(0, 1fr) / overflow-wrap / p.money wrap guard")
    main_js = (web_root / "src" / "main.js").read_text(encoding="utf-8")
    if "clearUserScopedUi" not in main_js or "audErr.status === 403" not in main_js:
        issues.append("main.js missing clearUserScopedUi or PLATFORM_OPS 403 audit-verify guard")
    imp_p = web_root / "src" / "importer.js"
    if not imp_p.is_file():
        issues.append("missing web/src/importer.js preview parser")
    else:
        imp_js = imp_p.read_text(encoding="utf-8")
        for req_tok in ("USER_IMPORT_UNVERIFIED", "MANUAL_REVIEW_REQUIRED", "FORMULA_PREFIXES", "BANNED_KEYS", "MAX_IMPORT_BYTES"):
            if req_tok not in imp_js:
                issues.append(f"importer.js missing safety guard {req_tok}")
    if "downloadBlob" not in (web_root / "src" / "api.js").read_text(encoding="utf-8"):
        issues.append("api.js missing Authorization-header Blob export downloader")
    ren_js = (web_root / "src" / "render.js").read_text(encoding="utf-8")
    if "SC09: Outside Starter Calculation Scope" not in ren_js or "Open Legal Questions (ADR-011:" not in ren_js or "SC06: Detailed Rulepack Workings" not in ren_js:
        issues.append("render.js missing SC06/SC09/ADR-011 panels")

    # 3. i18n parity check (EN & HI)
    en_p = web_root / "messages" / "en.json"
    hi_p = web_root / "messages" / "hi.json"
    if not en_p.is_file() or not hi_p.is_file():
        issues.append("missing en.json or hi.json")
    else:
        en = json.loads(en_p.read_text(encoding="utf-8"), parse_float=Decimal)
        hi = json.loads(hi_p.read_text(encoding="utf-8"), parse_float=Decimal)
        if hi.get("meta", {}).get("status") != "DRAFT_TRANSLATION":
            issues.append("hi.json must mark meta.status == DRAFT_TRANSLATION")
        if _collect_keys(en) != _collect_keys(hi):
            issues.append("en.json and hi.json key mismatch")

    return issues


class WebStaticAndHttpTests(unittest.TestCase):
    """Verify web/ CSP, static hygiene, i18n parity, and same-origin HTTP asset serving."""

    def test_web_static_checks_clean(self) -> None:
        issues = validate_web_static(WEB_DIR)
        self.assertEqual(issues, [], msg=f"web static issues: {issues}")

    def test_same_origin_http_serving_csp_and_traversal_defense(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        pool = EngineWorkerPool(REPO_ROOT, size=1)
        app = TaxDeskApp(st, pool, web_dir=WEB_DIR)
        try:
            for path, ctype_pfx in (
                ("/", "text/html"),
                ("/styles/main.css", "text/css"),
                ("/src/main.js", "text/javascript"),
                ("/src/importer.js", "text/javascript"),
                ("/src/format.js", "text/javascript"),
                ("/messages/en.json", "application/json"),
                ("/messages/hi.json", "application/json"),
                ("/favicon.ico", "image/svg+xml"),
            ):
                r = app.handle("GET", path, {}, b"")
                self.assertEqual(r.status, 200, msg=path)
                self.assertTrue(r.headers["Content-Type"].startswith(ctype_pfx), msg=path)
                self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
                self.assertIsNone(r.headers.get("Access-Control-Allow-Origin"))
                if path != "/favicon.ico":
                    self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])

            # Path traversal attack -> 404 (not leaking python source!)
            r_trav = app.handle("GET", "/../integration/platform/server.py", {}, b"")
            self.assertEqual(r_trav.status, 404)
            # Non-GET on static -> 405
            r_post = app.handle("POST", "/index.html", {}, b"")
            self.assertEqual(r_post.status, 405)
        finally:
            pool.close()
            st.close()


if __name__ == "__main__":
    unittest.main()
