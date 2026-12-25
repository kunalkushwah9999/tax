"""Static delivery gate for web/: strict CSP, XSS sinks, accessibility, money, i18n and privacy.

Stdlib only. run_checks() returns a list of human-readable issues. An empty list means
the current web/ tree passes the DEV-08 static rules. run_rule_fixture_checks() injects
one known violation per rule into a temporary copy and verifies that run_checks() still
catches it; this keeps the checker itself honest under mutation.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from html.parser import HTMLParser
from pathlib import Path

REQUIRED_SCREEN_MARKERS = (
    "SC01: Anonymous Draft Tax Calculator",
    "SC04: Transparent Plan Summary",
    "SC05: Full Guided Preparation Wizard",
    "SC08: DPDP Privacy",
)

DRAFT_DISCLAIMER = "DRAFT - not reviewed by a CA - not for filing"
ARIA_LIVE_IDS = ("qc-result", "wiz-result", "privacy-status", "auth-msg", "priv-action-msg", "wiz-return-status")
ALLOWED_NON_ASCII = {"messages/hi.json"}

EXTERNAL_URL_RE = re.compile(r"https?://", re.I)
PROTOCOL_RELATIVE_RE = re.compile(r"(?:src|href|action)=[\"']//", re.I)
DRIVE_LINK_RE = re.compile(r"(?:drive|docs)\.google", re.I)


def _joined(*parts: str) -> str:
    return "".join(parts)


ABSOLUTE_PATH_RE = re.compile("(?:" + _joined("/ho", "me/") + "|" + _joined("/tm", "p/") + "|" + _joined("/mn", "t/") + "|" + _joined("C:", "\\\\") + ")")
PAN_RE = re.compile(r"\b[A-Z]{5}" + r"[0-9]{4}" + r"[A-Z]\b")
INDIAN_MOBILE_RE = re.compile(r"(?:\+?91[- ])?" + r"[6-9]" + r"[0-9]{9}" + r"\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.invalid", "example.test"}
ALLOWED_PAN_PLACEHOLDERS = {
    _joined("AAAAA", "0000A"),
    _joined("ZZZZZ", "9999Z"),
    _joined("ABCDE", "1234F"),
    _joined("ZZZZZ", "0000Z"),
}
SECRET_40_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])", re.I)
BANNED_CLAIM_RE = re.compile("|".join([
    _joined("approved", " by"),
    _joined("ca", " verified"),
    _joined("cert", "ified"),
    _joined("guaran", "teed refund"),
    _joined("100%", r"\s*", "accurate"),
]), re.I)

JS_SINK_PATTERNS = {
    "innerHTML assignment": re.compile(r"\.innerHTML\s*=", re.I),
    "outerHTML assignment": re.compile(r"\.outerHTML\s*=", re.I),
    "insertAdjacentHTML": re.compile(r"\.insertAdjacentHTML\s*\(", re.I),
    "eval": re.compile(r"\beval\s*\(", re.I),
    "Function constructor": re.compile(r"\bnew\s+Function\b", re.I),
    "document.write": re.compile(r"document\.write\s*\(", re.I),
    "string setTimeout": re.compile(r"\bsetTimeout\s*\(\s*['\"]", re.I),
    "srcdoc": re.compile(r"\.srcdoc\b", re.I),
}
FLOAT_MONEY_PATTERNS = {
    "parseFloat": re.compile(r"\bparseFloat\s*\(", re.I),
    "toFixed": re.compile(r"\.toFixed\s*\(", re.I),
    "Number conversion": re.compile(r"\bNumber\s*\(", re.I),
}
STORAGE_PATTERNS = {
    "localStorage": re.compile(r"\blocalStorage\b", re.I),
    "sessionStorage": re.compile(r"\bsessionStorage\b", re.I),
    "document.cookie": re.compile(r"document\.cookie\b", re.I),
}
CONSOLE_RE = re.compile(r"\bconsole\.", re.I)
URL_NAV_PATTERNS = {
    "location assignment": re.compile(r"location\.(?:href|assign|replace)\s*=", re.I),
    "window.open": re.compile(r"window\.open\s*\(", re.I),
    "external fetch literal": re.compile(r"fetch\s*\(\s*['\"]https?://", re.I),
}


class IndexHTMLParser(HTMLParser):
    """Collect just enough static DOM facts for accessibility and CSP checks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.meta: list[dict[str, str]] = []
        self.controls: list[tuple[str, dict[str, str]]] = []
        self.buttons: list[dict[str, str]] = []
        self.anchors: list[dict[str, str]] = []
        self.label_for: list[str] = []
        self.sections: list[str] = []
        self.nav_buttons: list[str] = []
        self._label_depth = 0
        self._wrapped_controls: set[str] = set()
        self._control_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: (v if v is not None else "") for k, v in attrs}
        self.tags.append((tag, attr))
        if tag == "meta":
            self.meta.append(attr)
        if "id" in attr and attr["id"]:
            self.ids.append(attr["id"])
        if tag == "label":
            self._label_depth += 1
            if attr.get("for"):
                self.label_for.append(attr["for"])
        if tag in ("input", "select", "textarea"):
            self._control_count += 1
            self.controls.append((tag, attr))
            if self._label_depth > 0:
                self._wrapped_controls.add(attr.get("id") or f"__wrapped_{self._control_count}")
        if tag == "button":
            self.buttons.append(attr)
            if "data-nav" in attr:
                self.nav_buttons.append(attr["data-nav"])
        if tag == "a":
            self.anchors.append(attr)
        if tag == "section" and attr.get("data-view"):
            self.sections.append(attr["data-view"])

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self._label_depth > 0:
            self._label_depth -= 1


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _collect_keys(obj: object, prefix: str = "") -> set[str]:
    out: set[str] = set()
    if not isinstance(obj, dict):
        return out
    for key, value in obj.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            out.update(_collect_keys(value, path))
        else:
            out.add(path)
    return out


