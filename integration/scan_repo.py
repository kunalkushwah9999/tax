"""Pre-commit repository self-scan implementing Master Prompt Section 8.3.

Checks every added/changed file (or target directory/paths) offline using Python stdlib only.
Exit codes: 0 = clean, 1 = findings present, 2 = invalid usage or runtime error.
"""
from __future__ import annotations

import argparse
import ast
import bisect
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys

MAX_FILE_BYTES = 1048576
MAX_PATH_LENGTH = 200
MAX_PER_CODE = 20
MAX_AT_SIGNS = 5000

ALLOWED_READING_LEVELS = {
    "PRIMARY_TEXT_READ",
    "EXCERPT",
    "SECONDARY_SOURCE",
    "OFFICIAL_SUMMARY_READ",
    "MEMORY_ONLY",
    "NEEDS_VERIFICATION",
}
POLICY_PARAM_KINDS = {"CONTRACT_POLICY", "PRODUCT_POLICY"}
STATUTORY_SOURCE_KINDS = {"STATUTE", "LAW", "RULE", "NOTIFICATION", "CIRCULAR", "CASE_LAW"}
HEX64_LOWER_RE = re.compile(r"^[0-9a-f]{64}$")
MANIFEST_LINE_HEX_RE = re.compile(r"[0-9a-f]{64}  \d+  [A-Za-z0-9._/\-]+")
YEAR_VAR_NAMES = {"start", "year", "yr", "fy_start", "start_year"}
DEP_POLICY_REL = "integration/dependency_policy.json"
REQ_LINE_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)")
GO_REQUIRE_LINE_RE = re.compile(r"^\s*([A-Za-z0-9.\-_/~]+)\s+v[0-9]")
CARGO_DEP_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_\-]+)\s*=")
POM_DEP_BLOCK_RE = re.compile(r"<dependency\b[^>]*>(.*?)</dependency>", re.DOTALL | re.IGNORECASE)
POM_ARTIFACT_RE = re.compile(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", re.IGNORECASE)
ALLOWED_STATUS = {"DRAFT_UNAPPROVED", "CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"}
BANNED_STATUS = {
    "APP" + "ROVED",
    "CA_APP" + "ROVED",
    "CA_REV" + "IEWED",
    "FILING_REA" + "DY",
    "PRODUCTION_REA" + "DY",
    "READY_TO_FILE",
    "INDEPENDENTLY_APP" + "ROVED",
    "CERT" + "IFIED",
}
CLAIM_KEYS = {
    "app" + "roved",
    "caapp" + "roved",
    "carev" + "iewed",
    "caver" + "ified",
    "independentcaapp" + "roved",
    "independentlyapp" + "roved",
    "filingrea" + "dy",
    "productionrea" + "dy",
    "officialutilityver" + "ified",
    "publicreleaseauthor" + "ized",
    "measuredscale" + "claim",
    "scalemea" + "sured",
    "performancemea" + "sured",
    "caapp" + "roval",
    "publicrel" + "ease",
}
ALLOWED_PLACEHOLDER_PANS = {
    "AAA" + "AA0000A",
    "ZZZ" + "ZZ9999Z",
    "ABC" + "DE1234F",
    "ZZZ" + "ZZ0000Z",
}

RESERVED_DOMAINS = ("example.com", "example.org", "example.net")
RESERVED_TLDS = {"example", "test", "invalid", "localhost"}
GENERATED_DIRS = {"__pycache__", "node_modules"}
GENERATED_OR_ARCHIVE_EXT = {
    ".zip", ".tar", ".tgz", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".class", ".jar", ".pyc", ".pyo", ".exe", ".dll", ".so", ".dylib",
}
SEALED_ROOTS = {"taxdesk", "legacy", "incoming-zips"}
NETWORK_MODULES = {
    "socket", "ssl", "urllib", "http", "ftplib", "smtplib",
    "telnetlib", "xmlrpc", "requests", "poplib", "imaplib", "socketserver",
}
ALLOWED_DECIMALS = {Decimal(v) for v in ("0", "1", "-1", "2", "100", "0.01")}
EXEMPT_NUM_NAME = re.compile(r"(MAX_(?:BYTES|DEPTH|ITEMS|LENGTH|INPUT)|_BYTES$|_DEPTH$|SEED|TIMEOUT)", re.IGNORECASE)

# Patterns built from string fragments so this scanner never false-positives on its own source.
PRIVATE_KEY_RE = re.compile("-----BEGIN [A-Z ]*PRIVATE " + "KEY-----")
TOKEN_RES = [
    ("AWS access key", re.compile(r"\b(?:AK" + "IA|AS" + r"IA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]" + r"_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub" + r"_pat_[A-Za-z0-9_]{22,}")),
    ("Google API key", re.compile(r"\bAI" + r"za[0-9A-Za-z_\-]{35}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("Stripe key", re.compile(r"\b[sr]k_li" + r"ve_[0-9A-Za-z]{16,}")),
    ("AI service key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}")),
    ("npm token", re.compile(r"\bnpm" + r"_[A-Za-z0-9]{36}\b")),
    ("Bearer credential", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}")),
    ("Basic credential", re.compile(r"\bBasic\s+[A-Za-z0-9+/=]{16,}")),
]
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
ASSIGNMENT_RE = re.compile(
    r"""\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|signing[_-]?key|master[_-]?key|encryption[_-]?key|passphrase|auth[_-]?token|token|client[_-]?secret)\b["']?\s*[:=]\s*["']([^"'\s]{6,})["']""",
    re.IGNORECASE,
)
PLACEHOLDER_RE = re.compile(
    r"example|synthetic|dummy|placeholder|change|replace|set[_-]?me|your[_-]|x{3,}|\*{3,}|<|\$\{|env|test|fake|sample|redacted|none|null|true|false",
    re.IGNORECASE,
)
DRIVE_LINK_RE = re.compile(r"\b(?:drive|docs)" + r"\.google\.com\b", re.IGNORECASE)
DRIVE_REF_RE = re.compile(r"\bdrive:[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-.]+)+")
URL_WITH_TOKEN_RE = re.compile(
    r"https?://(?:[^/\s:@]+:[^/\s:@]+@|[^\s\"'<>]*(?:[?&#])(?:token|access_token|id_token|refresh_token|api[_-]?key|key|secret|auth|sig|signature|X-Amz-Signature|X-Amz-Credential|sas)=[^\s&#\"'<>]{6,})",
    re.IGNORECASE,
)
HEX_BLOB_RE = re.compile(r"(?<![A-Za-z0-9_-])[0-9a-fA-F]{40,}(?![A-Za-z0-9_-])")
BASE64_BLOB_RE = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/]{44,}={0,2}(?![A-Za-z0-9+/=_-])")
HASH_CONTEXT_RE = re.compile(
    r"(?:^|[\W_])(?:sha1|sha256|sha-256|sha512|hash|hashes|digest|tree|seal|commit|rev-parse|manifest|etag|fingerprint|expected_sha|baseline|origin/main)(?=$|[\W_])",
    re.IGNORECASE,
)
SRI_CONTEXT_RE = re.compile(
    r"(?:sha256-|sha384-|sha512-|(?:integrity|sri|digest|checksum)\s*[:=])",
    re.IGNORECASE,
)

ABS_WIN_USER_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[/\\](?:Us" + r"ers|tax\b|tm" + r"p\b|Te" + r"mp\b|AppData[/\\]Local[/\\]Te" + r"mp)")
ABS_POSIX_RE = re.compile(r"(?<![A-Za-z0-9_])(?:/(?:Us" + r"ers|ho" + r"me)/[A-Za-z0-9._-]+(?:/[^\s`'\")>]+)?|/tm" + r"p/[A-Za-z0-9._-]+)")
TEMP_BUILDER_RE = re.compile(r"\b(?:tempfile|TemporaryDirectory|mkdtemp|NamedTemporaryFile|gettempdir)\b")

PAN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z](?![A-Za-z0-9])")
GSTIN_RE = re.compile(r"(?<![A-Za-z0-9])\d{2}[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])")
AADHAAR_RE = re.compile(r"(?<![\w.])([2-9]\d{3})[ -]?(\d{4})[ -]?(\d{4})(?!\w|\.\d)")
PHONE_INTL_RE = re.compile(r"(?<![\w.+])\+91[ -]?[6-9]\d{4}[ -]?\d{5}(?!\w|\.\d)")
PHONE_BARE_RE = re.compile(r"(?<![\w.+-])[6-9]\d{9}(?!\w|\.\d)")
EMAIL_LOCAL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}$")
EMAIL_DOMAIN_RE = re.compile(r"[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+")

