"""Semantic mutation checks for web/ static/security/i18n/R16 rules."""
from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tempfile

TESTS_DIR = Path(__file__).resolve().parent
WEB_DIR = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from test_web import validate_web_static  # noqa: E402

MUTANTS = [
    ("01_remove_csp_meta", "index.html", 'http-equiv="Content-Security-Policy"', 'data-disabled="csp"'),
    ("02_unsafe_inline_script_src", "index.html", "script-src 'self'", "script-src 'unsafe-inline'"),
    ("03_unsafe_inline_style_src", "index.html", "style-src 'self'", "style-src 'unsafe-inline'"),
    ("04_add_inline_style_attr", "index.html", '<footer class="site-footer">', '<footer class="site-footer" style="color:red">'),
    ("05_add_inline_onclick", "index.html", 'id="qc-submit-btn"', 'id="qc-submit-btn" onclick="alert(1)"'),
    ("06_add_inline_script_tag", "index.html", "</body>", "<script>window.x=1;</script></body>"),
    ("07_remove_draft_banner", "index.html", "DRAFT - not reviewed by a CA - not for filing", "Final Tax Calculation"),
    ("08_remove_noscript", "index.html", "<noscript>", "<!-- no fallback -->"),
    ("09_remove_sc04", "index.html", "SC04: Transparent Plan Summary", "Plan Summary"),
    ("10_external_cdn_in_html", "index.html", '<link rel="stylesheet" href="/styles/main.css">', '<link rel="stylesheet" href="https://cdn.example.invalid/x.css">'),
    ("11_external_font_in_css", "styles/main.css", "box-sizing: border-box;", 'box-sizing: border-box; background: url("https://evil.invalid/bg");'),
    ("12_innerhtml_in_render", "src/render.js", "node.textContent = String(text);", "node.innerHTML = String(text);"),
    ("13_eval_in_main", "src/main.js", 'showSection("calc");', 'eval("1"); showSection("calc");'),
    ("14_parsefloat_in_format", "src/format.js", "BigInt(ip)", "Number(parseFloat(ip))"),
    ("15_tofixed_in_format", "src/format.js", "fracOut.toString().padStart(2, \"0\")", "Number(0).toFixed(2)"),
    ("16_drop_r16_belated_guard", "src/payload.js", "if (filingTimeliness !== \"BELATED\") {", "if (true) {"),
    ("17_drop_sc09_panel", "src/render.js", "SC09: Outside Starter Calculation Scope", "Outside Scope"),
    ("18_drop_adr011_oq", "src/render.js", "Open Legal Questions (ADR-011: Order / Reading Ambiguity)", "Open Questions"),
    ("19_drop_draft_translation_status", "messages/hi.json", '"DRAFT_TRANSLATION"', '"FINAL"'),
    ("20_drop_hi_key_parity", "messages/hi.json", '"result_heading": "SC02: ड्राफ्ट कर तुलना"', '"extra_bad": "x"'),
    ("21_break_indian_grouping", "src/format.js", "const last3 = intDigits.slice(-3);", "const last3 = intDigits.slice(-2);"),
    ("22_ca_overclaim", "index.html", "not reviewed by a CA", "CA" + "-approved result"),
]


def main() -> int:
    # Ensure baseline passes cleanly
    baseline = validate_web_static(WEB_DIR)
    assert baseline == [], f"Baseline failed: {baseline}"

    planted = len(MUTANTS)
    killed = 0
    survived: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        tmp_web = Path(td) / "web"
        shutil.copytree(WEB_DIR, tmp_web)
        for name, rel_path, old, new in MUTANTS:
            fpath = tmp_web / rel_path
            orig = fpath.read_bytes()
            txt = orig.decode("utf-8")
            assert old in txt, f"Mutant target missing in {rel_path}: {name}"
            try:
                fpath.write_bytes(txt.replace(old, new, 1).encode("utf-8"))
                issues = validate_web_static(tmp_web)
                if len(issues) > 0:
                    killed += 1
                else:
                    survived.append(name)
            finally:
                fpath.write_bytes(orig)

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
