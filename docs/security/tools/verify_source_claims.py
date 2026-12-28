#!/usr/bin/env python3
"""verify_source_claims.py - read-only pattern evidence for docs/security/claims.json.

DEV-07, slice S1.  Python 3 standard library only.  Run from the repo root:
    python3 -I docs/security/tools/verify_source_claims.py --repo .

It looks inside taxdesk/ (never edits it, never follows symlinks, never touches the network)
and prints, per claim, one verdict plus file:line evidence and a SHA-256 of each file read.
A match is a pointer to a line a person must read.  It is NOT proof that a control works,
and a miss is NOT proof that a control is absent (the code may live in another file).

Verdicts:  PATTERN_FOUND, NO_REVIEW_HITS, REVIEW_NEEDED, PATTERN_NOT_FOUND, FORBIDDEN_FOUND,
           FILE_NOT_FOUND.
Exit codes: 0 = every claim PATTERN_FOUND or NO_REVIEW_HITS, 1 = something to read,
            2 = usage or input error (VS-E-* code).
"""

import argparse
import hashlib
import json
import os
import re
import sys

TOOL_VERSION = "0.1.0"

MAX_CLAIMS_BYTES = 1000000
MAX_FILE_BYTES = 5000000
MAX_FILES_TOTAL = 20000
MAX_FILES_PER_CLAIM = 2000
MAX_EVIDENCE = 5
MAX_LINE = 2000
MAX_PATTERN = 300
MAX_CLAIMS = 200

SKIP_DIRS = (".git", "node_modules", "target", "build", "__pycache__", ".idea", ".vscode")
TEST_DIRS = ("test", "tests", "__tests__", "fixtures", "testdata")
DEFAULT_EXT = (".java", ".js", ".html")