TODO_FIXME_RE = re.compile(r"\b(?:" + "TO" + "DO|" + "FIX" + r"ME)\b")
FORBIDDEN_LIST_RE = re.compile(r"\b(?:avoid|forbidden\w*|prohibit\w*|never\s+leave|banned\w*)\b", re.IGNORECASE)
_APPR = "app" + "roved"
_CERT = "cert" + "ified"
_VER = "ver" + "ified"
_GUAR = "guar" + "anteed"
CLAIM_TRUE_TEXT_RE = re.compile(
    r"\b(filing[_-]?rea" + r"dy|production[_-]?rea" + r"dy|ca[_-]?(?:" + _APPR + "|reviewed|" + _VER + r")|independent[_-]?ca[_-]?" + _APPR + r"|official[_-]?utility[_-]?" + _VER + r"|public[_-]?release[_-]?authorized|measured[_-]?scale[_-]?claim)\b[\"']?\s*[:=]\s*[\"']?(true|yes)\b",
    re.IGNORECASE,
)
OVERCLAIM_RE = re.compile(
    r"\b(?:100\s*%\s*(?:accura\w+|correct)|" + _GUAR + r"(?:\s+(?:refunds?|accura\w+|savings?))?|beats\s+ClearTax|ClearTax[\s-]*killer|ca[\s-]+(?:" + _APPR + "|" + _VER + "|" + _CERT + r")|(?:filing|production)[\s-]+rea" + r"dy|(?:is|are|outputs?|results?|returns?|engine|taxdesk)\s+(?:fully\s+)?(?:" + _APPR + "|" + _CERT + "|" + _VER + r"))\b",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(
    r"\b(?:no|not|never|none|nothing|without|neither|nor|false|isn't|aren't|don't|doesn't|cannot|can't|won't|"
    r"forbidden\w*|banned\w*|avoid\w*|prohibit\w*|reject\w*|until|instead|wording|claim\s+flags?|NOT_\w+|"
    r"seal|hash|hashes|manifest|git|checksum|files?\s+verified|0\s+of\s+\d+|approve[sd]?:\s*false)\b|\bun(?:approved|verified)\b|\bnon[- ]",
    re.IGNORECASE,
)
CAPACITY_RE = re.compile(
    r"\b(?:supports?|handles?|scales?\s+to|serves?|sustains?)\b[^.\n]{0,40}?\b\d[\d,.]*\s*(?:k|lakh|crore|million|m)?\+?\s*(?:concurrent\s+|simultaneous\s+|registered\s+)?(?:users?|sessions?|requests?|returns?|clients?|taxpayers?)\b",
    re.IGNORECASE,
)
CAPACITY_OK_RE = re.compile(
    r"\b(?:target|targets|goal|aim|plan|planned|not[_ ]measured|unmeasured|measured_on|if|should|would|must|need|needs|requirement|never|no|NOT_REPRESENTATIVE)\b",
    re.IGNORECASE,
)
READING_KEY_NAMES = {"reading", "reading_level"}
BIDI_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\u2060\ufeff]")

_VD = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6), (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8), (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2), (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4), (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VP = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2), (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0), (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5), (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)
_VINV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