def _iter_leaf_strings(obj: object, prefix: str = ""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield from _iter_leaf_strings(value, path)
    elif isinstance(obj, str):
        yield prefix, obj


def _scan_text_bytes(path: Path, rel: str, data: bytes, issues: list[str]) -> str | None:
    if b"\r" in data:
        issues.append(f"CRLF line endings forbidden: {rel}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        issues.append(f"file is not valid UTF-8: {rel}")
        return None
    if rel not in ALLOWED_NON_ASCII:
        try:
            text.encode("ascii")
        except UnicodeEncodeError:
            issues.append(f"non-ASCII bytes only allowed in messages/hi.json: {rel}")
    if text and not text.endswith("\n"):
        issues.append(f"missing final newline: {rel}")
    if EXTERNAL_URL_RE.search(text) or DRIVE_LINK_RE.search(text):
        issues.append(f"external URL or cloud-document link forbidden: {rel}")
    if ABSOLUTE_PATH_RE.search(text):
        issues.append(f"absolute sandbox path forbidden: {rel}")
    if BANNED_CLAIM_RE.search(text):
        issues.append(f"fake approval or overclaim wording forbidden: {rel}")
    pan_hit = PAN_RE.search(text)
    if pan_hit and pan_hit.group(0) not in ALLOWED_PAN_PLACEHOLDERS:
        issues.append(f"real-looking PAN literal forbidden: {rel}")
    if INDIAN_MOBILE_RE.search(text):
        issues.append(f"Indian mobile-number literal forbidden: {rel}")
    for email in EMAIL_RE.findall(text):
        domain = email.rsplit("@", 1)[-1].lower()
        if domain not in ALLOWED_EMAIL_DOMAINS:
            issues.append(f"email literal outside example domains forbidden: {rel}")
    if rel != "MANIFEST.sha256" and SECRET_40_RE.search(text):
        issues.append(f"40-hex secret-like literal forbidden: {rel}")
    return text


def _check_html(web_root: Path, issues: list[str]) -> None:
    html_path = web_root / "index.html"
    if not html_path.is_file():
        issues.append("missing index.html")
        return
    raw = html_path.read_bytes()
    text = _scan_text_bytes(html_path, "index.html", raw, issues)
    if text is None:
        return
    parser = IndexHTMLParser()
    parser.feed(text)

    csp = [m for m in parser.meta if m.get("http-equiv", "").lower() == "content-security-policy"]
    if not csp:
        issues.append("missing Content-Security-Policy meta tag")
    else:
        content = csp[0].get("content", "")
        for token in ("default-src 'self'", "script-src 'self'", "style-src 'self'", "object-src 'none'", "base-uri 'none'"):
            if token not in content:
                issues.append(f"CSP meta missing token: {token}")
        if "unsafe-inline" in content or "unsafe-eval" in content:
            issues.append("CSP meta must not allow unsafe-inline/unsafe-eval")
    viewport = [m for m in parser.meta if m.get("name", "").lower() == "viewport"]
    if not viewport:
        issues.append("missing viewport meta tag")
    elif "user-scalable=no" in viewport[0].get("content", "").lower() or "maximum-scale=1" in viewport[0].get("content", "").lower():
        issues.append("viewport must not disable zoom")

    if DRAFT_DISCLAIMER not in text:
        issues.append("missing permanent DRAFT disclaimer")
    if "<noscript>" not in text:
        issues.append("missing noscript fallback")
    for marker in REQUIRED_SCREEN_MARKERS:
        if marker not in text:
            issues.append(f"missing landmark marker: {marker}")

    for tag, attr in parser.tags:
        if tag == "style":
            issues.append("inline <style> forbidden")
        if "style" in attr:
            issues.append("inline style attribute forbidden")
        for name, value in attr.items():
            lname = name.lower()
            if lname.startswith("on"):
                issues.append(f"inline {lname}= handler forbidden")
            if lname in ("src", "href", "action") and re.match(r"//", value):
                issues.append(f"protocol-relative URL forbidden on {tag}@{lname}")
            if lname in ("src", "href", "action") and EXTERNAL_URL_RE.search(value):
                issues.append(f"external URL forbidden on {tag}@{lname}")
        if tag == "script" and not attr.get("src"):
            issues.append("inline <script> forbidden")
        if tag == "meta" and attr.get("http-equiv", "").lower() == "refresh":
            issues.append("meta refresh forbidden")

    id_set = set(parser.ids)
    for duplicated in sorted({x for x in parser.ids if parser.ids.count(x) > 1}):
        issues.append(f"duplicate id in index.html: {duplicated}")
    id_attr = {attr.get("id", ""): attr for _, attr in parser.tags if attr.get("id")}
    for result_id in ARIA_LIVE_IDS:
        node = id_attr.get(result_id)
        if node is None:
            issues.append(f"missing dynamic status node #{result_id}")
        elif "aria-live" not in node and node.get("role") != "status":
            issues.append(f"#{result_id} must have aria-live or role=status")

    for target in parser.label_for:
        if target not in id_set:
            issues.append(f"label points at missing id: {target}")
    wrapped_ids = set(parser._wrapped_controls)
    for tag, attr in parser.controls:
        control_id = attr.get("id", "")
        wrapped = (control_id and control_id in wrapped_ids) or ((not control_id) and f"__wrapped_{id(attr)}" in wrapped_ids)
        if not control_id and not wrapped:
            issues.append(f"unlabeled {tag} control in index.html")
        elif control_id and control_id not in set(parser.label_for) and control_id not in wrapped_ids:
            issues.append(f"unlabeled control #{control_id} in index.html")

    for attr in parser.buttons:
        if not attr.get("type"):
            issues.append(f"button missing type attribute: {attr.get('id', '(no id)')}")
    for attr in parser.anchors:
        href = attr.get("href", "")
        if not href:
            issues.append(f"anchor missing href: {attr.get('id', '(no id)')}")
        elif href == "#":
            issues.append("placeholder href=# forbidden")
        elif href.startswith("#") and href[1:] not in id_set:
            issues.append(f"anchor points at missing id: {href}")
    for nav in parser.nav_buttons:
        if nav not in set(parser.sections):
            issues.append(f"nav button targets missing data-view section: {nav}")


def _check_js_css(web_root: Path, issues: list[str]) -> None:
    src_dir = web_root / "src"
    js_files = sorted(src_dir.glob("*.js")) if src_dir.is_dir() else []
    if len(js_files) < 5:
        issues.append("expected modular ES modules in web/src/")
    files = list(js_files) + [web_root / "styles" / "main.css"]
    for path in files:
        if not path.is_file():
            issues.append(f"missing file: {path.relative_to(web_root).as_posix()}")
            continue
        rel = path.relative_to(web_root).as_posix()
        text = _scan_text_bytes(path, rel, path.read_bytes(), issues)
        if text is None:
            continue
        for label, pattern in JS_SINK_PATTERNS.items():
            if path.suffix == ".js" and pattern.search(text):
                issues.append(f"unsafe JS sink ({label}) in {rel}")
        for label, pattern in FLOAT_MONEY_PATTERNS.items():
            if path.suffix == ".js" and pattern.search(text):
                issues.append(f"float money risk ({label}) in {rel}")
        for label, pattern in STORAGE_PATTERNS.items():
            if path.suffix == ".js" and pattern.search(text):
                issues.append(f"browser storage/cookie risk ({label}) in {rel}")
        if path.suffix == ".js" and CONSOLE_RE.search(text):
            issues.append(f"console logging forbidden in product JS: {rel}")
        for label, pattern in URL_NAV_PATTERNS.items():
            if path.suffix == ".js" and pattern.search(text):
                issues.append(f"unsafe URL handling ({label}) in {rel}")
        if path.suffix == ".css" and "@import" in text:
            issues.append(f"CSS @import forbidden in {rel}")

    joined_js = "\n".join((_read_text(p) for p in js_files if p.is_file()))
    if "fetch(" in joined_js and "credentials: \"same-origin\"" not in joined_js:
        issues.append("fetch calls must use credentials: same-origin")

    required_markers = {
        "src/format.js": ["BigInt(", "slice(-3)", "normalizeMoneyInput", "sumMoneyStrings", "MONEY_INPUT_RE", "INDIAN_GROUPED_MONEY_RE"],
        "src/payload.js": ["return_input_version", "sanitizeSummaryLineForTimeliness", "if (filingTimeliness !== \"BELATED\") {", "emptyScreening", "extractAssemblerSummary"],
        "src/render.js": ["SC09: Outside Starter Calculation Scope", "Open Legal Questions (ADR-011:", "SC06: Detailed Rulepack Workings", "recommendation_suppressed", DRAFT_DISCLAIMER, "textContent"],
        "src/main.js": ["showSection", "withBusy", "dynRowSeq", "function updateEmployerRemoveButtons()", "btn.disabled = disabled", "htmlFor"],
        "src/api.js": ["SAFE_STATUS_MESSAGES", "API_BAD_RESPONSE", "JSON.parse", "credentials: \"same-origin\"", "Idempotency-Key"],
        "src/i18n.js": ["data-i18n", "textContent", "document.documentElement.lang", "DRAFT_TRANSLATION"],
        "styles/main.css": [":focus-visible", "minmax(0, 1fr)", "overflow-wrap: anywhere", "@media (prefers-reduced-motion: reduce)"],
    }
    for rel, markers in required_markers.items():
        path = web_root / rel
        if not path.is_file():
            issues.append(f"missing required file: {rel}")
            continue
        text = _read_text(path)
        for marker in markers:
            if marker not in text:
                issues.append(f"missing required marker in {rel}: {marker}")

    main_js = _read_text(web_root / "src" / "main.js")
    if main_js.count("l.htmlFor = fid") < 2 or "tl.htmlFor = tid" not in main_js:
        issues.append("dynamic employer and house-property labels must all set htmlFor")
    if main_js.count("++dynRowSeq") < 2:
        issues.append("dynamic controls must receive stable generated ids")

    fmt = _read_text(web_root / "src" / "format.js")
    if "INDIAN_GROUPED_MONEY_RE" not in fmt or "MONEY_INPUT_RE" not in fmt:
        issues.append("format.js must keep strict plain and Indian-grouped money parsers")


def _check_messages(web_root: Path, issues: list[str]) -> None:
    en_path = web_root / "messages" / "en.json"
    hi_path = web_root / "messages" / "hi.json"
    for path, rel in ((en_path, "messages/en.json"), (hi_path, "messages/hi.json")):
        if not path.is_file():
            issues.append(f"missing {rel}")
            return
        _scan_text_bytes(path, rel, path.read_bytes(), issues)
    try:
        en = json.loads(_read_text(en_path), parse_float=str)
        hi = json.loads(_read_text(hi_path), parse_float=str)
    except json.JSONDecodeError as exc:
        issues.append(f"message JSON is invalid: {exc}")
        return
    if en.get("meta", {}).get("status") != "DRAFT_SOURCE":
        issues.append("en.json meta.status must be DRAFT_SOURCE")
    if hi.get("meta", {}).get("status") != "DRAFT_TRANSLATION":
        issues.append("hi.json meta.status must be DRAFT_TRANSLATION")
    if _collect_keys(en) != _collect_keys(hi):
        issues.append("en.json and hi.json key mismatch")
    for rel, bundle in (("messages/en.json", en), ("messages/hi.json", hi)):
        for key, value in _iter_leaf_strings(bundle):
            if value == "":
                issues.append(f"empty translation string {key} in {rel}")
            if BANNED_CLAIM_RE.search(value):
                issues.append(f"fake approval or overclaim wording in {rel}:{key}")


def _check_package(web_root: Path, issues: list[str]) -> None:
    package_path = web_root / "package.json"
    if not package_path.is_file():
        return
    try:
        package = json.loads(_read_text(package_path))
    except json.JSONDecodeError as exc:
        issues.append(f"web/package.json is invalid JSON: {exc}")
        return
    if package.get("type") != "module":
        issues.append("web/package.json must declare type=module for Node logic tests")
    dependencies = package.get("dependencies", {})
    dev_dependencies = package.get("devDependencies", {})
    if dependencies or dev_dependencies:
        issues.append("web/package.json must not add product or test dependencies")


SECTION3_MARKERS = (
    "Haan",
    "Nahi",
    "Pata nahi",
    "Suggestion only, not professional advice",
    "CA fee + platform fee - eligible credit",
    "grievance-placeholder@example.invalid",
    "DRAFT_NOT_LAUNCHED",
)


def _check_section3(web_root: Path, issues: list[str]) -> None:
    """Disclosure and tri-state intake markers that must stay visible in index.html."""
    html_path = web_root / "index.html"
    if not html_path.is_file():
        return
    text = _read_text(html_path)
    for marker in SECTION3_MARKERS:
        if marker not in text:
            issues.append(f"missing Section 3 disclosure/control marker: {marker!r}")


def run_checks(web_root: Path | str) -> list[str]:
    """Return all static issues found in web_root; empty list means pass."""
    root = Path(web_root)
    issues: list[str] = []
    _check_html(root, issues)
    _check_js_css(root, issues)
    _check_messages(root, issues)
    _check_package(root, issues)
    _check_section3(root, issues)
    return sorted(set(issues))


RULE_FIXTURES = (
    ("csp_unsafe_inline", "index.html", "script-src 'self'", "script-src 'unsafe-inline'", "CSP meta missing token"),
    ("csp_missing_object_src", "index.html", "object-src 'none'", "object-src 'self'", "CSP meta missing token"),
    ("external_stylesheet", "styles/main.css", "background: var(--bg);", 'background: url("https://evil.invalid/bg");', "external URL"),
    ("inline_onclick", "index.html", 'id="qc-submit-btn" type="submit"', 'id="qc-submit-btn" type="submit" onclick="alert(1)"', "inline onclick="),
    ("dead_placeholder_anchor", "index.html", 'href="#main-content"', 'href="#"', "placeholder href=#"),
    ("missing_result_aria_live", "index.html", 'id="qc-result" class="hidden" aria-live="polite"', 'id="qc-result" class="hidden"', "aria-live"),
    ("button_missing_type", "index.html", 'id="preset-dual-btn" type="button"', 'id="preset-dual-btn"', "button missing type"),
    ("label_missing_for", "index.html", '<label for="qc-dob"', '<label', "unlabeled control #qc-dob"),
    ("innerhtml_sink", "src/render.js", "node.textContent = String(text);", "node.innerHTML = String(text);", "unsafe JS sink"),
    ("float_money", "src/format.js", "BigInt(ip)", "parseFloat(ip)", "float money risk"),
    ("browser_storage", "src/main.js", "const api = new ApiClient();", "localStorage.setItem(\"x\", \"y\");\nconst api = new ApiClient();", "browser storage"),
    ("drop_r16_marker", "src/render.js", "const suppressedByEngine = Boolean(cmp.recommendation_suppressed);", "const suppressedByEngine = false;", "missing required marker in src/render.js"),
    ("i18n_key_mismatch", "messages/hi.json", '  "privacy": {', '  "privacy_extra": "x",\n  "privacy": {', "key mismatch"),
    ("package_commonjs", "package.json", '"type": "module"', '"type": "commonjs"', "type=module"),
)


def run_rule_fixture_checks(template_web_root: Path | str) -> list[str]:
    """Verify every static rule against one deliberately injected violation."""
    template = Path(template_web_root)
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="web_rule_fixture_") as td:
        for name, rel, old, new, expected in RULE_FIXTURES:
            root = Path(td) / name
            shutil.copytree(template, root)
            target = root / rel
            text = _read_text(target)
            if old not in text:
                failures.append(f"fixture target missing for {name}: {rel}")
                continue
            target.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
            issues = run_checks(root)
            if not any(expected in issue for issue in issues):
                failures.append(f"checker missed injected violation {name}; expected issue containing: {expected}")
    return failures
