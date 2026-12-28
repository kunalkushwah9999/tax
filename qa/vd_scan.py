"""Content scanners for verify_delivery: secrets, personal data, claims, JSON and Python rules.

Everything here reads text and returns findings. Matched secrets and personal data are never
copied into a finding (see vd_core.mask), because reports are printed in public CI logs.
All regular expressions are linear-time on hostile input; the e-mail finder is windowed
around '@' to avoid quadratic backtracking.
"""
from __future__ import annotations

import ast
import bisect
import json
import math
import re
import sys
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath

from vd_archive import OFFICE_EXT, Limits, safe_extract
from vd_core import Findings, mask

ALLOWED_STATUS = {"DRAFT_UNAPPROVED", "CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"}
BANNED_STATUS = {"APPROVED", "CA_APPROVED", "CA_REVIEWED", "FILING_READY", "PRODUCTION_READY",
                 "READY_TO_FILE", "INDEPENDENTLY_APPROVED"}
READING_LEVELS = {"PRIMARY_TEXT_READ", "EXCERPT", "SECONDARY_SOURCE", "MEMORY_ONLY", "NEEDS_VERIFICATION"}
CLAIM_KEYS = {"approved", "caapproved", "careviewed", "caverified", "independentcaapproved",
              "independentlyapproved", "filingready", "productionready", "officialutilityverified",
              "publicreleaseauthorized", "measuredscaleclaim", "scalemeasured", "caapproval"}
ENVELOPE_KEYS = ("pack_id", "pack_version", "status", "results", "workings", "warnings", "scope_blocked")
NETWORK_MODULES = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "telnetlib", "xmlrpc",
                   "requests", "poplib", "imaplib", "socketserver"}
MAX_PER_CODE = 20
MAX_AT_SIGNS = 5000
SECRET_SUFFIX_SKIP = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".woff", ".woff2", ".ttf"}

# ---------- regular expressions (built from fragments so this file never matches itself) ----------
PRIVATE_KEY = re.compile("-----BEGIN [A-Z ]*PRIVATE " + "KEY-----")
TOKENS = [
    ("AWS access key", re.compile(r"\b(?:AK" + "IA|AS" + r"IA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]" + r"_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub" + r"_pat_[A-Za-z0-9_]{22,}")),
    ("Google API key", re.compile(r"\bAI" + r"za[0-9A-Za-z_\-]{35}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("Stripe key", re.compile(r"\b[sr]k_li" + r"ve_[0-9A-Za-z]{16,}")),
    ("AI service key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}")),
    ("npm token", re.compile(r"\bnpm" + r"_[A-Za-z0-9]{36}\b")),
]
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
ASSIGNMENT = re.compile(
    r"""\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token|client[_-]?secret)\b["']?\s*[:=]\s*["']([^"'\s]{8,})["']""",
    re.IGNORECASE)
PLACEHOLDER = re.compile(r"example|synthetic|dummy|placeholder|change|replace|todo|set[_-]?me|your[_-]|x{3,}|\*{3,}|<|\$\{|env|test|fake|sample|redacted|none|null|true|false",
                         re.IGNORECASE)
PAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z](?![A-Za-z0-9])")
GSTIN = re.compile(r"(?<![A-Za-z0-9])\d{2}[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])")
AADHAAR = re.compile(r"(?<![\w.])([2-9]\d{3})[ -]?(\d{4})[ -]?(\d{4})(?!\w|\.\d)")
PHONE_INTL = re.compile(r"(?<![\w.+])\+91[ -]?[6-9]\d{4}[ -]?\d{5}(?!\w|\.\d)")
PHONE_BARE = re.compile(r"(?<![\w.+-])[6-9]\d{9}(?!\w|\.\d)")
EMAIL_LOCAL = re.compile(r"[A-Za-z0-9._%+-]{1,64}$")
EMAIL_DOMAIN = re.compile(r"[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+")
RESERVED_DOMAINS = ("example.com", "example.org", "example.net")
RESERVED_TLDS = {"example", "test", "invalid", "localhost"}
DRIVE_LINK = re.compile(r"\b(?:drive|docs)" + r"\.google\.com\b", re.IGNORECASE)
DRIVE_REF = re.compile(r"\bdrive:[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-.]+)+")
CLAIM_TRUE_TEXT = re.compile(
    r"""\b(filing[_-]?ready|production[_-]?ready|ca[_-]?(?:approved|reviewed|verified)|independent[_-]?ca[_-]?approved|official[_-]?utility[_-]?verified|public[_-]?release[_-]?authorized|measured[_-]?scale[_-]?claim)\b["']?\s*[:=]\s*["']?(true|yes)\b""",
    re.IGNORECASE)