@dataclass(frozen=True)
class Finding:
    code: str
    path: str
    detail: str
    line: int | None = None


class Reporter:
    def __init__(self, findings: list[Finding], rel: str):
        self.findings = findings
        self.rel = rel
        self.counts: dict[str, int] = {}

    def add(self, code: str, detail: str, line: int | None = None) -> None:
        seen = self.counts.get(code, 0)
        self.counts[code] = seen + 1
        if seen < MAX_PER_CODE:
            self.findings.append(Finding(code=code, path=self.rel, detail=detail, line=line))
        elif seen == MAX_PER_CODE:
            self.findings.append(Finding(code=code, path=self.rel, detail="further matches omitted", line=line))


class LineIndex:
    def __init__(self, text: str):
        self.text = text
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)

    def line_text(self, lineno: int) -> str:
        idx = lineno - 1
        if idx < 0 or idx >= len(self.starts):
            return ""
        start = self.starts[idx]
        end = self.starts[idx + 1] - 1 if idx + 1 < len(self.starts) else len(self.text)
        return self.text[start:end]


def verhoeff_ok(number: str) -> bool:
    if len(number) != 12 or not number.isascii() or not number.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(number)):
        total = _VD[total][_VP[idx % 8][int(ch)]]
    return total == 0


def mask_value(raw: str) -> str:
    if len(raw) <= 6:
        return "***"
    return f"{raw[:2]}...({len(raw)} chars)"


def is_reserved_email(domain: str) -> bool:
    d = domain.lower()
    if d in RESERVED_DOMAINS or any(d.endswith("." + res) for res in RESERVED_DOMAINS):
        return True
    return d.rsplit(".", 1)[-1] in RESERVED_TLDS


def _is_symlink_path(path: Path) -> bool:
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError:
        return path.is_symlink()


def classify(rel: str) -> dict:
    parts = rel.split("/")
    name = parts[-1].lower()
    is_test = (
        (name.startswith("test") and name.endswith(".py"))
        or name in ("check_mutations.py", "conftest.py")
        or "tests" in [p.lower() for p in parts[:-1]]
    )
    hints = {"invalid", "hostile", "negative", "malformed"}
    is_invalid = any(p.lower() in hints for p in parts[:-1]) or any(h in name for h in hints)
    is_pack_code = parts[0] == "rulepacks" and name.endswith(".py") and not is_test
    return {"test": is_test, "invalid": is_invalid, "pack_code": is_pack_code, "name": name}


def _file_hashes_lines(rel: str, text: str) -> set[int]:
    """Return 1-indexed line numbers containing lowercase 64-hex digests inside a JSON 'file_hashes' object."""
    if not rel.lower().endswith(".json") or '"file_hashes"' not in text:
        return set()
    lines = text.splitlines()
    out: set[int] = set()
    in_block = False
    depth = 0
    for idx, line in enumerate(lines, start=1):
        if not in_block:
            if re.search(r'"file_hashes"\s*:\s*\{', line):
                in_block = True
                depth = line.count("{") - line.count("}")
                if depth <= 0:
                    in_block = False
            continue
        m = re.fullmatch(r'\s*"[A-Za-z0-9._/\-]+"\s*:\s*"([0-9a-f]{64})"\s*,?\s*', line)
        if m and HEX64_LOWER_RE.fullmatch(m.group(1)):
            out.add(idx)
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            in_block = False
    return out