_ID_RE = re.compile(r"CL-[0-9]{2}")
_CTRL_RE = re.compile(r"C[0-9]{2}")
_BASENAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,80}")
_EXT_RE = re.compile(r"\.[a-z0-9]{1,6}")
# a group containing a quantifier, itself followed by a quantifier: the classic ReDoS shape
_NESTED_QUANT = re.compile(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)[+*{]")


class ClaimError(Exception):
    pass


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


# --------------------------------------------------------------------------- claims

def _compile_list(cid, key, lst):
    out = []
    if not isinstance(lst, list):
        raise ClaimError("%s: %s must be a list" % (cid, key))
    for pat in lst:
        if not isinstance(pat, str) or not pat or len(pat) > MAX_PATTERN:
            raise ClaimError("%s: %s has an empty, non-text or over-long pattern" % (cid, key))
        if _NESTED_QUANT.search(pat):
            raise ClaimError("%s: %s pattern %r has a nested quantifier (ReDoS risk)" % (cid, key, pat[:40]))
        try:
            out.append((pat, re.compile(pat)))
        except re.error as exc:
            raise ClaimError("%s: %s pattern %r does not compile: %s" % (cid, key, pat[:40], exc))
    return out


def validate_claims(obj):
    """Return a list of normalised claim dicts or raise ClaimError."""
    if not isinstance(obj, dict) or not isinstance(obj.get("claims"), list):
        raise ClaimError("claims file needs a 'claims' list")
    if len(obj["claims"]) > MAX_CLAIMS:
        raise ClaimError("more than %d claims" % MAX_CLAIMS)
    out = []
    seen = set()
    for item in obj["claims"]:
        if not isinstance(item, dict):
            raise ClaimError("a claim is not an object")
        cid = item.get("id")
        if not isinstance(cid, str) or not _ID_RE.fullmatch(cid):
            raise ClaimError("bad claim id %r" % (cid if not isinstance(cid, str) else cid[:20]))
        if cid in seen:
            raise ClaimError("duplicate claim id %s" % cid)
        seen.add(cid)
        ctrl = item.get("control")
        if not isinstance(ctrl, str) or not _CTRL_RE.fullmatch(ctrl):
            raise ClaimError("%s: bad control id" % cid)
        fname = item.get("file")
        if not isinstance(fname, str) or not (fname == "*" or _BASENAME_RE.fullmatch(fname)):
            raise ClaimError("%s: 'file' must be a plain file name or '*'" % cid)
        if fname in (".", ".."):
            raise ClaimError("%s: 'file' must be a plain file name or '*'" % cid)
        ext = item.get("ext", list(DEFAULT_EXT))
        if (not isinstance(ext, list) or not ext
                or any((not isinstance(e, str)) or not _EXT_RE.fullmatch(e) for e in ext)):
            raise ClaimError("%s: 'ext' must be a list of extensions like '.java'" % cid)
        stmt = item.get("statement")
        if not isinstance(stmt, str) or not stmt.strip():
            raise ClaimError("%s: statement is missing" % cid)
        must = _compile_list(cid, "must_match", item.get("must_match", []))
        mustnot = _compile_list(cid, "must_not_match", item.get("must_not_match", []))
        review = _compile_list(cid, "review_if_match", item.get("review_if_match", []))
        if not (must or mustnot or review):
            raise ClaimError("%s: a claim needs at least one pattern" % cid)
        out.append({"id": cid, "control": ctrl, "file": fname, "ext": ext, "statement": stmt.strip(),
                    "must": must, "mustnot": mustnot, "review": review})
    return out


def load_claims(path):
    try:
        if not os.path.isfile(path):
            raise ClaimError("claims file not found")
        if os.path.getsize(path) > MAX_CLAIMS_BYTES:
            raise ClaimError("claims file is larger than %d bytes" % MAX_CLAIMS_BYTES)
        with open(path, "rb") as f:
            raw = f.read(MAX_CLAIMS_BYTES + 1)
        obj = loads_strict(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ClaimError("claims file cannot be read as JSON (%s)" % exc.__class__.__name__)
    return validate_claims(obj)


# --------------------------------------------------------------------------- tree

def index_tree(src_root, include_tests=False):
    """Return (files, notes).  files: list of dicts with abs, rel, name, ext.  No symlinks."""
    files = []
    notes = []
    real_root = os.path.realpath(src_root)
    for dirpath, dirnames, filenames in os.walk(src_root, followlinks=False):
        keep = []
        for d in sorted(dirnames):
            full = os.path.join(dirpath, d)
            if os.path.islink(full):
                notes.append("skipped symlinked directory %s" % os.path.relpath(full, src_root))
                continue
            if d in SKIP_DIRS:
                continue
            if not include_tests and d.lower() in TEST_DIRS:
                continue
            keep.append(d)
        dirnames[:] = keep
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            if os.path.islink(full):
                notes.append("skipped symlink %s" % os.path.relpath(full, src_root))
                continue
            real = os.path.realpath(full)
            if not (real == real_root or real.startswith(real_root + os.sep)):
                notes.append("skipped path outside the tree %s" % os.path.relpath(full, src_root))
                continue
            ext = os.path.splitext(fn)[1].lower()
            files.append({"abs": full, "rel": os.path.relpath(full, src_root).replace(os.sep, "/"),
                          "name": fn, "ext": ext})
            if len(files) > MAX_FILES_TOTAL:
                raise ClaimError("more than %d files under the source tree" % MAX_FILES_TOTAL)
    files.sort(key=lambda x: x["rel"])
    return files, notes


def read_text(path):
    """Return (text, sha256, size, status).  status: OK, TOO_BIG, BINARY, UNREADABLE."""
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        try:
            chunks = []
            total = 0
            while total <= MAX_FILE_BYTES:
                chunk = os.read(fd, 1 << 16)
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            data = b"".join(chunks)
        finally:
            os.close(fd)
    except OSError:
        return None, None, 0, "UNREADABLE"
    if len(data) > MAX_FILE_BYTES:
        return None, None, len(data), "TOO_BIG"
    digest = hashlib.sha256(data).hexdigest()
    if b"\x00" in data[:4096]:
        return None, digest, len(data), "BINARY"
    return data.decode("utf-8", errors="replace"), digest, len(data), "OK"


# --------------------------------------------------------------------------- evaluation

def _hits(patterns, texts):
    """texts: list of (rel, text).  Return {pattern: [(rel, lineno, line)]} (bounded)."""
    out = dict((p, []) for p, _ in patterns)
    for rel, text in texts:
        for i, line in enumerate(text.split("\n"), 1):
            if len(line) > MAX_LINE:
                line = line[:MAX_LINE]
            for p, rx in patterns:
                if len(out[p]) < MAX_EVIDENCE and rx.search(line):
                    out[p].append((rel, i, line.strip()[:160]))
    return out


def evaluate_claim(claim, files, cache):
    """Return a result dict.  cache: dict rel -> (text, sha, size, status) shared between claims."""
    if claim["file"] == "*":
        cands = [f for f in files if f["ext"] in claim["ext"]][:MAX_FILES_PER_CLAIM]
    else:
        cands = [f for f in files if f["name"] == claim["file"]][:MAX_FILES_PER_CLAIM]
    res = {"id": claim["id"], "control": claim["control"], "file": claim["file"],
           "statement": claim["statement"], "verdict": None, "files_read": [], "evidence": [],
           "missing": [], "skipped": []}
    if not cands:
        res["verdict"] = "FILE_NOT_FOUND"
        return res
    texts = []
    for f in cands:
        if f["rel"] not in cache:
            cache[f["rel"]] = read_text(f["abs"])
        text, sha, size, status = cache[f["rel"]]
        if status == "OK":
            texts.append((f["rel"], text))
            res["files_read"].append({"path": f["rel"], "sha256": sha, "bytes": size})
        else:
            res["skipped"].append({"path": f["rel"], "why": status})
    if not texts:
        res["verdict"] = "FILE_NOT_FOUND"
        return res
    must = _hits(claim["must"], texts)
    mustnot = _hits(claim["mustnot"], texts)
    review = _hits(claim["review"], texts)
    for p, lst in mustnot.items():
        for rel, ln, line in lst:
            res["evidence"].append({"kind": "FORBIDDEN", "pattern": p, "path": rel, "line": ln, "text": line})
    for p, lst in review.items():
        for rel, ln, line in lst:
            res["evidence"].append({"kind": "REVIEW", "pattern": p, "path": rel, "line": ln, "text": line})
    for p, lst in must.items():
        if not lst:
            res["missing"].append(p)
        for rel, ln, line in lst:
            res["evidence"].append({"kind": "FOUND", "pattern": p, "path": rel, "line": ln, "text": line})
    if any(lst for lst in mustnot.values()):
        res["verdict"] = "FORBIDDEN_FOUND"
    elif res["missing"]:
        res["verdict"] = "PATTERN_NOT_FOUND"
    elif any(lst for lst in review.values()):
        res["verdict"] = "REVIEW_NEEDED"
    elif claim["must"]:
        res["verdict"] = "PATTERN_FOUND"
    else:
        res["verdict"] = "NO_REVIEW_HITS"
    return res


def run(repo, claims_path, root="taxdesk", include_tests=False):
    """Return (results, notes).  Raises ClaimError for input problems."""
    claims = load_claims(claims_path)
    src_root = os.path.join(repo, root)
    if not os.path.isdir(src_root):
        raise ClaimError("source folder %s not found under the repo path" % root)
    files, notes = index_tree(src_root, include_tests=include_tests)
    cache = {}
    results = [evaluate_claim(c, files, cache) for c in claims]
    return results, notes


GOOD = ("PATTERN_FOUND", "NO_REVIEW_HITS")


def exit_code(results):
    return 0 if all(r["verdict"] in GOOD for r in results) else 1


def render(results, notes):
    lines = []
    for r in results:
        lines.append("%s  %s  %s  %s" % (r["id"], r["control"], r["file"], r["verdict"]))
        lines.append("    claim: %s" % r["statement"])
        for e in r["evidence"]:
            lines.append("    %-9s %s:%d: %s" % (e["kind"], e["path"], e["line"], e["text"]))
        for p in r["missing"]:
            lines.append("    MISSING   pattern not found: %s" % p)
        for s in r["skipped"]:
            lines.append("    SKIPPED   %s (%s)" % (s["path"], s["why"]))
    seen = {}
    for r in results:
        for f in r["files_read"]:
            seen[f["path"]] = f
    lines.append("")
    lines.append("FILES READ (sha256, bytes, path relative to taxdesk/):")
    for p in sorted(seen):
        lines.append("  %s  %d  %s" % (seen[p]["sha256"], seen[p]["bytes"], p))
    for n in notes:
        lines.append("NOTE: %s" % n)
    counts = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    lines.append("SUMMARY: " + ", ".join("%s=%d" % (k, counts[k]) for k in sorted(counts)))
    lines.append("A match is a pointer to a line to read, not proof; a miss is not proof of absence.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only pattern evidence for claims.json")
    ap.add_argument("--repo", required=True, help="repo root (the folder that contains taxdesk/)")
    ap.add_argument("--root", default="taxdesk", help="source folder under the repo (default taxdesk)")
    ap.add_argument("--claims", default=None, help="claims.json (default: next to this tool's docs folder)")
    ap.add_argument("--include-tests", action="store_true", help="also read test and fixture folders")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    claims_path = args.claims
    if claims_path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        claims_path = os.path.join(os.path.dirname(here), "claims.json")
    try:
        results, notes = run(args.repo, claims_path, root=args.root, include_tests=args.include_tests)
    except ClaimError as exc:
        print("VS-E-INPUT %s" % exc)
        return 2
    if args.json:
        print(json.dumps({"tool": "verify_source_claims", "version": TOOL_VERSION,
                          "results": results, "notes": notes}, indent=2, sort_keys=True))
    else:
        print(render(results, notes))
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