OVERCLAIM = re.compile(
    r"\b(?:100\s*%\s*(?:accura\w+|correct)|guar" + r"anteed\s+(?:refunds?|accura\w+)|cleartax[\s-]*killer|ca[\s-]+(?:approved|verified|certified))\b",
    re.IGNORECASE)
OVERCLAIM_SOFT = re.compile(r"\b(?:filing|production)[\s-]ready\b", re.IGNORECASE)
SCALE = re.compile(
    r"\b(?:supports?|handles?|scales?\s+to|serves?|sustains?)\b[^.\n]{0,40}?\b\d[\d,.]*\s*(?:k|lakh|crore|million|m)?\+?\s*(?:concurrent\s+|simultaneous\s+|registered\s+)?(?:users?|sessions?|requests?|returns?|clients?|taxpayers?)\b",
    re.IGNORECASE)
SCALE_OK = re.compile(r"\b(?:target|targets|goal|aim|plan|planned|not[_ ]measured|unmeasured|measured|if|should|would|must|need|needs|requirement|never|no)\b",
                      re.IGNORECASE)
NEGATION = re.compile(
    r"\b(?:no|not|never|none|nothing|without|neither|nor|false|isn't|aren't|don't|doesn't|cannot|can't|won't|forbidden\w*|banned\w*|avoid\w*|prohibit\w*|until|instead|wording|claim\s+flags?|NOT_\w+)\b|\bun(?:approved|verified)\b|\bnon[- ]",
    re.IGNORECASE)

BIDI = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
ZERO_WIDTH = re.compile(r"[\u200b-\u200d\u2060\ufeff]")
SENSITIVE_NAME = re.compile(
    r"(?:^|/)(?:\.env(?:\.(?!example$|sample$|template$|dist$)[^/]*)?|id_rsa|id_dsa|id_ecdsa|id_ed25519|\.npmrc|\.netrc|\.pgpass|"
    r"credentials(?:\.json)?|service[-_]account[^/]*\.json|[^/]*\.(?:pem|key|p12|pfx|jks|keystore|kdbx))$", re.IGNORECASE)

# ---------- helpers ----------