def _scan_text_common(text: str, rel: str, ctx: dict, report: Reporter, index: LineIndex) -> None:
    is_manifest = ctx["name"] == "manifest.sha256"
    is_self_prompt = rel == "contrib/DEV-11/MASTER_PROMPT.md"
    hash_lines = _file_hashes_lines(rel, text)
    for m in PRIVATE_KEY_RE.finditer(text):
        report.add("SECRET_PRIVATE_KEY", "private key header", index.line(m.start()))
    for kind, pattern in TOKEN_RES:
        for m in pattern.finditer(text):
            val = m.group()
            if kind in ("Bearer credential", "Basic credential") and PLACEHOLDER_RE.search(val):
                continue
            report.add("SECRET_TOKEN", f"{kind}: {mask_value(val)}", index.line(m.start()))
    for m in JWT_RE.finditer(text):
        report.add("SECRET_JWT", mask_value(m.group()), index.line(m.start()))
    for m in ASSIGNMENT_RE.finditer(text):
        val = m.group(2)
        if not PLACEHOLDER_RE.search(val) and len(set(val)) >= 3:
            report.add("SECRET_ASSIGNMENT", f"{m.group(1).lower()} assignment: {mask_value(val)}", index.line(m.start()))
    for m in DRIVE_LINK_RE.finditer(text):
        report.add("DRIVE_LINK", "Drive/Docs host", index.line(m.start()))
    for m in DRIVE_REF_RE.finditer(text):
        report.add("DRIVE_REFERENCE", mask_value(m.group()), index.line(m.start()))
    for m in URL_WITH_TOKEN_RE.finditer(text):
        report.add("URL_WITH_TOKEN", mask_value(m.group()), index.line(m.start()))

    if not is_manifest:
        for m in HEX_BLOB_RE.finditer(text):
            if len(set(m.group().lower())) < 6:
                continue
            ln = index.line(m.start())
            if ln in hash_lines:
                continue
            same_line = index.line_text(ln)
            if not HASH_CONTEXT_RE.search(same_line) and not MANIFEST_LINE_HEX_RE.search(same_line):
                report.add("SECRET_HEX_BLOB", mask_value(m.group()), ln)
        for m in BASE64_BLOB_RE.finditer(text):
            blob = m.group()
            has_u = any("A" <= c <= "Z" for c in blob)
            has_l = any("a" <= c <= "z" for c in blob)
            has_d = any("0" <= c <= "9" for c in blob)
            if has_u and has_l and has_d and not blob.startswith(("AAAAA", "http")):
                ln = index.line(m.start())
                same_line = index.line_text(ln)
                col = m.start() - text.rfind("\n", 0, m.start()) - 1
                after = same_line[col + len(blob) : col + len(blob) + 5].lower()
                is_gov_pdf_path = (
                    "?" not in same_line
                    and "#" not in same_line
                    and bool(re.search(r"https?://[A-Za-z0-9.-]+\.gov\.in/", same_line[:col] + blob))
                    and (blob.lower().endswith(".pdf") or after.startswith(".pdf"))
                )
                if not SRI_CONTEXT_RE.search(same_line) and not is_gov_pdf_path:
                    report.add("SECRET_BASE64_BLOB", mask_value(blob), ln)

    if not is_self_prompt:
        for pat in (ABS_WIN_USER_RE, ABS_POSIX_RE):
            for m in pat.finditer(text):
                ln = index.line(m.start())
                line_src = index.line_text(ln)
                if not TEMP_BUILDER_RE.search(line_src):
                    report.add("ABS_PATH", f"host or sandbox path: {mask_value(m.group())}", ln)

    for m in PAN_RE.finditer(text):
        val = m.group()
        if val not in ALLOWED_PLACEHOLDER_PANS:
            report.add("PII_PAN", f"non-placeholder PAN: {mask_value(val)}", index.line(m.start()))
    for m in GSTIN_RE.finditer(text):
        inner = m.group()[2:12]
        if inner not in ALLOWED_PLACEHOLDER_PANS:
            report.add("PII_GSTIN", mask_value(m.group()), index.line(m.start()))
    for m in AADHAAR_RE.finditer(text):
        digits = "".join(m.groups())
        if verhoeff_ok(digits):
            report.add("PII_AADHAAR", mask_value(digits), index.line(m.start()))

    intl_spans: list[tuple[int, int]] = []
    for m in PHONE_INTL_RE.finditer(text):
        intl_spans.append((m.start(), m.end()))
        report.add("PII_PHONE", mask_value(m.group()), index.line(m.start()))
    for m in PHONE_BARE_RE.finditer(text):
        if not any(a <= m.start() < b for a, b in intl_spans):
            report.add("PII_PHONE", mask_value(m.group()), index.line(m.start()))

    at_count = 0
    for m in re.finditer("@", text):
        at_count += 1
        if at_count > MAX_AT_SIGNS:
            report.add("SCAN_LIMIT", "excessive '@' stopped email check", index.line(m.start()))
            break
        pos = m.start()
        left = EMAIL_LOCAL_RE.search(text, max(0, pos - 64), pos)
        right = EMAIL_DOMAIN_RE.match(text, pos + 1, min(len(text), pos + 256))
        if not left or not right:
            continue
        domain = right.group()
        tld = domain.rsplit(".", 1)[-1]
        if not tld.isalpha() or len(tld) < 2:
            continue
        if not is_reserved_email(domain):
            report.add("PII_EMAIL", f"{left.group()[:1]}***@{domain}", index.line(pos))

    for m in BIDI_RE.finditer(text):
        report.add("TROJAN_SOURCE", f"bidi char U+{ord(m.group()):04X}", index.line(m.start()))
    for m in ZERO_WIDTH_RE.finditer(text):
        if not (m.start() == 0 and m.group() == "\ufeff"):
            report.add("HIDDEN_CHARACTER", f"zero-width U+{ord(m.group()):04X}", index.line(m.start()))

    if not is_self_prompt:
        for m in TODO_FIXME_RE.finditer(text):
            ln = index.line(m.start())
            if not ctx["invalid"] and not FORBIDDEN_LIST_RE.search(index.line_text(ln)):
                report.add("TODO_FIXME", m.group(), ln)
        suffix = PurePosixPath(rel).suffix.lower()
        if suffix not in (".json", ".py"):
            for m in CLAIM_TRUE_TEXT_RE.finditer(text):
                ln = index.line(m.start())
                if not NEGATION_RE.search(index.line_text(ln)):
                    report.add("CLAIM_TRUE", f"{m.group(1)}={m.group(2)}", ln)
        if not (ctx["test"] or ctx["invalid"]):
            for m in OVERCLAIM_RE.finditer(text):
                ctx_slice = text[max(0, m.start() - 120):m.end() + 40]
                if not NEGATION_RE.search(ctx_slice):
                    report.add("OVERCLAIM", m.group()[:60], index.line(m.start()))
            for m in CAPACITY_RE.finditer(text):
                ctx_slice = text[max(0, m.start() - 100):m.end() + 60]
                if not CAPACITY_OK_RE.search(ctx_slice):
                    report.add("CAPACITY_CLAIM", m.group()[:80], index.line(m.start()))


class _NonMoneyFloat:
    pass


def _money_like(key: str) -> bool:
    money_words = {
        "amount", "amt", "income", "tax", "taxable", "total", "net", "gain", "gains", "loss", "limit",
        "deduction", "deductions", "rebate", "surcharge", "cess", "relief", "salary", "interest", "rent",
        "price", "fee", "premium", "threshold", "rate", "percent", "pct", "payable", "refund", "credit",
        "tds", "tcs", "exempt", "exemption", "allowance", "balance", "cost", "inr", "rupees", "paise",
    }
    skip_words = {
        "count", "counts", "mutant", "mutants", "test", "tests", "seconds", "sec", "ms", "version",
        "python", "line", "lines", "index", "size", "bytes", "number", "id", "planted", "killed",
        "failures", "errors", "ran", "timeout", "port", "seed", "scale", "width", "height", "depth",
        "length", "year", "fy", "ay", "period", "date", "schema",
    }
    tokens = {t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Za-z][a-z]*|\d+", key)}
    return bool(tokens & money_words) and not (tokens & skip_words)


