#!/usr/bin/env python3
"""check_threat_model.py - structure checker for docs/security/THREAT_MODEL.md.

DEV-07, slice S1.  Python 3 standard library only.  Run as:
    python3 -I docs/security/tools/check_threat_model.py --doc docs/security/THREAT_MODEL.md

It checks STRUCTURE: counts, scores, bands, ranking order, owners, test ids, cross-table
consistency, overclaiming phrases and personal-data patterns.  A clean run does NOT make
any threat judgement true and does NOT verify anything about the product source.

Exit codes: 0 = no findings, 1 = findings, 2 = input or usage error (TM-E-* code).
"""

import argparse
import json
import os
import re
import sys
from collections import namedtuple

TOOL_VERSION = "0.1.0"

MAX_BYTES = 2000000
MAX_LINES = 20000
MAX_LINE_CHARS = 20000
MAX_CARDS = 60

Finding = namedtuple("Finding", "code where msg")

OWNERS = ("DEV-06", "DEV-08", "DEV-09", "FOUNDER")
WHEN_VALUES = ("P0", "P1", "P2", "P3")
STATUS_VALUES = ("EXISTS", "PARTIAL", "MISSING", "UNKNOWN")
EVIDENCE_VALUES = ("PROMPT_FACT", "STALE_README_3_0_0", "SOURCE_READ_5_5_0", "NOT_READ")
COST_VALUES = ("LOW", "MED", "HIGH")
KIND_VALUES = ("UNIT", "API_AUTHZ", "API_SECURITY", "API_HOSTILE", "CONFIG_SCAN", "SCRIPT",
               "INTEGRATION", "BROWSER", "DNS_SCAN", "DRILL", "PROCESS", "PENTEST")
RUNS_IN_VALUES = ("CI", "PRE_RELEASE", "DRILL_MONTHLY", "DRILL_QUARTERLY", "MANUAL", "PENTEST")
TEST_STATUS_VALUES = ("NOT_WRITTEN", "WRITTEN_UNRUN", "PASSING", "FAILING")
STRIDE_ORDER = "STRIDE"
REQUIRED_FLAGS = ("approved", "security_reviewed", "pentested", "ca_reviewed", "filing_ready",
                  "production_ready")
HDR_KEYS = ("doc_id", "doc_version", "status", "scope", "source_verification",
            "test_status_policy", "expected_threats", "flags")
META_KEYS = ("rank", "L", "I", "score", "band", "stride", "owner", "with", "when", "elements",
             "assets", "abuse", "owasp", "residual_L", "residual_I", "residual_score")
REQUIRED_ABUSE = tuple("AC-%02d" % n for n in range(1, 10))
BLOCK_NAMES = ("HEADER", "LEVELS", "ELEMENTS", "ASSETS", "CONTROLS", "MATRIX", "SUMMARY",
               "CARDS", "WATCH", "ABUSE", "TESTS")

_INT_RE = re.compile(r"(0|[1-9][0-9]{0,8})")
_T_RE = re.compile(r"T[0-9]{2}")
_E_RE = re.compile(r"E[0-9]{2}")
_A_RE = re.compile(r"A[0-9]{2}")
_C_RE = re.compile(r"C[0-9]{2}")
_W_RE = re.compile(r"W[0-9]{2}")
_AC_RE = re.compile(r"AC-[0-9]{2}")
_CL_RE = re.compile(r"CL-[0-9]{2}")
_SEC_RE = re.compile(r"SEC-T[0-9]{2}-[0-9]{2}")
_L_RE = re.compile(r"L(10|[1-9])")
_OWASP_RE = re.compile(r"(API[0-9]{1,2}:2023|A[0-9]{2}:2021)")
_CARD_HEAD = re.compile(r"### (T[0-9]{2}) - (\S.*)")
_META_LINE = re.compile(r"`([^`]+)`")
_EXISTS_RE = re.compile(r"- (C[0-9]{2}) \[([A-Z_]+)\|([A-Z0-9_]+)\] (\S.*)")
_MIT_RE = re.compile(r"- (M[0-9]+) \[([A-Z]+)\] (\S.*) \(tests: (SEC-T[0-9]{2}-[0-9]{2}"
                     r"(?:, SEC-T[0-9]{2}-[0-9]{2})*)\)")

FORBIDDEN_PHRASES = [
    (re.compile(r"100\s*%\s*accurate", re.I), "100% accurate"),
    (re.compile(r"\bca[- ]approved\b", re.I), "CA-" + "approved"),
    (re.compile(r"cleartax\s+killer", re.I), "ClearTax " + "killer"),
    (re.compile(r"\bunhackable\b", re.I), "unhackable"),
    (re.compile(r"\bmilitary[- ]grade\b", re.I), "military-grade"),
    (re.compile(r"\bbank[- ]grade\b", re.I), "bank-grade"),
    (re.compile(r"\bfully secure\b", re.I), "fully secure"),
    (re.compile(r"\bguaranteed secure\b", re.I), "guar" + "anteed secure"),
    (re.compile(r"\bproduction[- ]ready\b", re.I), "production-" + "ready"),
    (re.compile(r"\b(supports|handles)\s+[0-9][0-9,]*\s+(registered\s+)?(users|concurrent)", re.I),
     "supports/handles N users"),
]
TARGET_TRIGGERS = ("100,000", "1 lakh", "30 concurrent", "p95")
TARGET_LABELS = ("TARGET", "NOT_MEASURED")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
_EMAIL_OK_DOMAINS = ("example.com", "example.org", "example.net", "example.invalid", "invalid",
                     "test", "localhost")