_VD = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
       [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
       [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
       [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_VP = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
       [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
       [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_VINV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_ok(number: str) -> bool:
    """True when the digit string ends in a correct Verhoeff check digit (Aadhaar uses it)."""
    total = 0
    for index, char in enumerate(reversed(number)):
        total = _VD[total][_VP[index % 8][int(char)]]
    return total == 0


def verhoeff_digit(number: str) -> str:
    """Check digit that makes number + digit pass verhoeff_ok."""
    total = 0
    for index, char in enumerate(reversed(number)):
        total = _VD[total][_VP[(index + 1) % 8][int(char)]]
    return str(_VINV[total])


class LineIndex:
    def __init__(self, text: str):
        self.text = text
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)

    def content(self, offset: int) -> str:
        number = self.line(offset) - 1
        end = self.starts[number + 1] - 1 if number + 1 < len(self.starts) else len(self.text)
        return self.text[self.starts[number]:end][:300]


class Reporter:
    """Adds findings with a per-file, per-code cap so hostile files cannot flood the report."""

    def __init__(self, findings: Findings, rel: str):
        self.findings, self.rel, self.counts = findings, rel, {}

    def add(self, code: str, detail: str = "", line: int | None = None, severity: str | None = None,
            context: str = "") -> None:
        seen = self.counts.get(code, 0)
        self.counts[code] = seen + 1
        if seen < MAX_PER_CODE:
            self.findings.add(code, self.rel, detail, line, severity, context)
        elif seen == MAX_PER_CODE:
            self.findings.add(code, self.rel, "further matches in this file not listed", line, severity)


def classify(rel: str) -> dict:
    parts = rel.split("/")
    name = parts[-1].lower()
    is_test = (name.startswith("test") and name.endswith(".py")) or name in ("check_mutations.py", "conftest.py") \
        or "tests" in [p.lower() for p in parts[:-1]]
    hints = {"invalid", "hostile", "negative", "malformed"}
    invalid = any(p.lower() in hints for p in parts[:-1]) or any(h in name for h in hints)
    tool = re.match(r"(verify|build|make|gen|run|check|lint)_", name) is not None
    pack_code = parts[0] == "rulepacks" and name.endswith(".py") and not is_test and not tool
    return {"test": is_test, "invalid": invalid, "pack_code": pack_code, "name": name}


def negated(text: str, start: int, end: int) -> bool:
    context = text[max(0, start - 120):end + 40]
    return NEGATION.search(context) is not None


def email_is_synthetic(domain: str) -> bool:
    domain = domain.lower()
    if domain in RESERVED_DOMAINS or any(domain.endswith("." + d) for d in RESERVED_DOMAINS):
        return True
    return domain.rsplit(".", 1)[-1] in RESERVED_TLDS


# ---------- text scans (every text file) ----------

def scan_secrets_and_pii(text: str, report: Reporter, index: LineIndex, binary: bool = False) -> None:
    for match in PRIVATE_KEY.finditer(text):
        report.add("SECRET_PRIVATE_KEY", "private key block", index.line(match.start()))
    for kind, pattern in TOKENS:
        for match in pattern.finditer(text):
            report.add("SECRET_TOKEN", f"{kind}: {mask(match.group())}", index.line(match.start()))
    if binary:
        return
    for match in JWT.finditer(text):
        report.add("SECRET_JWT", mask(match.group()), index.line(match.start()))
    for match in ASSIGNMENT.finditer(text):
        value = match.group(2)
        if PLACEHOLDER.search(value) or len(set(value)) < 3:
            continue
        report.add("SECRET_ASSIGNMENT", f"{match.group(1).lower()} = {mask(value)}", index.line(match.start()),
                   context=index.content(match.start()))
    for pattern, note in ((PAN, "PAN"), (GSTIN, "GSTIN (contains a PAN)")):
        for match in pattern.finditer(text):
            report.add("PII_PAN", f"{note}: {mask(match.group())}", index.line(match.start()),
                       context=index.content(match.start()))
    for match in AADHAAR.finditer(text):
        digits = "".join(match.groups())
        if verhoeff_ok(digits):
            report.add("PII_AADHAAR", mask(digits), index.line(match.start()), context=index.content(match.start()))
    intl_spans = []
    for match in PHONE_INTL.finditer(text):
        intl_spans.append((match.start(), match.end()))
        report.add("PII_PHONE", mask(match.group()), index.line(match.start()), context=index.content(match.start()))
    for match in PHONE_BARE.finditer(text):
        if any(a <= match.start() < b for a, b in intl_spans):
            continue
        report.add("PII_PHONE_MAYBE", mask(match.group()), index.line(match.start()), context=index.content(match.start()))
    at_signs = 0
    for match in re.finditer("@", text):
        at_signs += 1
        if at_signs > MAX_AT_SIGNS:
            report.add("SCAN_LIMIT", "too many '@' characters; e-mail scan stopped early")
            break
        at = match.start()
        left = EMAIL_LOCAL.search(text, max(0, at - 64), at)
        right = EMAIL_DOMAIN.match(text, at + 1, min(len(text), at + 256))
        if not left or not right:
            continue
        domain = right.group()
        if not domain.rsplit(".", 1)[-1].isalpha() or len(domain.rsplit(".", 1)[-1]) < 2:
            continue
        if email_is_synthetic(domain):
            continue
        report.add("PII_EMAIL", f"{left.group()[:1]}***@{domain}", index.line(at), context=index.content(at))
    for match in DRIVE_LINK.finditer(text):
        report.add("DRIVE_LINK", "Google Drive/Docs host", index.line(match.start()), context=index.content(match.start()))
    for match in DRIVE_REF.finditer(text):
        report.add("DRIVE_REFERENCE", match.group()[:60], index.line(match.start()))


def scan_hidden(text: str, report: Reporter, index: LineIndex) -> None:
    for match in BIDI.finditer(text):
        report.add("TROJAN_SOURCE", f"bidirectional control character U+{ord(match.group()):04X}", index.line(match.start()))
    for match in ZERO_WIDTH.finditer(text):
        if match.start() == 0 and match.group() == "\ufeff":
            continue  # a byte-order mark at the start of a file is normal
        report.add("HIDDEN_CHARACTER", f"invisible character U+{ord(match.group()):04X}", index.line(match.start()))


def scan_claims_text(text: str, report: Reporter, index: LineIndex, relaxed: bool, structured: bool) -> None:
    sev = "S4" if relaxed else None
    if not structured:
        for match in CLAIM_TRUE_TEXT.finditer(text):
            report.add("CLAIM_TRUE", f"'{match.group(1)}' set to {match.group(2)}", index.line(match.start()), severity=sev)
    for match in OVERCLAIM.finditer(text):
        if not negated(text, match.start(), match.end()):
            report.add("OVERCLAIM", f"'{match.group()}'", index.line(match.start()), severity="S4" if relaxed else None)
    for match in OVERCLAIM_SOFT.finditer(text):
        if not negated(text, match.start(), match.end()):
            report.add("OVERCLAIM_SOFT", f"'{match.group()}'", index.line(match.start()), severity="S4" if relaxed else None)
    for match in SCALE.finditer(text):
        if not SCALE_OK.search(text[max(0, match.start() - 100):match.end() + 60]):
            report.add("SCALE_CLAIM", match.group()[:80], index.line(match.start()), severity="S4" if relaxed else None)


# ---------- JSON ----------

class _Float(float):
    """Marks a number that was written with a decimal point or exponent."""


_MONEY = {"amount", "amt", "income", "tax", "taxable", "total", "net", "gain", "gains", "loss", "limit",
          "deduction", "deductions", "rebate", "surcharge", "cess", "relief", "salary", "interest", "rent",
          "price", "fee", "premium", "threshold", "rate", "percent", "pct", "payable", "refund", "credit",
          "tds", "tcs", "exempt", "exemption", "allowance", "balance", "cost", "inr", "rupees", "paise"}
_NOT_MONEY = {"count", "counts", "mutant", "mutants", "test", "tests", "seconds", "sec", "ms", "version",
              "python", "line", "lines", "index", "size", "bytes", "number", "id", "planted", "killed",
              "failures", "errors", "ran", "timeout", "port", "seed", "scale", "width", "height", "depth",
              "length", "year", "fy", "ay", "period", "date", "schema"}


def money_like(key: str) -> bool:
    tokens = {t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Za-z][a-z]*|\d+", key)}
    return bool(tokens & _MONEY) and not (tokens & _NOT_MONEY)


def scan_json(rel: str, text: str, ctx: dict, findings: Findings) -> None:
    relaxed = ctx["invalid"]
    duplicates: list = []
    nonfinite: list = []

    def hook(pairs):
        seen = set()
        for key, _ in pairs:
            if key in seen:
                duplicates.append(key)
            seen.add(key)
        return dict(pairs)

    def constant(name):
        nonfinite.append(name)
        return None

    report = Reporter(findings, rel)
    try:
        document = json.loads(text, object_pairs_hook=hook, parse_constant=constant, parse_float=_Float)
    except (ValueError, RecursionError, MemoryError) as exc:
        report.add("JSON_INVALID", type(exc).__name__, severity="S4" if relaxed else None)
        return
    for key in duplicates[:MAX_PER_CODE]:
        report.add("JSON_DUPLICATE_KEY", f"key '{key[:40]}'", severity="S4" if relaxed else None)
    for name in nonfinite[:MAX_PER_CODE]:
        report.add("JSON_NONFINITE", name, severity="S4" if relaxed else None)
    is_pack_meta = ctx["name"] == "pack.json"
    stack = [(document, "", True)]
    while stack:
        node, key, top = stack.pop()
        if isinstance(node, dict):
            if top and is_pack_meta and "status" in node and isinstance(node["status"], str) \
                    and node["status"] not in ALLOWED_STATUS:
                report.add("CLAIM_STATUS", f"pack status '{node['status'][:40]}'")
            if {"pack_id", "results", "status"} <= set(node):
                missing = [k for k in ENVELOPE_KEYS if k not in node]
                if missing:
                    report.add("ENVELOPE_KEYS", "missing " + ", ".join(missing))
            for child_key, value in node.items():
                norm = re.sub(r"[^a-z]", "", str(child_key).lower())
                if norm in CLAIM_KEYS and (value is True or (isinstance(value, str) and value.strip().lower() in ("true", "yes"))):
                    report.add("CLAIM_TRUE", f"'{str(child_key)[:40]}' is true", severity="S4" if relaxed or ctx["test"] else None)
                if child_key == "status" and isinstance(value, str) and value.upper() in BANNED_STATUS:
                    report.add("CLAIM_STATUS", f"status '{value[:40]}'", severity="S4" if relaxed or ctx["test"] else None)
                if child_key in ("reading", "reading_level") and isinstance(value, str) \
                        and re.fullmatch(r"[A-Z_]{4,}", value) and value not in READING_LEVELS:
                    report.add("READING_LEVEL", f"'{value[:40]}'")
                stack.append((value, str(child_key), False))
        elif isinstance(node, list):
            for value in node:
                stack.append((value, key, False))
        elif isinstance(node, float):
            if math.isinf(node) or math.isnan(node):
                report.add("JSON_NONFINITE", f"value under '{key[:40]}' is not finite", severity="S4" if relaxed else None)
            elif isinstance(node, _Float) and money_like(key):
                report.add("MONEY_FLOAT", f"'{key[:40]}' = {node!r}", severity="S4" if relaxed else None,
                           context=f"'{key[:40]}' = {node!r}")
        elif isinstance(node, int) and not isinstance(node, bool):
            if abs(node) >= 1000 and money_like(key):
                report.add("MONEY_INT", f"'{key[:40]}' = {node}", severity="S4" if relaxed else None,
                           context=f"'{key[:40]}' = {node}")


# ---------- Python ----------

EXEMPT_NAME = re.compile(r"(MAX_(?:BYTES|DEPTH|ITEMS|LENGTH|INPUT)|_BYTES$|_DEPTH$|SEED|TIMEOUT)", re.IGNORECASE)
ALLOWED_DECIMALS = {Decimal(v) for v in ("0", "1", "-1", "2", "100", "0.01")}


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        base = func.value.id if isinstance(func.value, ast.Name) else ""
        return f"{base}.{func.attr}" if base else func.attr
    return ""


def scan_python(rel: str, text: str, ctx: dict, findings: Findings, local_modules: set) -> None:
    report = Reporter(findings, rel)
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        report.add("PY_SYNTAX", type(exc).__name__, getattr(exc, "lineno", None))
        return
    stdlib = getattr(sys, "stdlib_module_names", None)
    nodes = list(ast.walk(tree))
    exempt: set = set()
    decimal_args: set = set()
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and EXEMPT_NAME.search(t.id) for t in targets):
                exempt.update(id(n) for n in ast.walk(node.value))
        if isinstance(node, ast.Call) and _call_name(node).split(".")[-1] == "Decimal" and node.args:
            decimal_args.add(id(node.args[0]))
    floats: list = []
    legal: list = []
    imported: set = set()
    relaxed = ctx["test"] or ctx["invalid"]
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else \
                ([node.module] if node.module and node.level == 0 else [])
            for name in names:
                top = name.split(".")[0]
                if top in imported:
                    continue
                imported.add(top)
                if stdlib is not None and top not in stdlib and top not in local_modules:
                    report.add("NON_STDLIB_IMPORT", f"import {top}", node.lineno)
                if ctx["pack_code"] and top in NETWORK_MODULES:
                    report.add("PY_NETWORK_IMPORT", f"import {top}", node.lineno)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, float):
                floats.append(node.lineno)
            elif ctx["pack_code"] and isinstance(node.value, int) and not isinstance(node.value, bool) \
                    and abs(node.value) >= 1000 and id(node) not in exempt and id(node) not in decimal_args:
                legal.append((node.lineno, str(node.value)))
            elif ctx["pack_code"] and id(node) in decimal_args and isinstance(node.value, (int, str)) \
                    and not isinstance(node.value, bool) and id(node) not in exempt:
                try:
                    value = Decimal(str(node.value).strip())
                except InvalidOperation:
                    continue
                if value.is_finite() and value not in ALLOWED_DECIMALS:
                    legal.append((node.lineno, f"Decimal({node.value!r})"))
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            if name == "float":
                floats.append(node.lineno)
            if ctx["pack_code"] and (name in ("eval", "exec", "os.system", "os.popen", "__import__")
                                     or name.startswith("subprocess.")):
                report.add("PY_DYNAMIC_EXEC", name, node.lineno)
            if ctx["pack_code"] and name in ("json.load", "json.loads") \
                    and not any(k.arg == "parse_float" for k in node.keywords):
                report.add("PY_JSON_FLOAT_PARSE", name, node.lineno)
            for keyword in node.keywords:
                norm = re.sub(r"[^a-z]", "", (keyword.arg or "").lower())
                if norm in CLAIM_KEYS and isinstance(keyword.value, ast.Constant) and keyword.value.value is True:
                    report.add("CLAIM_TRUE", f"{keyword.arg}=True", node.lineno, severity="S4" if relaxed else None)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                    continue
                norm = re.sub(r"[^a-z]", "", key.value.lower())
                if norm in CLAIM_KEYS and isinstance(value, ast.Constant) and value.value is True:
                    report.add("CLAIM_TRUE", f"'{key.value}': True", node.lineno, severity="S4" if relaxed else None)
                if key.value == "status" and isinstance(value, ast.Constant) and isinstance(value.value, str) \
                        and value.value.upper() in BANNED_STATUS:
                    report.add("CLAIM_STATUS", f"status '{value.value}'", node.lineno, severity="S4" if relaxed else None)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                name = target.id if isinstance(target, ast.Name) else target.attr if isinstance(target, ast.Attribute) else ""
                norm = re.sub(r"[^a-z]", "", name.lower())
                if norm in CLAIM_KEYS and isinstance(node.value, ast.Constant) and node.value.value is True:
                    report.add("CLAIM_TRUE", f"{name} = True", node.lineno, severity="S4" if relaxed else None)
    if floats:
        report.add("PY_FLOAT", f"{len(floats)} float literal(s) or float() call(s), first at line {min(floats)}",
                   min(floats), severity="S4" if relaxed else None)
    if legal:  # one finding per source line, so a waiver can name the exact line it excuses
        source_lines = text.splitlines()
        by_line: dict = {}
        for line, value in legal:
            by_line.setdefault(line, []).append(value)
        for line in sorted(by_line):
            context = source_lines[line - 1][:300] if 0 < line <= len(source_lines) else ""
            report.add("PY_LEGAL_LITERAL", ", ".join(by_line[line][:4]), line, context=context)


# ---------- entry point for one file ----------

def scan_file(rel: str, data: bytes, findings: Findings, local_modules: set, sealed: bool = False,
              depth: int = 0) -> None:
    """Scan one file. sealed=True (taxdesk/, legacy/) limits checks to secrets and personal data."""
    ctx = classify(rel)
    suffix = PurePosixPath(rel).suffix.lower()
    report = Reporter(findings, rel)
    if SENSITIVE_NAME.search(rel):
        report.add("SENSITIVE_FILE", "credential-like file name")
    if suffix in OFFICE_EXT and data[:2] == b"PK":
        _scan_office(rel, data, findings, local_modules, depth)
        return
    if suffix in SECRET_SUFFIX_SKIP and b"\x00" in data[:8192]:
        findings.add("BINARY_FILE", rel, "image/font/pdf not scanned", severity="S4")
        return
    binary = b"\x00" in data[:8192]
    if binary:
        findings.add("BINARY_FILE", rel, "binary content; only token patterns were checked")
        text = data.decode("latin-1")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            findings.add("NOT_UTF8", rel, "decoded with replacement characters")
            text = data.decode("utf-8", errors="replace")
    index = LineIndex(text)
    scan_secrets_and_pii(text, report, index, binary=binary)
    if not binary:
        scan_hidden(text, report, index)
    if binary or sealed:
        return
    structured = suffix in (".json", ".py")
    scan_claims_text(text, report, index, relaxed=ctx["test"] or ctx["invalid"], structured=structured)
    if suffix == ".json":
        scan_json(rel, text, ctx, findings)
    elif suffix == ".py":
        scan_python(rel, text, ctx, findings, local_modules)


def _scan_office(rel: str, data: bytes, findings: Findings, local_modules: set, depth: int) -> None:
    if depth:
        findings.add("ZIP_NESTED_ARCHIVE", rel, "office file inside an office file")
        return
    with tempfile.TemporaryDirectory(prefix="vd_office_") as tmp:
        source = Path(tmp) / "in.zip"
        source.write_bytes(data)
        inner = safe_extract(source, Path(tmp) / "x", findings, Limits(max_files=500, max_total_bytes=20 * 1024 * 1024),
                             label=rel)
        if inner is None:
            return
        for member in inner.files:
            scan_file(f"{rel}!{member}", (inner.root / member).read_bytes(), findings, local_modules, sealed=True, depth=1)