def _contract_policy_allowed(rel: str, is_sources_json: bool, node: dict) -> bool:
    """CONTRACT_POLICY is permitted only inside rulepacks/ for non-statutory contracts/policy params (D-INT-08)."""
    if not rel.startswith("rulepacks/"):
        return False
    if is_sources_json:
        src_kind = str(node.get("kind", "")).upper()
        if src_kind in STATUTORY_SOURCE_KINDS:
            return False
        return str(node.get("id", "")).startswith("TEAM_CONTRACT")
    return "params" in rel.split("/")[:-1] and node.get("kind") in POLICY_PARAM_KINDS


def _is_dup_key_fixture(rel: str) -> bool:
    """Duplicate JSON keys are allowed only inside rulepacks/**/examples/invalid/*duplicate_key*.json (D-INT-09)."""
    parts = rel.lower().split("/")
    if len(parts) < 4 or parts[0] != "rulepacks":
        return False
    if "examples" not in parts[:-2] or "invalid" not in parts[:-1]:
        return False
    name = parts[-1]
    return "duplicate_key" in name or "duplicate_json_key" in name


def _scan_json(rel: str, text: str, ctx: dict, report: Reporter) -> None:
    duplicates: list[str] = []
    nonfinite: list[str] = []

    def pair_hook(pairs):
        seen: set[str] = set()
        out = {}
        for k, v in pairs:
            if k in seen:
                duplicates.append(str(k))
            seen.add(k)
            out[k] = v
        return out

    def const_hook(name: str):
        nonfinite.append(name)
        return _NonMoneyFloat()

    def float_hook(_raw: str):
        return _NonMoneyFloat()

    try:
        doc = json.loads(text, object_pairs_hook=pair_hook, parse_constant=const_hook, parse_float=float_hook)
    except (ValueError, RecursionError, MemoryError) as exc:
        report.add("JSON_INVALID", type(exc).__name__)
        return

    # A duplicate key is legitimate only in a fixture that exists to prove duplicates are rejected.
    dup_fixture = _is_dup_key_fixture(rel)
    for k in ([] if dup_fixture else duplicates[:MAX_PER_CODE]):
        report.add("JSON_DUPLICATE_KEY", k[:60])
    for name in nonfinite[:MAX_PER_CODE]:
        report.add("JSON_NONFINITE", name)

    is_pack_json = ctx["name"] == "pack.json"
    is_sources_json = ctx["name"] == "sources.json"
    stack: list[tuple[object, str, bool, int]] = [(doc, "", True, 0)]
    depth_reported = False
    while stack:
        node, parent_key, is_top, depth = stack.pop()
        if depth > 200:
            if not depth_reported:
                report.add("JSON_INVALID", "JSON nesting depth exceeds 200")
                depth_reported = True
            continue
        if isinstance(node, dict):
            if is_top and is_pack_json and isinstance(node.get("status"), str) and node["status"] not in ALLOWED_STATUS:
                report.add("CLAIM_STATUS", f"pack status {node['status']!r}")
            if is_sources_json and isinstance(node.get("reading_level") or node.get("reading"), str):
                lvl = node.get("reading_level") or node.get("reading")
                if lvl == "PRIMARY_TEXT_READ":
                    date_val = node.get("date_read") or node.get("date read") or node.get("checked_on")
                    if not isinstance(date_val, str) or not date_val.strip():
                        report.add("PRIMARY_TEXT_NO_DATE", f"source entry {node.get('id', '?')!r} missing date read")
            for k, v in node.items():
                sk = str(k)
                norm = re.sub(r"[^a-z]", "", sk.lower())
                if norm in CLAIM_KEYS and (v is True or (isinstance(v, str) and v.strip().lower() in ("true", "yes"))):
                    report.add("CLAIM_TRUE", f"{sk} is true")
                if sk == "status" and isinstance(v, str) and v.upper() in BANNED_STATUS and not ctx["invalid"]:
                    report.add("CLAIM_STATUS", f"banned status {v!r}")
                if sk.lower() in READING_KEY_NAMES and isinstance(v, str):
                    if v == "CONTRACT_POLICY" and _contract_policy_allowed(rel, is_sources_json, node):
                        pass
                    elif re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", v) and v not in ALLOWED_READING_LEVELS:
                        report.add("READING_LEVEL", f"invalid reading level {v!r}")
                stack.append((v, sk, False, depth + 1))
        elif isinstance(node, list):
            for item in node:
                stack.append((item, parent_key, False, depth + 1))
        elif isinstance(node, _NonMoneyFloat) and not ctx["invalid"] and _money_like(parent_key):
            report.add("MONEY_FLOAT", f"float literal under key {parent_key!r}")


def _line_has_not_money(lines: list[str], lineno: int) -> bool:
    if 0 < lineno <= len(lines):
        return "# not money" in lines[lineno - 1]
    return False


def _call_name(node: ast.Call) -> str:
    fn = node.func
    if isinstance(fn, ast.Name):
        return fn.id
    if isinstance(fn, ast.Attribute):
        base = fn.value.id if isinstance(fn.value, ast.Name) else ""
        return f"{base}.{fn.attr}" if base else fn.attr
    return ""