_IPV4_RE = re.compile(r"(?<![0-9.])((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?![0-9.])")
HYGIENE_PATTERNS = [
    ("PAN-like text", re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])")),
    ("12-digit number", re.compile(r"(?<![A-Za-z0-9])[0-9]{12}(?![A-Za-z0-9])")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS-style key", re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])")),
    ("OCI identifier", re.compile(r"ocid1\.[a-z0-9_.-]{6,}")),
    ("Google Drive or Docs link", re.compile(r"(?:drive|docs)\.google\.com", re.I)),
    ("JWT-like token", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("secret assignment", re.compile(
        r"(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]")),
]


class Ctx(object):
    def __init__(self):
        self.findings = []

    def add(self, code, where, msg):
        self.findings.append(Finding(code, str(where), msg))


def _no_dups(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key %r" % k)
        d[k] = v
    return d


def _bad_const(name):
    raise ValueError("non-finite number %s" % name)


def _finite_float(s):
    v = float(s)  # not money: rejects NaN/Infinity in JSON schema parser
    if v != v or v in (float("inf"), float("-inf")):  # not money: non-finite guard
        raise ValueError("non-finite number")
    return v


def loads_strict(text):
    """JSON with duplicate keys, NaN, Infinity and 1e999 refused."""
    return json.loads(text, object_pairs_hook=_no_dups, parse_constant=_bad_const,
                      parse_float=_finite_float)


# --------------------------------------------------------------------------- pure helpers

def score_of(likelihood, impact):
    return likelihood * impact


def band_of(score):
    if 20 <= score <= 25:
        return "CRITICAL"
    if 15 <= score <= 19:
        return "HIGH"
    if 10 <= score <= 14:
        return "MEDIUM"
    if 1 <= score <= 9:
        return "LOW"
    return None


def parse_num(tok):
    """Strict ASCII unsigned integer, no sign, no leading zero, at most 9 digits; else None."""
    if not isinstance(tok, str) or not _INT_RE.fullmatch(tok):
        return None
    return int(tok)


def _int_field(ctx, where, name, tok, lo, hi):
    v = parse_num(tok)
    if v is None:
        ctx.add("TM-NUM", where, "%s=%r is not a plain unsigned integer" % (name, tok))
        return None
    if v < lo or v > hi:
        ctx.add("TM-RANGE", where, "%s=%d is outside %d..%d" % (name, v, lo, hi))
        return None
    return v


def scan_hygiene(text, where="text"):
    """Personal-data, secret and drive-link patterns (also used on every file of the zip)."""
    out = []
    for i, line in enumerate(text.split("\n"), 1):
        if len(line) > MAX_LINE_CHARS:
            line = line[:MAX_LINE_CHARS]
        for label, rx in HYGIENE_PATTERNS:
            if rx.search(line):
                out.append(Finding("TM-LINT-PII", "%s line %d" % (where, i), "looks like: " + label))
        for m in _EMAIL_RE.finditer(line):
            dom = m.group(1).lower()
            if not (dom in _EMAIL_OK_DOMAINS or dom.endswith(".invalid") or dom.endswith(".test")):
                out.append(Finding("TM-LINT-PII", "%s line %d" % (where, i), "looks like: e-mail address"))
        for m in _IPV4_RE.finditer(line):
            parts = m.group(1).split(".")
            nums = [int(p) for p in parts]
            if max(nums) > 255:
                continue
            ip = m.group(1)
            if ip in ("127.0.0.1", "0.0.0.0"):
                continue
            if ip.startswith(("192.0.2.", "198.51.100.", "203.0.113.")):
                continue
            out.append(Finding("TM-LINT-PII", "%s line %d" % (where, i), "looks like: IPv4 address"))
    return out


def lint_claims(text):
    out = []
    for i, line in enumerate(text.split("\n"), 1):
        for rx, label in FORBIDDEN_PHRASES:
            if rx.search(line):
                out.append(Finding("TM-LINT-CLAIM", "line %d" % i, "forbidden wording: " + label))
        if any(t in line for t in TARGET_TRIGGERS):
            if not any(lab in line for lab in TARGET_LABELS):
                out.append(Finding("TM-LINT-TARGET", "line %d" % i,
                                   "capacity figure without TARGET or NOT_MEASURED on the same line"))
    return out


# --------------------------------------------------------------------------- block and table helpers

def _get_block(ctx, lines, name):
    begin = "<!-- TM:%s:BEGIN -->" % name
    end = "<!-- TM:%s:END -->" % name
    bs = [i for i, s in enumerate(lines) if s.strip() == begin]
    es = [i for i, s in enumerate(lines) if s.strip() == end]
    if len(bs) != 1 or len(es) != 1 or es[0] < bs[0]:
        ctx.add("TM-BLOCK", name, "block must appear exactly once, BEGIN before END")
        return None
    return [(i + 1, lines[i]) for i in range(bs[0] + 1, es[0])]


def _table_rows(ctx, name, block, ncols, id_re):
    rows = []
    seen = set()
    if block is None:
        return rows
    for ln, s in block:
        t = s.strip()
        if not t:
            continue
        if not (t.startswith("|") and t.endswith("|") and len(t) > 2):
            ctx.add("TM-ROW", "%s line %d" % (name, ln), "line is not a table row")
            continue
        cells = [c.strip() for c in t[1:-1].split("|")]
        if len(cells) != ncols:
            ctx.add("TM-ROW", "%s line %d" % (name, ln), "expected %d cells, found %d" % (ncols, len(cells)))
            continue
        if not id_re.fullmatch(cells[0]):
            ctx.add("TM-ID", "%s line %d" % (name, ln), "bad id %r" % cells[0][:40])
            continue
        if cells[0] in seen:
            ctx.add("TM-ID", "%s line %d" % (name, ln), "duplicate id %s" % cells[0])
            continue
        if any(c == "" for c in cells):
            ctx.add("TM-ROW", "%s line %d" % (name, ln), "empty cell in row %s" % cells[0])
            continue
        seen.add(cells[0])
        rows.append((ln, cells))
    if not rows:
        ctx.add("TM-ROW", name, "table has no usable rows")
    return rows


def _idlist(cell, rx):
    """'-' -> []; 'A,B' -> ['A','B']; None if any token is malformed."""
    if cell == "-":
        return []
    toks = [t.strip() for t in cell.split(",")]
    if any(not rx.fullmatch(t) for t in toks):
        return None
    return toks


# --------------------------------------------------------------------------- parsing

def _parse_header(ctx, block):
    h = {}
    if block is None:
        return h
    for ln, s in block:
        if not s.strip():
            continue
        m = re.fullmatch(r"([a-z_]+): (.*)", s.strip())
        if not m:
            ctx.add("TM-HDR-KEY", "line %d" % ln, "header line is not 'key: value'")
            continue
        k, v = m.group(1), m.group(2).strip()
        if k not in HDR_KEYS:
            ctx.add("TM-HDR-KEY", "line %d" % ln, "unknown header key %s" % k)
            continue
        if k in h:
            ctx.add("TM-HDR-KEY", "line %d" % ln, "duplicate header key %s" % k)
            continue
        h[k] = v
    for k in HDR_KEYS:
        if k not in h:
            ctx.add("TM-HDR-KEY", "header", "missing header key %s" % k)
    if h.get("status") is not None and h["status"] != "DRAFT_UNAPPROVED":
        ctx.add("TM-HDR-STATUS", "header", "status must be DRAFT_UNAPPROVED")
    if h.get("source_verification") not in (None, "NOT_DONE", "DONE"):
        ctx.add("TM-HDR-SRC", "header", "source_verification must be NOT_DONE or DONE")
    if h.get("test_status_policy") not in (None, "ALL_NOT_WRITTEN", "MIXED"):
        ctx.add("TM-HDR-KEY", "header", "test_status_policy must be ALL_NOT_WRITTEN or MIXED")
    if "flags" in h:
        got = {}
        for part in h["flags"].split(","):
            part = part.strip()
            m = re.fullmatch(r"([a-z_]+)=([a-z]+)", part)
            if not m:
                ctx.add("TM-HDR-FLAG", "header", "bad flag entry %r" % part[:40])
                continue
            got[m.group(1)] = m.group(2)
        for name in REQUIRED_FLAGS:
            if name not in got:
                ctx.add("TM-HDR-FLAG", "header", "missing flag %s" % name)
            elif got[name] != "false":
                ctx.add("TM-HDR-FLAG", "header", "flag %s must be false" % name)
        for name in got:
            if name not in REQUIRED_FLAGS:
                ctx.add("TM-HDR-FLAG", "header", "unknown flag %s" % name)
    return h


def _split_cards(ctx, block):
    cards = []
    cur = None
    if block is None:
        return cards
    for ln, s in block:
        m = _CARD_HEAD.fullmatch(s.rstrip())
        if m:
            cur = {"id": m.group(1), "title": m.group(2).strip(), "line": ln, "lines": []}
            cards.append(cur)
        elif cur is None:
            if s.strip():
                ctx.add("TM-CARD-LINE", "line %d" % ln, "text before the first card")
        else:
            cur["lines"].append((ln, s))
    return cards


def _parse_card(ctx, card):
    tid = card["id"]
    c = {"id": tid, "title": card["title"], "meta": {}, "story": [], "exists": [], "missing": [],
         "mitigations": [], "residual": "", "line": card["line"]}
    if "|" in card["title"]:
        ctx.add("TM-TITLE", tid, "title must not contain a pipe")
    section = None
    for ln, raw in card["lines"]:
        s = raw.rstrip()
        if not s.strip():
            continue
        if s.startswith("> "):
            c["story"].append(s[2:])
            continue
        m = _META_LINE.fullmatch(s)
        if m:
            for tok in m.group(1).split("; "):
                if "=" not in tok:
                    ctx.add("TM-FIELD-BAD", "%s line %d" % (tid, ln), "token without '=': %r" % tok[:40])
                    continue
                k, v = tok.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k not in META_KEYS:
                    ctx.add("TM-FIELD-UNKNOWN", "%s line %d" % (tid, ln), "unknown field %s" % k)
                    continue
                if k in c["meta"]:
                    ctx.add("TM-FIELD-DUP", "%s line %d" % (tid, ln), "duplicate field %s" % k)
                    continue
                c["meta"][k] = v
            continue
        if s == "**exists:**":
            section = "exists"
            continue
        if s == "**missing:**":
            section = "missing"
            continue
        if s == "**mitigations:**":
            section = "mitigations"
            continue
        if s.startswith("**residual:**"):
            c["residual"] = s[len("**residual:**"):].strip()
            section = "residual"
            continue
        if s.startswith("- ") and section in ("exists", "missing", "mitigations"):
            c[section].append((ln, s))
            continue
        ctx.add("TM-CARD-LINE", "%s line %d" % (tid, ln), "unexpected line in card")
    for k in META_KEYS:
        if k not in c["meta"]:
            ctx.add("TM-FIELD-MISSING", tid, "missing field %s" % k)
    if sum(len(x) for x in c["story"]) < 60:
        ctx.add("TM-STORY", tid, "attack story missing or shorter than 60 characters")
    if len(c["residual"]) < 10:
        ctx.add("TM-STORY", tid, "residual text missing or shorter than 10 characters")
    return c


# --------------------------------------------------------------------------- main check

def check_text(text, claims=None, expected=None):
    """Return a list of Finding for a document text.  claims: parsed claims.json dict or None."""
    if not isinstance(text, str):
        return [Finding("TM-E-TYPE", "document", "document text must be a str")]
    ctx = Ctx()
    try:
        _check(ctx, text, claims, expected)
    except Exception as exc:  # never crash on hostile input
        ctx.add("TM-INTERNAL", "checker", "%s: %s" % (type(exc).__name__, str(exc)[:200]))
    return ctx.findings


def _check(ctx, text, claims, expected):
    if "\x00" in text:
        ctx.add("TM-E-NUL", "document", "NUL byte in document")
        return
    lines = text.replace("\r\n", "\n").split("\n")
    if len(lines) > MAX_LINES:
        ctx.add("TM-E-LINES", "document", "more than %d lines" % MAX_LINES)
        return
    for i, s in enumerate(lines, 1):
        if len(s) > MAX_LINE_CHARS:
            ctx.add("TM-E-LONGLINE", "line %d" % i, "line longer than %d characters" % MAX_LINE_CHARS)
            return

    blocks = {}
    for name in BLOCK_NAMES:
        blocks[name] = _get_block(ctx, lines, name)

    hdr = _parse_header(ctx, blocks["HEADER"])
    src_done = hdr.get("source_verification") == "DONE"
    policy = hdr.get("test_status_policy")
    exp = expected
    if exp is None and "expected_threats" in hdr:
        exp = parse_num(hdr["expected_threats"])
        if exp is None:
            ctx.add("TM-NUM", "header", "expected_threats is not a plain unsigned integer")

    # simple tables
    levels = _table_rows(ctx, "LEVELS", blocks["LEVELS"], 2, _L_RE)
    level_ids = set(r[1][0] for r in levels)
    for n in range(1, 11):
        if "L%d" % n not in level_ids:
            ctx.add("TM-LEVEL", "LEVELS", "level L%d is not defined" % n)
    elements = _table_rows(ctx, "ELEMENTS", blocks["ELEMENTS"], 3, _E_RE)
    element_ids = set(r[1][0] for r in elements)
    assets = _table_rows(ctx, "ASSETS", blocks["ASSETS"], 3, _A_RE)
    asset_ids = set(r[1][0] for r in assets)

    # cards
    raw_cards = _split_cards(ctx, blocks["CARDS"])
    if len(raw_cards) > MAX_CARDS:
        ctx.add("TM-E-TOOMANY", "CARDS", "more than %d cards" % MAX_CARDS)
        return
    cards = [_parse_card(ctx, rc) for rc in raw_cards]
    ids = [c["id"] for c in cards]
    seen = set()
    for t in ids:
        if t in seen:
            ctx.add("TM-ID", t, "duplicate threat id")
        seen.add(t)
        if t == "T00":
            ctx.add("TM-ID", t, "T00 is not allowed")
    card_ids = set(ids)
    if exp is not None and len(cards) != exp:
        ctx.add("TM-COUNT", "CARDS", "expected %d threat cards, found %d" % (exp, len(cards)))

    # tests catalogue
    tests = _table_rows(ctx, "TESTS", blocks["TESTS"], 7, _SEC_RE)
    test_by_id = {}
    for ln, cells in tests:
        tid, thr, kind, level, runs, crit, status = cells
        where = "%s line %d" % (tid, ln)
        test_by_id[tid] = {"threat": thr, "level": level, "kind": kind, "status": status}
        if tid[4:7] != thr:
            ctx.add("TM-TEST-REF", where, "test id belongs to %s but threat column says %s" % (tid[4:7], thr))
        if thr not in card_ids:
            ctx.add("TM-TEST-REF", where, "threat %s has no card" % thr)
        if kind not in KIND_VALUES:
            ctx.add("TM-TEST-KIND", where, "unknown kind %s" % kind)
        if not _L_RE.fullmatch(level) or level not in level_ids:
            ctx.add("TM-TEST-LEVEL", where, "level %s is not defined in LEVELS" % level)
        if runs not in RUNS_IN_VALUES:
            ctx.add("TM-TEST-KIND", where, "unknown runs-in value %s" % runs)
        if len(crit) < 15:
            ctx.add("TM-TEST-REF", where, "pass criterion shorter than 15 characters")
        if status not in TEST_STATUS_VALUES:
            ctx.add("TM-TEST-STATUS", where, "unknown status %s" % status)
        elif policy == "ALL_NOT_WRITTEN" and status != "NOT_WRITTEN":
            ctx.add("TM-TEST-STATUS", where, "status %s is not allowed while test_status_policy is ALL_NOT_WRITTEN" % status)

    # matrix
    matrix = _table_rows(ctx, "MATRIX", blocks["MATRIX"], 8, _E_RE)
    derived_stride = {}
    derived_elems = {}
    matrix_elems = set()
    for ln, cells in matrix:
        eid = cells[0]
        where = "MATRIX %s" % eid
        matrix_elems.add(eid)
        if eid not in element_ids:
            ctx.add("TM-MATRIX", where, "element %s is not defined in ELEMENTS" % eid)
        any_threat = False
        for k in range(6):
            lst = _idlist(cells[2 + k], _T_RE)
            if lst is None:
                ctx.add("TM-MATRIX", where, "bad threat list in column %s" % STRIDE_ORDER[k])
                continue
            for t in lst:
                if t not in card_ids:
                    ctx.add("TM-MATRIX", where, "%s is not a threat card" % t)
                    continue
                any_threat = True
                derived_stride.setdefault(t, set()).add(STRIDE_ORDER[k])
                derived_elems.setdefault(t, set()).add(eid)
        if not any_threat:
            ctx.add("TM-MATRIX", where, "element has no threat in any STRIDE column")
    for eid in sorted(element_ids - matrix_elems):
        ctx.add("TM-MATRIX", eid, "element has no matrix row")

    # abuse table
    abuse = _table_rows(ctx, "ABUSE", blocks["ABUSE"], 5, _AC_RE)
    abuse_by_id = {}
    for ln, cells in abuse:
        abuse_by_id[cells[0]] = cells[2]
        if not _T_RE.fullmatch(cells[2]) or cells[2] not in card_ids:
            ctx.add("TM-ABUSE", cells[0], "threat %s is not a card" % cells[2][:20])
    for a in REQUIRED_ABUSE:
        if a not in abuse_by_id:
            ctx.add("TM-ABUSE", a, "required abuse case is missing")

    # controls
    controls = _table_rows(ctx, "CONTROLS", blocks["CONTROLS"], 8, _C_RE)
    control_by_id = {}
    threats_with_control = set()
    claim_ids_in_doc = {}
    for ln, cells in controls:
        cid, _name, _where, status, evidence, claim, thr, tst = cells
        where = "%s line %d" % (cid, ln)
        control_by_id[cid] = {"status": status, "evidence": evidence, "threats": [], "claims": []}
        if status not in STATUS_VALUES:
            ctx.add("TM-CTRL", where, "unknown status %s" % status)
        if evidence not in EVIDENCE_VALUES:
            ctx.add("TM-CTRL", where, "unknown evidence tag %s" % evidence)
        if evidence == "NOT_READ" and status != "UNKNOWN":
            ctx.add("TM-EXISTS", where, "a NOT_READ row can only be UNKNOWN, not %s" % status)
        if evidence == "SOURCE_READ_5_5_0" and not src_done:
            ctx.add("TM-HDR-SRC", where, "SOURCE_READ_5_5_0 while source_verification is NOT_DONE")
        cl = _idlist(claim, _CL_RE)
        if cl is None:
            ctx.add("TM-CTRL", where, "bad claim list")
            cl = []
        control_by_id[cid]["claims"] = cl
        for x in cl:
            claim_ids_in_doc.setdefault(x, []).append(cid)
        tl = _idlist(thr, _T_RE)
        if tl is None or not tl:
            ctx.add("TM-CTRL", where, "bad or empty threat list")
            tl = []
        for t in tl:
            if t not in card_ids:
                ctx.add("TM-CTRL", where, "%s is not a threat card" % t)
            else:
                threats_with_control.add(t)
        control_by_id[cid]["threats"] = tl
        sl = _idlist(tst, _SEC_RE)
        if sl is None or not sl:
            ctx.add("TM-CTRL", where, "every control needs at least one test id")
            sl = []
        for x in sl:
            if x not in test_by_id:
                ctx.add("TM-CTRL", where, "test %s is not in the catalogue" % x)
    for t in ids:
        if t not in threats_with_control:
            ctx.add("TM-CTRL", t, "threat is not covered by any control row")

    # claims cross-check
    if claims is not None:
        cl_list = claims.get("claims", []) if isinstance(claims, dict) else []
        cl_by_id = {}
        for item in cl_list:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                cl_by_id[item["id"]] = item
        for x, owners_ in claim_ids_in_doc.items():
            if x not in cl_by_id:
                ctx.add("TM-CLAIM", x, "claim referenced by %s is not in claims.json" % ",".join(owners_))
        for x, item in cl_by_id.items():
            ctrl = item.get("control")
            if ctrl not in control_by_id:
                ctx.add("TM-CLAIM", x, "claim points at unknown control %s" % ctrl)
            elif x not in control_by_id[ctrl]["claims"]:
                ctx.add("TM-CLAIM", x, "control %s does not list claim %s" % (ctrl, x))

    # cards: field validation
    min_score = None
    prev_key = None
    referenced_tests = {}
    for pos, c in enumerate(cards, 1):
        tid = c["id"]
        m = c["meta"]
        num = int(tid[1:]) if _T_RE.fullmatch(tid) else 0
        rank = _int_field(ctx, tid, "rank", m["rank"], 1, MAX_CARDS) if "rank" in m else None
        if rank is not None and rank != pos:
            ctx.add("TM-RANK", tid, "rank %d does not match position %d" % (rank, pos))
        likelihood = _int_field(ctx, tid, "L", m["L"], 1, 5) if "L" in m else None
        impact = _int_field(ctx, tid, "I", m["I"], 1, 5) if "I" in m else None
        score = _int_field(ctx, tid, "score", m["score"], 1, 25) if "score" in m else None
        if likelihood is not None and impact is not None and score is not None:
            if score != score_of(likelihood, impact):
                ctx.add("TM-SCORE", tid, "score %d is not L x I = %d" % (score, score_of(likelihood, impact)))
        if score is not None and "band" in m:
            if m["band"] != band_of(score):
                ctx.add("TM-BAND", tid, "band %s does not match score %d (%s)" % (m["band"], score, band_of(score)))
        if score is not None and impact is not None:
            key = (-score, -impact, num)
            if prev_key is not None and key < prev_key:
                ctx.add("TM-RANK", tid, "cards are not in ranking order (score, then impact, then id)")
            prev_key = key
            min_score = score if min_score is None else min(min_score, score)
        # stride
        if "stride" in m:
            letters = [x.strip() for x in m["stride"].split(",")]
            if (not letters or any(len(x) != 1 or x not in STRIDE_ORDER for x in letters)
                    or len(set(letters)) != len(letters)):
                ctx.add("TM-STRIDE", tid, "stride must be distinct letters from S,T,R,I,D,E")
            else:
                if set(letters) != derived_stride.get(tid, set()):
                    ctx.add("TM-STRIDE", tid, "stride %s does not match the matrix (%s)" % (
                        ",".join(sorted(letters)), ",".join(sorted(derived_stride.get(tid, set()))) or "none"))
        # owner, with, when
        if m.get("owner") is not None and m["owner"] not in OWNERS:
            ctx.add("TM-OWNER", tid, "owner %r is not one of %s" % (m["owner"][:30], ", ".join(OWNERS)))
        if "with" in m and m["with"] != "none":
            for w in [x.strip() for x in m["with"].split(",")]:
                if w not in OWNERS:
                    ctx.add("TM-OWNER", tid, "with-owner %r is not one of %s" % (w[:30], ", ".join(OWNERS)))
        if "when" in m:
            if m["when"] not in WHEN_VALUES:
                ctx.add("TM-WHEN", tid, "when must be one of P0, P1, P2, P3")
            elif score is not None:
                if score >= 20 and m["when"] != "P0":
                    ctx.add("TM-WHEN", tid, "score %d requires when=P0" % score)
                if score >= 15 and m["when"] not in ("P0", "P1"):
                    ctx.add("TM-WHEN", tid, "score %d requires when=P0 or P1" % score)
        # elements
        if "elements" in m:
            el = _idlist(m["elements"], _E_RE)
            if el is None or not el:
                ctx.add("TM-ELEM", tid, "elements must be a list of E-ids")
            else:
                for e in el:
                    if e not in element_ids:
                        ctx.add("TM-ELEM", tid, "element %s is not defined" % e)
                if set(el) != derived_elems.get(tid, set()):
                    ctx.add("TM-ELEM", tid, "elements %s do not match the matrix (%s)" % (
                        ",".join(sorted(el)), ",".join(sorted(derived_elems.get(tid, set()))) or "none"))
        if "assets" in m:
            al = _idlist(m["assets"], _A_RE)
            if al is None or not al:
                ctx.add("TM-ASSET", tid, "assets must be a list of A-ids")
            else:
                for a in al:
                    if a not in asset_ids:
                        ctx.add("TM-ASSET", tid, "asset %s is not defined" % a)
        if "abuse" in m:
            ab = [] if m["abuse"] == "none" else [x.strip() for x in m["abuse"].split(",")]
            for a in ab:
                if not _AC_RE.fullmatch(a) or a not in abuse_by_id:
                    ctx.add("TM-ABUSE", tid, "abuse case %r is not in the abuse table" % a[:20])
                elif abuse_by_id[a] != tid:
                    ctx.add("TM-ABUSE", tid, "abuse table maps %s to %s, not %s" % (a, abuse_by_id[a], tid))
            for a, t in abuse_by_id.items():
                if t == tid and a not in ab:
                    ctx.add("TM-ABUSE", tid, "abuse table maps %s here but the card does not list it" % a)
        if "owasp" in m and m["owasp"] != "none":
            for o in [x.strip() for x in m["owasp"].split(",")]:
                if not _OWASP_RE.fullmatch(o):
                    ctx.add("TM-OWASP", tid, "owasp reference %r is malformed" % o[:20])
        # residual
        rl = _int_field(ctx, tid, "residual_L", m["residual_L"], 1, 5) if "residual_L" in m else None
        ri = _int_field(ctx, tid, "residual_I", m["residual_I"], 1, 5) if "residual_I" in m else None
        rs = _int_field(ctx, tid, "residual_score", m["residual_score"], 1, 25) if "residual_score" in m else None
        if rl is not None and ri is not None and rs is not None:
            if rs != score_of(rl, ri):
                ctx.add("TM-RESID", tid, "residual_score %d is not residual_L x residual_I = %d" % (rs, score_of(rl, ri)))
        if rs is not None and score is not None and rs > score:
            ctx.add("TM-RESID", tid, "residual score %d is higher than the current score %d" % (rs, score))
        # exists bullets
        if not c["exists"]:
            ctx.add("TM-EXISTS", tid, "card has no exists bullets")
        for ln, s in c["exists"]:
            mm = _EXISTS_RE.fullmatch(s)
            if not mm:
                ctx.add("TM-EXISTS", "%s line %d" % (tid, ln), "exists bullet must be '- Cnn [STATUS|EVIDENCE] text'")
                continue
            cid, st, ev = mm.group(1), mm.group(2), mm.group(3)
            row = control_by_id.get(cid)
            if row is None:
                ctx.add("TM-EXISTS", "%s line %d" % (tid, ln), "control %s is not in the inventory" % cid)
                continue
            if st != row["status"] or ev != row["evidence"]:
                ctx.add("TM-EXISTS", "%s line %d" % (tid, ln), "tags [%s|%s] differ from the inventory row [%s|%s]" % (
                    st, ev, row["status"], row["evidence"]))
            if tid not in row["threats"]:
                ctx.add("TM-EXISTS", "%s line %d" % (tid, ln), "inventory row %s does not list %s" % (cid, tid))
        if not c["missing"]:
            ctx.add("TM-CARD-SECTION", tid, "card has no missing bullets")
        # mitigations
        if len(c["mitigations"]) < 2:
            ctx.add("TM-MIT", tid, "at least two mitigations are required")
        has_low = False
        expect_n = 1
        for ln, s in c["mitigations"]:
            mm = _MIT_RE.fullmatch(s)
            where = "%s line %d" % (tid, ln)
            if not mm:
                ctx.add("TM-MIT", where, "mitigation must be '- Mn [COST] text (tests: SEC-Tnn-nn, ...)'")
                continue
            mid, cost, tlist = mm.group(1), mm.group(2), mm.group(4)
            if cost not in COST_VALUES:
                ctx.add("TM-MIT", where, "cost must be LOW, MED or HIGH")
            if cost == "LOW":
                has_low = True
            if mid != "M%d" % expect_n:
                ctx.add("TM-MIT", where, "expected M%d, found %s" % (expect_n, mid))
            expect_n += 1
            for x in [y.strip() for y in tlist.split(",")]:
                if x not in test_by_id:
                    ctx.add("TM-TEST-REF", where, "test %s is not in the catalogue" % x)
                elif test_by_id[x]["threat"] != tid:
                    ctx.add("TM-TEST-REF", where, "test %s belongs to %s, not %s" % (x, test_by_id[x]["threat"], tid))
                else:
                    referenced_tests.setdefault(tid, set()).add(x)
        if c["mitigations"] and not has_low:
            ctx.add("TM-MIT", tid, "no LOW-cost mitigation: every threat needs a cheap first step")

    # orphan tests
    for tid_, info in sorted(test_by_id.items()):
        if info["threat"] in card_ids and tid_ not in referenced_tests.get(info["threat"], set()):
            ctx.add("TM-TEST-REF", tid_, "test is not referenced by any mitigation of %s" % info["threat"])

    # watch list
    watch = _table_rows(ctx, "WATCH", blocks["WATCH"], 7, _W_RE)
    for ln, cells in watch:
        wid = cells[0]
        wl = _int_field(ctx, wid, "L", cells[2], 1, 5)
        wi = _int_field(ctx, wid, "I", cells[3], 1, 5)
        ws = _int_field(ctx, wid, "score", cells[4], 1, 25)
        if wl is not None and wi is not None and ws is not None and ws != score_of(wl, wi):
            ctx.add("TM-WATCH", wid, "score %d is not L x I = %d" % (ws, score_of(wl, wi)))
        if ws is not None and min_score is not None and ws > min_score:
            ctx.add("TM-WATCH", wid, "watch score %d is above the lowest top-20 score %d" % (ws, min_score))
        if cells[5] not in OWNERS:
            ctx.add("TM-OWNER", wid, "owner %r is not one of %s" % (cells[5][:30], ", ".join(OWNERS)))

    # summary drift
    if not [f for f in ctx.findings if f.code in ("TM-BLOCK",) and f.where == "SUMMARY"]:
        sblock = blocks["SUMMARY"]
        if sblock is not None:
            want = build_summary(cards, test_by_id, tests)
            have = [s.rstrip() for _, s in sblock if s.strip()]
            if want is not None and have != want:
                ctx.add("TM-SUMMARY", "SUMMARY", "summary table differs from the cards; run --write-summary")

    ctx.findings.extend(lint_claims(text))
    ctx.findings.extend(scan_hygiene(text, "document"))


def build_summary(cards, test_by_id, tests_rows):
    """Expected summary table (list of lines) or None if the cards cannot be summarised."""
    order = sorted(cells[0] for _, cells in tests_rows)
    out = ["| Rank | ID | Threat | L | I | Score | Band | Residual | Owner | When | Tests |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for pos, c in enumerate(cards, 1):
        m = c["meta"]
        need = ("L", "I", "score", "band", "owner", "when", "residual_score")
        if any(k not in m for k in need):
            return None
        tl = ["%s (%s)" % (x, test_by_id[x]["level"]) for x in order
              if x in test_by_id and test_by_id[x]["threat"] == c["id"]]
        out.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            pos, c["id"], c["title"], m["L"], m["I"], m["score"], m["band"], m["residual_score"],
            m["owner"], m["when"], ", ".join(tl)))
    return out


# --------------------------------------------------------------------------- file level

def load_bytes(data):
    """Decode bytes to text or return (None, finding)."""
    if len(data) > MAX_BYTES:
        return None, Finding("TM-E-TOOBIG", "document", "larger than %d bytes" % MAX_BYTES)
    if b"\x00" in data:
        return None, Finding("TM-E-NUL", "document", "NUL byte in document")
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, Finding("TM-E-ENCODING", "document", "document is not valid UTF-8")


def check_bytes(data, claims=None, expected=None):
    if not isinstance(data, (bytes, bytearray)):
        return [Finding("TM-E-TYPE", "document", "document must be bytes")]
    text, bad = load_bytes(bytes(data))
    if bad is not None:
        return [bad]
    return check_text(text, claims=claims, expected=expected)


def read_file_bytes(path):
    """Return (bytes, finding)."""
    try:
        if not os.path.isfile(path):
            return None, Finding("TM-E-NOFILE", str(path)[:200], "not a regular file")
        size = os.path.getsize(path)
        if size > MAX_BYTES:
            return None, Finding("TM-E-TOOBIG", str(path)[:200], "larger than %d bytes" % MAX_BYTES)
        with open(path, "rb") as f:
            return f.read(MAX_BYTES + 1), None
    except OSError as exc:
        return None, Finding("TM-E-NOFILE", str(path)[:200], "cannot read: %s" % exc.__class__.__name__)