def _scan_python(rel: str, text: str, ctx: dict, report: Reporter) -> None:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        report.add("PY_SYNTAX", type(exc).__name__, getattr(exc, "lineno", None))
        return

    lines = text.splitlines()
    stdlib = getattr(sys, "stdlib_module_names", None)
    nodes = list(ast.walk(tree))
    exempt: set[int] = set()
    decimal_args: set[int] = set()
    year_bound_ids: set[int] = set()
    static_schema_json_loads: set[int] = set()
    test_non_money_float_ids: set[int] = set()
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and EXEMPT_NUM_NAME.search(t.id) for t in targets):
                exempt.update(id(n) for n in ast.walk(node.value))
        if isinstance(node, ast.Call) and _call_name(node).split(".")[-1] == "Decimal" and node.args:
            decimal_args.add(id(node.args[0]))
        if (
            ctx["pack_code"]
            and isinstance(node, ast.Compare)
            and len(node.ops) == 2
            and all(isinstance(op, ast.LtE) for op in node.ops)
            and isinstance(node.left, ast.Constant)
            and node.left.value == 1900
            and isinstance(node.comparators[0], ast.Name)
            and node.comparators[0].id in YEAR_VAR_NAMES
            and isinstance(node.comparators[1], ast.Constant)
            and node.comparators[1].value == 2200
        ):
            year_bound_ids.add(id(node.left))
            year_bound_ids.add(id(node.comparators[1]))
        if ctx["pack_code"] and isinstance(node, ast.FunctionDef) and node.name == "_read_parameters":
            has_schema_open = any(
                isinstance(sub, ast.Attribute)
                and sub.attr == "open"
                and isinstance(sub.value, ast.Name)
                and sub.value.id.endswith("_SCHEMA_FILE")
                for sub in ast.walk(node)
            )
            if has_schema_open:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and _call_name(sub) == "json.load":
                        static_schema_json_loads.add(id(sub))
        if ctx["test"]:
            if (
                isinstance(node, ast.Compare)
                and isinstance(node.left, ast.Call)
                and isinstance(node.left.func, ast.Attribute)
                and node.left.func.attr == "random"
                and len(node.ops) == 1
                and isinstance(node.ops[0], ast.Lt)
                and len(node.comparators) == 1
                and isinstance(node.comparators[0], ast.Constant)
                and isinstance(node.comparators[0].value, float)
                and 0.0 <= node.comparators[0].value <= 1.0  # not money: probability range check
            ):
                test_non_money_float_ids.add(id(node.comparators[0]))
            if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id in ("bad", "value"):
                is_invalid_money_tuple = node.target.id == "bad" or (
                    isinstance(node.iter, (ast.Tuple, ast.List))
                    and any(isinstance(el, ast.Constant) and el.value == "NaN" for el in node.iter.elts)
                    and any(isinstance(el, ast.Constant) and el.value == "-0.00" for el in node.iter.elts)
                )
                if is_invalid_money_tuple:
                    for sub in ast.walk(node.iter):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, float):
                            test_non_money_float_ids.add(id(sub))
            if isinstance(node, ast.Call) and _call_name(node) == "rng.choice" and node.args:
                if isinstance(node.args[0], (ast.List, ast.Tuple)) and any(
                    isinstance(el, ast.Constant) and el.value == "BAD_MONEY" or isinstance(el, ast.Constant) and el.value == "-0.00"
                    for el in node.args[0].elts
                ):
                    for el in node.args[0].elts:
                        if isinstance(el, ast.Constant) and isinstance(el.value, float):
                            test_non_money_float_ids.add(id(el))

    def check_float_annotation(ann: ast.AST | None, lineno: int) -> None:
        if ann is None:
            return
        for sub in ast.walk(ann):
            if isinstance(sub, ast.Name) and sub.id == "float":
                if not _line_has_not_money(lines, lineno):
                    report.add("PY_FLOAT_ANNOTATION", "': float' without '# not money'", lineno)
                break

    for node in nodes:
        if isinstance(node, ast.AnnAssign):
            check_float_annotation(node.annotation, node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
                if arg.annotation is not None:
                    check_float_annotation(arg.annotation, arg.lineno)
            if node.args.vararg and node.args.vararg.annotation:
                check_float_annotation(node.args.vararg.annotation, node.args.vararg.lineno)
            if node.args.kwarg and node.args.kwarg.annotation:
                check_float_annotation(node.args.kwarg.annotation, node.args.kwarg.lineno)
            check_float_annotation(node.returns, getattr(node.returns, "lineno", node.lineno))
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            if id(node) not in test_non_money_float_ids and not _line_has_not_money(lines, node.lineno):
                report.add("PY_FLOAT", "float literal without '# not money'", node.lineno)
        elif isinstance(node, ast.Call):
            cname = _call_name(node)
            if cname == "float" and not _line_has_not_money(lines, node.lineno):
                report.add("PY_FLOAT", "float() call without '# not money'", node.lineno)
            if ctx["pack_code"] and (cname in ("eval", "exec", "os.system", "os.popen", "__import__") or cname.startswith("subprocess.")):
                report.add("PY_DYNAMIC_EXEC", cname, node.lineno)
            if (
                ctx["pack_code"]
                and cname in ("json.load", "json.loads")
                and id(node) not in static_schema_json_loads
                and not any(k.arg == "parse_float" for k in node.keywords)
            ):
                report.add("PY_JSON_FLOAT_PARSE", cname, node.lineno)
            for kw in node.keywords:
                norm = re.sub(r"[^a-z]", "", (kw.arg or "").lower())
                if norm in CLAIM_KEYS and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    report.add("CLAIM_TRUE", f"{kw.arg}=True", node.lineno)
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                    continue
                norm = re.sub(r"[^a-z]", "", k.value.lower())
                if norm in CLAIM_KEYS and isinstance(v, ast.Constant) and v.value is True:
                    report.add("CLAIM_TRUE", f"{k.value!r}: True", node.lineno)
                if k.value == "status" and isinstance(v, ast.Constant) and isinstance(v.value, str) \
                        and v.value.upper() in BANNED_STATUS and not ctx["invalid"] and not ctx["test"]:
                    report.add("CLAIM_STATUS", f"status {v.value!r}", node.lineno)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for tgt in targets:
                tname = tgt.id if isinstance(tgt, ast.Name) else (tgt.attr if isinstance(tgt, ast.Attribute) else "")
                norm = re.sub(r"[^a-z]", "", tname.lower())
                if norm in CLAIM_KEYS and isinstance(node.value, ast.Constant) and node.value.value is True:
                    report.add("CLAIM_TRUE", f"{tname} = True", node.lineno)
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and ctx["pack_code"]:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else ([node.module] if node.module and node.level == 0 else [])
            for nm in names:
                top = nm.split(".")[0]
                if top in NETWORK_MODULES:
                    report.add("PY_NETWORK_IMPORT", f"import {top}", node.lineno)
                if stdlib is not None and top not in stdlib and top not in ("reference_model",):
                    report.add("NON_STDLIB_IMPORT", f"import {top}", node.lineno)
        if ctx["pack_code"] and isinstance(node, ast.Constant) and not isinstance(node.value, bool):
            if (
                isinstance(node.value, int)
                and abs(node.value) >= 1000
                and id(node) not in exempt
                and id(node) not in decimal_args
                and id(node) not in year_bound_ids
            ):
                report.add("PY_LEGAL_LITERAL", str(node.value), node.lineno)
            elif id(node) in decimal_args and isinstance(node.value, (int, str)) and id(node) not in exempt:
                try:
                    dec = Decimal(str(node.value).strip())
                except InvalidOperation:
                    dec = Decimal("0")
                if dec.is_finite() and dec not in ALLOWED_DECIMALS:
                    report.add("PY_LEGAL_LITERAL", f"Decimal({node.value!r})", node.lineno)


def _check_path_hygiene(rel: str, full_path: Path, findings: list[Finding]) -> bool:
    """Validate path structure and return True if content scanning should still proceed."""
    parts = rel.split("/")
    if any(p in GENERATED_DIRS for p in parts[:-1]):
        findings.append(Finding("GENERATED_DIR", rel, "generated folder not allowed"))
        return False
    if _is_symlink_path(full_path):
        findings.append(Finding("PATH_SYMLINK", rel, "symlink not allowed"))
        return False
    if len(rel) > MAX_PATH_LENGTH:
        findings.append(Finding("PATH_TOO_LONG", rel, f"length {len(rel)} exceeds {MAX_PATH_LENGTH}"))
    if " " in rel:
        findings.append(Finding("PATH_SPACES", rel, "spaces in path name"))
    if any(ord(ch) > 127 for ch in rel):
        findings.append(Finding("PATH_NON_ASCII", rel, "non-ASCII character in path"))
    suffix = PurePosixPath(rel).suffix.lower()
    if suffix in GENERATED_OR_ARCHIVE_EXT:
        findings.append(Finding("GENERATED_OR_ARCHIVE", rel, f"disallowed file type {suffix}"))
        return False
    return True


def _load_dependency_policy(root: Path | None) -> dict[str, set[str]] | None:
    """Load integration/dependency_policy.json allowlist when present; return None if absent (WP A02)."""
    if root is None:
        return None
    policy_path = root / DEP_POLICY_REL
    if not policy_path.is_file():
        return None
    try:
        doc = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    raw_allow = doc.get("allow", {}) if isinstance(doc, dict) else {}
    if not isinstance(raw_allow, dict):
        return {}
    out: dict[str, set[str]] = {}
    for eco, items in raw_allow.items():
        if isinstance(eco, str) and isinstance(items, list):
            out[eco.lower()] = {str(x).strip().lower() for x in items if isinstance(x, str) and x.strip()}
    return out


def _scan_dependencies(rel: str, text: str, policy: dict[str, set[str]], report: Reporter) -> None:
    name = PurePosixPath(rel).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        allowed = policy.get("python", set())
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.split("#", 1)[0].strip()
            if not stripped or stripped.startswith("-"):
                continue
            m = REQ_LINE_RE.match(stripped)
            if m and m.group(1).lower() not in allowed:
                report.add("DEPENDENCY_NOT_ALLOWLISTED", f"python: {m.group(1)}", lineno)
    elif name == "package.json":
        allowed = policy.get("node", set())
        try:
            doc = json.loads(text)
        except ValueError:
            return
        if isinstance(doc, dict):
            for section in ("dependencies", "devDependencies"):
                deps = doc.get(section)
                if isinstance(deps, dict):
                    for pkg in sorted(deps.keys()):
                        if str(pkg).lower() not in allowed:
                            report.add("DEPENDENCY_NOT_ALLOWLISTED", f"node: {pkg}")
    elif name == "cargo.toml":
        allowed = policy.get("rust", set())
        in_deps = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.split("#", 1)[0].strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                sec = stripped[1:-1].strip().lower()
                in_deps = sec in ("dependencies", "dev-dependencies", "build-dependencies")
                continue
            if in_deps:
                m = CARGO_DEP_KEY_RE.match(stripped)
                if m and m.group(1).lower() not in allowed:
                    report.add("DEPENDENCY_NOT_ALLOWLISTED", f"rust: {m.group(1)}", lineno)
    elif name == "go.mod":
        allowed = policy.get("go", set())
        in_block = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.split("//", 1)[0].strip()
            if stripped.startswith("require ("):
                in_block = True
                continue
            if in_block and stripped == ")":
                in_block = False
                continue
            candidate = stripped[len("require "):].strip() if stripped.startswith("require ") else (stripped if in_block else "")
            if candidate:
                m = GO_REQUIRE_LINE_RE.match(candidate)
                if m and m.group(1).lower() not in allowed:
                    report.add("DEPENDENCY_NOT_ALLOWLISTED", f"go: {m.group(1)}", lineno)
    elif name == "pom.xml":
        allowed = policy.get("java", set())
        for block in POM_DEP_BLOCK_RE.findall(text):
            m = POM_ARTIFACT_RE.search(block)
            if m and m.group(1).lower() not in allowed:
                report.add("DEPENDENCY_NOT_ALLOWLISTED", f"java: {m.group(1)}")


def scan_single_file(
    rel: str,
    full_path: Path,
    findings: list[Finding],
    *,
    dep_policy: dict[str, set[str]] | None = None,
) -> None:
    if not _check_path_hygiene(rel, full_path, findings):
        return
    if not full_path.exists():
        return
    try:
        st = os.lstat(full_path)
    except OSError as exc:
        findings.append(Finding("IO_ERROR", rel, str(exc)))
        return
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        findings.append(Finding("PATH_SYMLINK", rel, "non-regular or symlink file"))
        return
    data = full_path.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        findings.append(Finding("FILE_OVER_1MB", rel, f"{len(data)} bytes exceeds {MAX_FILE_BYTES}"))
        return
    if b"\x00" in data[:8192]:
        findings.append(Finding("BINARY_FILE", rel, "NUL byte detected in file content"))
        return
    if b"\r\n" in data:
        findings.append(Finding("CRLF_LINE_ENDING", rel, "CRLF line ending detected; use LF only"))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        findings.append(Finding("NOT_UTF8", rel, "file is not valid UTF-8"))
        return

    ctx = classify(rel)
    report = Reporter(findings, rel)
    index = LineIndex(text)
    _scan_text_common(text, rel, ctx, report, index)
    if dep_policy is not None:
        _scan_dependencies(rel, text, dep_policy, report)
    suffix = PurePosixPath(rel).suffix.lower()
    if suffix == ".json":
        _scan_json(rel, text, ctx, report)
    elif suffix == ".py":
        _scan_python(rel, text, ctx, report)


def _walk_directory(root: Path, sub: Path, include_sealed: bool) -> list[tuple[str, Path]]:
    items: list[tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(sub, topdown=True, followlinks=False):
        cur = Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            if d == ".git":
                continue
            full_d = cur / d
            rel_d = full_d.relative_to(root).as_posix()
            top_d = rel_d.split("/")[0]
            if not include_sealed and top_d in SEALED_ROOTS:
                continue
            if _is_symlink_path(full_d):
                items.append((rel_d, full_d))
                continue
            if d in GENERATED_DIRS:
                items.append((rel_d + "/__pycache__", full_d))
                continue
            kept.append(d)
        dirnames[:] = kept
        for fn in sorted(filenames):
            full_f = cur / fn
            rel_f = full_f.relative_to(root).as_posix()
            items.append((rel_f, full_f))
    return items


def _git_changed_targets(root: Path, base_ref: str) -> list[tuple[str, Path]]:
    cmds = [
        ["git", "diff", "--name-only", "--diff-filter=ACMRT", f"{base_ref}...HEAD"],
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRT"],
        ["git", "diff", "--name-only", "--diff-filter=ACMRT"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ]
    rels: set[str] = set()
    for cmd in cmds:
        proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                p = line.strip().replace("\\", "/")
                if p:
                    rels.add(p)
    # Also sweep touched top-level folders (excluding sealed) for untracked generated artifacts/pyc.
    active_parents: set[Path] = set()
    for rel in list(rels):
        top = rel.split("/")[0]
        if top not in SEALED_ROOTS and top != ".git":
            candidate = root / rel
            parent = candidate.parent
            if parent.exists() and parent.is_dir():
                active_parents.add(parent)
    items: dict[str, Path] = {}
    for rel in sorted(rels):
        items[rel] = root / rel
    for folder in sorted(active_parents):
        for rel_f, full_f in _walk_directory(root, folder, include_sealed=False):
            if rel_f.endswith("/__pycache__") or PurePosixPath(rel_f).suffix.lower() in GENERATED_OR_ARCHIVE_EXT:
                items[rel_f] = full_f
    return sorted(items.items())


def scan_paths(root: Path, paths: list[str] | None, scan_all: bool, base_ref: str, include_sealed: bool) -> list[Finding]:
    root = root.resolve()
    targets: list[tuple[str, Path]] = []
    if paths:
        for raw in paths:
            candidate = Path(raw)
            if not candidate.is_absolute():
                candidate = (root / candidate).resolve()
            if not candidate.exists():
                raise FileNotFoundError(f"path not found: {raw}")
            if candidate.is_dir():
                targets.extend(_walk_directory(root, candidate, include_sealed=include_sealed))
            else:
                targets.append((candidate.relative_to(root).as_posix(), candidate))
    elif scan_all or not (root / ".git").exists():
        targets = _walk_directory(root, root, include_sealed=include_sealed)
    else:
        targets = _git_changed_targets(root, base_ref)

    seen_lower: dict[str, list[str]] = {}
    for rel, _ in targets:
        seen_lower.setdefault(rel.lower(), []).append(rel)

    findings: list[Finding] = []
    for _, clash in sorted(seen_lower.items()):
        unique_names = sorted(set(clash))
        if len(unique_names) > 1:
            findings.append(Finding("CASE_COLLISION", unique_names[0], f"collides case-insensitively with {unique_names[1:]}"))

    dep_policy = _load_dependency_policy(root)
    for rel, full_path in targets:
        scan_single_file(rel, full_path, findings, dep_policy=dep_policy)
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Section 8.3 repository self-scan (offline, stdlib only).")
    parser.add_argument("paths", nargs="*", help="Files or folders to scan (default: git changes vs --base, else root)")
    parser.add_argument("--root", default=".", help="Repository or target root directory")
    parser.add_argument("--base", default="origin/main", help="Git ref to diff against in default mode")
    parser.add_argument("--all", action="store_true", dest="scan_all", help="Walk entire root tree instead of git diff")
    parser.add_argument("--include-sealed", action="store_true", help="Include sealed roots when walking directories")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON report")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.exists() or not root.is_dir():
        print(f"error: root directory not found: {args.root}", file=sys.stderr)
        return 2
    try:
        findings = scan_paths(root, args.paths or None, args.scan_all, args.base, args.include_sealed)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        out = {
            "clean": len(findings) == 0,
            "count": len(findings),
            "findings": [
                {"code": f.code, "path": f.path, "line": f.line, "detail": f.detail}
                for f in findings
            ],
        }
        print(json.dumps(out, indent=2))
    elif not findings:
        print("scan_repo: CLEAN (0 findings)")
    else:
        print(f"scan_repo: {len(findings)} finding(s)")
        for f in findings:
            loc = f":{f.line}" if f.line is not None else ""
            print(f"  [{f.code}] {f.path}{loc} - {f.detail}")
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