def load_claims(path):
    """Return (dict, finding)."""
    data, bad = read_file_bytes(path)
    if bad is not None:
        return None, Finding("TM-E-CLAIMS", str(path)[:200], bad.msg)
    try:
        obj = loads_strict(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, Finding("TM-E-CLAIMS", str(path)[:200], "claims file is not valid strict JSON")
    if not isinstance(obj, dict) or not isinstance(obj.get("claims"), list):
        return None, Finding("TM-E-CLAIMS", str(path)[:200], "claims file has no 'claims' list")
    return obj, None


def summary_from_text(text):
    """Return the expected summary lines for a document, or None."""
    ctx = Ctx()
    lines = text.replace("\r\n", "\n").split("\n")
    cards_block = _get_block(ctx, lines, "CARDS")
    tests_block = _get_block(ctx, lines, "TESTS")
    if cards_block is None or tests_block is None:
        return None
    levels_ok = _table_rows(ctx, "TESTS", tests_block, 7, _SEC_RE)
    cards = [_parse_card(ctx, rc) for rc in _split_cards(ctx, cards_block)]
    test_by_id = {cells[0]: {"threat": cells[1], "level": cells[3]} for _, cells in levels_ok}
    if ctx.findings:
        return None
    return build_summary(cards, test_by_id, levels_ok)


def write_summary(path):
    data, bad = read_file_bytes(path)
    if bad is not None:
        return bad
    text, bad = load_bytes(data)
    if bad is not None:
        return bad
    want = summary_from_text(text)
    if want is None:
        return Finding("TM-E-SUMMARY", str(path)[:200], "cards or tests do not parse; cannot write the summary")
    lines = text.split("\n")
    b = [i for i, s in enumerate(lines) if s.strip() == "<!-- TM:SUMMARY:BEGIN -->"]
    e = [i for i, s in enumerate(lines) if s.strip() == "<!-- TM:SUMMARY:END -->"]
    if len(b) != 1 or len(e) != 1 or e[0] < b[0]:
        return Finding("TM-E-SUMMARY", str(path)[:200], "summary markers missing")
    new = lines[:b[0] + 1] + want + lines[e[0]:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(new))
    os.replace(tmp, path)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Structure checker for THREAT_MODEL.md")
    ap.add_argument("--doc", required=True, help="path to THREAT_MODEL.md")
    ap.add_argument("--claims", default=None, help="path to claims.json (default: next to the document)")
    ap.add_argument("--no-claims", action="store_true", help="skip the claims.json cross-check")
    ap.add_argument("--expected-threats", type=int, default=None, help="override the header value")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    ap.add_argument("--emit-summary", action="store_true", help="print the expected summary table")
    ap.add_argument("--write-summary", action="store_true", help="rewrite the summary block in place")
    args = ap.parse_args(argv)

    if args.write_summary:
        bad = write_summary(args.doc)
        if bad is not None:
            print("%s %s %s" % bad)
            return 2
        print("summary written")
        return 0

    data, bad = read_file_bytes(args.doc)
    if bad is not None:
        print("%s %s %s" % bad)
        return 2
    text, bad = load_bytes(data)
    if bad is not None:
        print("%s %s %s" % bad)
        return 2

    if args.emit_summary:
        want = summary_from_text(text)
        if want is None:
            print("TM-E-SUMMARY document cards or tests do not parse")
            return 2
        print("\n".join(want))
        return 0

    claims = None
    if not args.no_claims:
        cpath = args.claims or os.path.join(os.path.dirname(os.path.abspath(args.doc)), "claims.json")
        claims, cbad = load_claims(cpath)
        if cbad is not None:
            print("%s %s %s" % cbad)
            return 2

    findings = check_text(text, claims=claims, expected=args.expected_threats)
    if args.json:
        print(json.dumps({"tool": "check_threat_model", "version": TOOL_VERSION, "doc": args.doc,
                          "findings": [f._asdict() for f in findings]}, indent=2, sort_keys=True))
    else:
        for f in findings:
            print("%s  %s  %s" % (f.code, f.where, f.msg))
        print("RESULT: %s (%d findings)" % ("OK" if not findings else "FAIL", len(findings)))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
