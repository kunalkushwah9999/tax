#!/usr/bin/env python3
"""check_mutations.py - plants deliberate defects and shows whether the checks catch them.

    python3 -I docs/security/tests/check_mutations.py              (everything)
    python3 -I docs/security/tests/check_mutations.py --docs       (document defects only, seconds)
    python3 -I docs/security/tests/check_mutations.py --code       (tool mutants only)
    python3 -I docs/security/tests/check_mutations.py --code --slice 1/3   (one third of the mutants)

PART A (code mutants): each mutant changes ONE thing in a copy of a tool (an off-by-one, an
inverted test, a dropped check, a loosened limit) and runs the matching tests against the copy
(TM_TOOLS_DIR).  A mutant is KILLED when those tests fail.  A SURVIVOR is printed with its reason;
a survivor marked "equivalent" changes nothing anyone could observe.
PART B (document defects): each defect is planted in the REAL THREAT_MODEL.md (or claims.json)
and the real checker must report the expected code.

Exit code 0 only if there are no survivors outside the declared-equivalent list and no invalid mutants.
Standard library only.  Nothing in the repo is modified: all work happens in temporary folders.
"""

import copy
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SEC = os.path.dirname(HERE)
TOOLS = os.path.join(SEC, "tools")
RUN_ALL = os.path.join(HERE, "run_all.py")
DOC = os.path.join(SEC, "THREAT_MODEL.md")
CLAIMS = os.path.join(SEC, "claims.json")

C = "check_threat_model.py"
V = "verify_source_claims.py"
K = "make_manifest.py"
TARGETS = {
    C: ["test_checker.py"],
    V: ["test_verifier.py"],
    K: ["test_repo.py:ManifestTool"],
}

MUTANTS = []


def M(tool, desc, old, new, nth=None, eq=None):
    MUTANTS.append({"id": "M%03d" % (len(MUTANTS) + 1), "tool": tool, "desc": desc, "old": old,
                    "new": new, "nth": nth, "eq": eq})


# ----------------------------------------------------------------------- check_threat_model.py
M(C, "band CRITICAL starts at 21", "if 20 <= score <= 25:", "if 21 <= score <= 25:")
M(C, "band HIGH starts at 16", "if 15 <= score <= 19:", "if 16 <= score <= 19:")
M(C, "band MEDIUM starts at 11", "if 10 <= score <= 14:", "if 11 <= score <= 14:")
M(C, "score 1 has no band", "if 1 <= score <= 9:", "if 2 <= score <= 9:")
M(C, "score is L plus I", "return likelihood * impact", "return likelihood + impact")
M(C, "leading zeros accepted", '_INT_RE = re.compile(r"(0|[1-9][0-9]{0,8})")', '_INT_RE = re.compile(r"([0-9]{1,9})")')
M(C, "ten-digit numbers accepted", '_INT_RE = re.compile(r"(0|[1-9][0-9]{0,8})")', '_INT_RE = re.compile(r"(0|[1-9][0-9]{0,9})")')
M(C, "range check off by one at the top", "if v < lo or v > hi:", "if v < lo or v >= hi:")
M(C, "range check off by one at the bottom", "if v < lo or v > hi:", "if v <= lo or v > hi:")
M(C, "type guard removed from parse_num", "if not isinstance(tok, str) or not _INT_RE.fullmatch(tok):", "if not _INT_RE.fullmatch(tok):")
M(C, "document size limit 10x", "MAX_BYTES = 2000000", "MAX_BYTES = 20000000")
M(C, "line count limit 10x", "MAX_LINES = 20000", "MAX_LINES = 200000")
M(C, "line length limit 10x", "MAX_LINE_CHARS = 20000", "MAX_LINE_CHARS = 200000")
M(C, "card limit 10x", "MAX_CARDS = 60", "MAX_CARDS = 600")
M(C, "size check off by one (bytes)", "if len(data) > MAX_BYTES:", "if len(data) >= MAX_BYTES:")
M(C, "size check off by one (file)", "if size > MAX_BYTES:", "if size >= MAX_BYTES:")
M(C, "line count check off by one", "if len(lines) > MAX_LINES:", "if len(lines) >= MAX_LINES:")
M(C, "line length check off by one", "if len(s) > MAX_LINE_CHARS:", "if len(s) >= MAX_LINE_CHARS:")
M(C, "card count check off by one", "if len(raw_cards) > MAX_CARDS:", "if len(raw_cards) >= MAX_CARDS:")
M(C, "status check inverted", 'h["status"] != "DRAFT_UNAPPROVED"', 'h["status"] == "DRAFT_UNAPPROVED"')
M(C, "a true flag is accepted", 'elif got[name] != "false":', 'elif got[name] != "true":')
M(C, "score check inverted", "if score != score_of(likelihood, impact):", "if score == score_of(likelihood, impact):")
M(C, "band check inverted", 'if m["band"] != band_of(score):', 'if m["band"] == band_of(score):')
M(C, "ranking ignores impact order", "key = (-score, -impact, num)", "key = (-score, impact, num)")
M(C, "ranking reverses id order", "key = (-score, -impact, num)", "key = (-score, -impact, -num)")
M(C, "ranking comparison reversed", "if prev_key is not None and key < prev_key:", "if prev_key is not None and key > prev_key:")
M(C, "rank equals position check inverted", "if rank is not None and rank != pos:", "if rank is not None and rank == pos:")
M(C, "critical threats may wait", 'if score >= 20 and m["when"] != "P0":', 'if score > 20 and m["when"] != "P0":')
M(C, "high threats may wait", 'if score >= 15 and m["when"] not in ("P0", "P1"):', 'if score > 15 and m["when"] not in ("P0", "P1"):')
M(C, "residual equal to current is refused", "if rs is not None and score is not None and rs > score:", "if rs is not None and score is not None and rs >= score:")
M(C, "residual above current is accepted", "if rs is not None and score is not None and rs > score:", "if rs is not None and score is not None and rs > score + 100:")
M(C, "residual product check inverted", "if rs != score_of(rl, ri):", "if rs == score_of(rl, ri):")
M(C, "owner check inverted", 'and m["owner"] not in OWNERS:', 'and m["owner"] in OWNERS:')
M(C, "an unknown owner is allowed", 'OWNERS = ("DEV-06", "DEV-08", "DEV-09", "FOUNDER")', 'OWNERS = ("DEV-06", "DEV-07", "DEV-08", "DEV-09", "FOUNDER")')
M(C, "stride matrix check inverted", "if set(letters) != derived_stride.get(tid, set()):", "if set(letters) == derived_stride.get(tid, set()):")
M(C, "element matrix check inverted", "if set(el) != derived_elems.get(tid, set()):", "if set(el) == derived_elems.get(tid, set()):")
M(C, "card count check inverted", "if exp is not None and len(cards) != exp:", "if exp is not None and len(cards) == exp:")
M(C, "one mitigation is enough", 'if len(c["mitigations"]) < 2:', 'if len(c["mitigations"]) < 1:')
M(C, "cheap first step not required", 'if c["mitigations"] and not has_low:', 'if c["mitigations"] and has_low:')
M(C, "LOW cost not recognised", 'if cost == "LOW":', 'if cost == "MED":')
M(C, "orphan test check inverted", 'tid_ not in referenced_tests.get(info["threat"], set())', 'tid_ in referenced_tests.get(info["threat"], set())')
M(C, "test of another threat accepted", 'elif test_by_id[x]["threat"] != tid:', 'elif test_by_id[x]["threat"] == tid:')
M(C, "NOT_READ rows may claim EXISTS", 'if evidence == "NOT_READ" and status != "UNKNOWN":', 'if evidence == "NOT_READ" and status == "UNKNOWN":')
M(C, "SOURCE_READ allowed while not done", 'if evidence == "SOURCE_READ_5_5_0" and not src_done:', 'if evidence == "SOURCE_READ_5_5_0" and src_done:')
M(C, "test status policy inverted", 'elif policy == "ALL_NOT_WRITTEN" and status != "NOT_WRITTEN":', 'elif policy == "ALL_NOT_WRITTEN" and status == "NOT_WRITTEN":')
M(C, "watch list may outrank the top 20", "if ws is not None and min_score is not None and ws > min_score:", "if ws is not None and min_score is not None and ws < min_score:")
M(C, "last abuse case not required", "for a in REQUIRED_ABUSE:", "for a in REQUIRED_ABUSE[:8]:")
M(C, "only eight abuse cases defined", 'REQUIRED_ABUSE = tuple("AC-%02d" % n for n in range(1, 10))', 'REQUIRED_ABUSE = tuple("AC-%02d" % n for n in range(1, 9))')
M(C, "target label check inverted", "if not any(lab in line for lab in TARGET_LABELS):", "if any(lab in line for lab in TARGET_LABELS):")
M(C, "p95 no longer needs a label", 'TARGET_TRIGGERS = ("100,000", "1 lakh", "30 concurrent", "p95")', 'TARGET_TRIGGERS = ("100,000", "1 lakh", "30 concurrent")')
M(C, "CA-approved no longer caught", r'r"\bca[- ]approved\b"', r'r"\bca[- ]approvedx\b"')
M(C, "production-ready no longer caught", r'r"\bproduction[- ]ready\b"', r'r"\bproduction[- ]readyx\b"')
M(C, "supports N users no longer caught", r'\b(supports|handles)\s+', r'\b(supportsx|handles)\s+')
M(C, "PAN pattern broken", r"[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])", r"[A-Z]{5}[0-9]{4}[a-z](?![A-Za-z0-9])")
M(C, "12-digit pattern broken", r"[0-9]{12}(?![A-Za-z0-9])", r"[0-9]{13}(?![A-Za-z0-9])")
M(C, "loopback no longer allowed", 'if ip in ("127.0.0.1", "0.0.0.0"):', 'if ip in ("0.0.0.0",):')
M(C, "documentation range no longer allowed", 'if ip.startswith(("192.0.2.", "198.51.100.", "203.0.113.")):', 'if ip.startswith(("192.0.2.", "198.51.100.")):')
M(C, "extra cells in a row accepted", "if len(cells) != ncols:", "if len(cells) < ncols:")
M(C, "duplicate ids accepted", "if cells[0] in seen:", "if False:")
M(C, "empty cells accepted", 'if any(c == "" for c in cells):', "if False:")
M(C, "empty table accepted", "if not rows:", "if False:")
M(C, "matrix element without threats accepted", "if not any_threat:", "if False:")
M(C, "matrix element without a row accepted", "for eid in sorted(element_ids - matrix_elems):", "for eid in sorted(matrix_elems - element_ids):")
M(C, "unknown threat in the matrix accepted", "if t not in card_ids:", "if False:", nth=1)
M(C, "unknown threat in a control row accepted", "if t not in card_ids:", "if False:", nth=2)
M(C, "threat without a control accepted", "if t not in threats_with_control:", "if False:")
M(C, "claim to control back-reference not checked", 'elif x not in control_by_id[ctrl]["claims"]:', "elif False:")
M(C, "unknown claim id accepted", "if x not in cl_by_id:", "if False:")
M(C, "claims and wording lint dropped", "ctx.findings.extend(lint_claims(text))", "pass")
M(C, "personal-data scan dropped", 'ctx.findings.extend(scan_hygiene(text, "document"))', "pass")
M(C, "CRLF not normalised in the check", 'lines = text.replace("\\r\\n", "\\n").split("\\n")', 'lines = text.split("\\n")', nth=1)
M(C, "CRLF not normalised in the summary", 'lines = text.replace("\\r\\n", "\\n").split("\\n")', 'lines = text.split("\\n")', nth=2,
  eq="every parsing step strips trailing whitespace, so a CR left at the end of a line changes nothing in the generated summary")
M(C, "summary drift not detected", "if want is not None and have != want:", "if want is not None and have == want:")
M(C, "summary write drops the BEGIN marker", "new = lines[:b[0] + 1] + want + lines[e[0]:]", "new = lines[:b[0]] + want + lines[e[0]:]")
M(C, "exit code is always zero", "return 0 if not findings else 1", "return 0")
M(C, "a title with a pipe is accepted", 'if "|" in card["title"]:', "if False:")
M(C, "story minimum is 6 characters", 'if sum(len(x) for x in c["story"]) < 60:', 'if sum(len(x) for x in c["story"]) < 6:')
M(C, "residual text minimum is 1 character", 'if len(c["residual"]) < 10:', 'if len(c["residual"]) < 1:')
M(C, "test criterion minimum is 1 character", "if len(crit) < 15:", "if len(crit) < 1:")
M(C, "STRIDE order shortened", 'STRIDE_ORDER = "STRIDE"', 'STRIDE_ORDER = "STRID"')
M(C, "strict JSON accepts duplicate keys", "if k in d:\n            raise ValueError(\"duplicate key %r\" % k)", "if False:\n            raise ValueError(\"duplicate key %r\" % k)")

# ----------------------------------------------------------------------- verify_source_claims.py
M(V, "evidence cap 10x", "MAX_EVIDENCE = 5", "MAX_EVIDENCE = 50")
M(V, "line cut 10x", "MAX_LINE = 2000", "MAX_LINE = 20000")
M(V, "pattern length cap 10x", "MAX_PATTERN = 300", "MAX_PATTERN = 3000")
M(V, "claim count cap 10x", "MAX_CLAIMS = 200", "MAX_CLAIMS = 2000")
M(V, "nested-quantifier guard disabled", r'_NESTED_QUANT = re.compile(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)[+*{]")', '_NESTED_QUANT = re.compile(r"(?!x)x")')
M(V, "pattern length check off by one", "or len(pat) > MAX_PATTERN:", "or len(pat) >= MAX_PATTERN:")
M(V, "claim count check off by one", 'if len(obj["claims"]) > MAX_CLAIMS:', 'if len(obj["claims"]) >= MAX_CLAIMS:')
M(V, "claims file size check off by one", "if os.path.getsize(path) > MAX_CLAIMS_BYTES:", "if os.path.getsize(path) >= MAX_CLAIMS_BYTES:")
M(V, "dot-dot file name allowed", 'if fname in (".", ".."):', "if False:")
M(V, "slash allowed in file names", 'r"[A-Za-z0-9_.-]{1,80}"', 'r"[A-Za-z0-9_./-]{1,80}"')
M(V, "empty extension list allowed", " or not ext\n", "\n")
M(V, "claim without patterns allowed", "if not (must or mustnot or review):", "if False:")
M(V, "test folders skipped only on request", "if not include_tests and d.lower() in TEST_DIRS:", "if include_tests and d.lower() in TEST_DIRS:")
M(V, "node_modules is read", '"node_modules", ', "")
M(V, "symlinked file is indexed", 'notes.append("skipped symlink %s" % os.path.relpath(full, src_root))\n                continue', 'notes.append("skipped symlink %s" % os.path.relpath(full, src_root))')
M(V, "symlinked directory is kept in the walk", 'notes.append("skipped symlinked directory %s" % os.path.relpath(full, src_root))\n                continue', 'notes.append("skipped symlinked directory %s" % os.path.relpath(full, src_root))',
  eq="os.walk(followlinks=False) never enters a symlinked directory, so the explicit skip is a second line of defence with no visible effect")
M(V, "extension case ignored", "ext = os.path.splitext(fn)[1].lower()", "ext = os.path.splitext(fn)[1]")
M(V, "files not sorted by path", 'files.sort(key=lambda x: x["rel"])', "pass")
M(V, "symlink followed on a direct read", 'flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)', "flags = os.O_RDONLY")
M(V, "file size check off by one", "if len(data) > MAX_FILE_BYTES:", "if len(data) >= MAX_FILE_BYTES:")
M(V, "digest is sha1", "digest = hashlib.sha256(data).hexdigest()", "digest = hashlib.sha1(data).hexdigest()")
M(V, "binary sniff window of 4 bytes", 'if b"\\x00" in data[:4096]:', 'if b"\\x00" in data[:4]:')
M(V, "per-claim cap removed (wildcard)", 'cands = [f for f in files if f["ext"] in claim["ext"]][:MAX_FILES_PER_CLAIM]', 'cands = [f for f in files if f["ext"] in claim["ext"]]')
M(V, "per-claim cap removed (named file)", 'cands = [f for f in files if f["name"] == claim["file"]][:MAX_FILES_PER_CLAIM]', 'cands = [f for f in files if f["name"] == claim["file"]]')
M(V, "a missing pattern outranks a forbidden one",
  'if any(lst for lst in mustnot.values()):\n        res["verdict"] = "FORBIDDEN_FOUND"\n    elif res["missing"]:\n        res["verdict"] = "PATTERN_NOT_FOUND"',
  'if res["missing"]:\n        res["verdict"] = "PATTERN_NOT_FOUND"\n    elif any(lst for lst in mustnot.values()):\n        res["verdict"] = "FORBIDDEN_FOUND"')
M(V, "verdict names swapped for review-only claims", 'elif claim["must"]:', 'elif not claim["must"]:')
M(V, "exit code is always zero", 'return 0 if all(r["verdict"] in GOOD for r in results) else 1', "return 0")
M(V, "input errors exit with 1", 'print("VS-E-INPUT %s" % exc)\n        return 2', 'print("VS-E-INPUT %s" % exc)\n        return 1')

# ----------------------------------------------------------------------- make_manifest.py
M(K, "hash length 63", r'([0-9a-f]{64})', r'([0-9a-f]{63})')
M(K, "the manifest lists itself", "if rel == MANIFEST_REL:\n                    continue", "if False:\n                    continue")
M(K, "size mismatch ignored", "if got_size != size:", "if got_size == size:")
M(K, "hash mismatch ignored", "elif got_sha != sha:", "elif got_sha == sha:")
M(K, "unlisted files ignored", "if rel not in listed:", "if rel in listed:")
M(K, "dot-dot segments allowed", 'if any(p in ("", ".", "..") for p in parts):', 'if any(p in ("", ".") for p in parts):')
M(K, "absolute paths allowed", 'if not rel or rel.startswith("/") or', "if not rel or",
  eq="a leading slash produces an empty first path segment, which the dot-segment check already rejects, so the explicit test is a second line of defence")
M(K, "drive letters allowed", 'if re.match(r"^[A-Za-z]:", rel):', "if False:")
M(K, "symlinked files not reported", 'problems.append("symlink %s" % rel)\n                    continue', "pass")
M(K, "paths not sorted", "return sorted(rels), problems", "return rels, problems")
M(K, "repeated lines accepted", "if rel in out:", "if False:")
M(K, "line format changed", 'lines.append("%s  %d  %s" % (sha, size, rel))', 'lines.append("%s %d %s" % (sha, size, rel))')
M(K, "a symlink in place of a listed file passes", "if not os.path.isfile(full) or os.path.islink(full):", "if not os.path.isfile(full):",
  eq="collect() already reports every symlink under the DEV-07 folders, so verify() fails either way; the explicit test is a second line of defence")
M(K, "verify exit code is always zero", "return 0 if not problems else 1", "return 0")


# ======================================================================= runners

def _replace_nth(src, old, new, nth):
    idx = -1
    for _ in range(nth):
        idx = src.find(old, idx + 1)
        if idx < 0:
            return None
    return src[:idx] + new + src[idx + len(old):]


def _first_problem(out):
    for line in out.split("\n"):
        line = line.strip()
        if line.startswith("dev07_"):
            return line[:110]
    for line in out.split("\n"):
        if line.startswith("test_") and "failures=0 errors=0" not in line:
            return line.strip()[:110]
    return ""


def run_baselines():
    bad = []
    for tool, targets in TARGETS.items():
        r = subprocess.run([sys.executable, "-I", "-B", RUN_ALL] + targets, capture_output=True, text=True, timeout=280)
        if r.returncode != 0:
            bad.append((tool, r.stdout[-600:]))
    return bad


def run_mutant(m):
    with tempfile.TemporaryDirectory() as tmp:
        tools = os.path.join(tmp, "tools")
        shutil.copytree(TOOLS, tools, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(CLAIMS, os.path.join(tmp, "claims.json"))  # the verifier looks for it next to tools/
        path = os.path.join(tools, m["tool"])
        with open(path, encoding="utf-8") as f:
            src = f.read()
        count = src.count(m["old"])
        if count == 0:
            return "INVALID", "old text not found"
        if m["nth"] is None and count > 1:
            return "INVALID", "old text is ambiguous (%d matches)" % count
        mutated = _replace_nth(src, m["old"], m["new"], m["nth"] or 1)
        if mutated is None or mutated == src:
            return "INVALID", "the change did nothing"
        try:
            compile(mutated, m["tool"], "exec")
        except SyntaxError as exc:
            return "INVALID", "mutant does not compile (%s)" % exc.msg
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(mutated)
        env = dict(os.environ)
        env["TM_TOOLS_DIR"] = tools
        try:
            r = subprocess.run([sys.executable, "-I", "-B", RUN_ALL, "--failfast"] + TARGETS[m["tool"]],
                               env=env, capture_output=True, text=True, timeout=250)
        except subprocess.TimeoutExpired:
            return "KILLED", "timeout (the mutant hangs the tests)"
        if r.returncode != 0:
            return "KILLED", _first_problem(r.stdout)
        return "SURVIVED", ""


def part_a(args):
    sel = MUTANTS
    if args.ids:
        wanted = set(x.strip() for x in args.ids.split(","))
        sel = [m for m in sel if m["id"] in wanted]
    if args.tool:
        sel = [m for m in sel if m["tool"].startswith(args.tool)]
    if args.slice:
        i, n = [int(x) for x in args.slice.split("/")]
        sel = [m for k, m in enumerate(sel) if k % n == i - 1]
    killed = survived = invalid = equivalent = 0
    survivors = []
    t0 = time.time()
    for m in sel:
        status, detail = run_mutant(m)
        if status == "KILLED":
            killed += 1
        elif status == "INVALID":
            invalid += 1
        else:
            if m["eq"]:
                equivalent += 1
                status = "SURVIVED-EQUIVALENT"
            else:
                survived += 1
            survivors.append((m, status))
        print("%s %-19s %-24s %s %s" % (m["id"], status, m["tool"], m["desc"], ("[" + detail + "]") if detail else ""))
        sys.stdout.flush()
    print("CODE MUTANTS: planted=%d killed=%d survived=%d survived_equivalent=%d invalid=%d (%.0f s)" % (
        len(sel), killed, survived, equivalent, invalid, time.time() - t0))
    for m, status in survivors:
        why = m["eq"] or "no test noticed this change"
        print("  %s %s: %s -> %s" % (status, m["id"], m["desc"], why))
    return survived + invalid


# ----------------------------------------------------------------------- Part B: document defects

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def part_b():
    tool = _load("check_threat_model_for_defects", os.path.join(TOOLS, "check_threat_model.py"))
    dg = _load("docgen_for_defects", os.path.join(HERE, "docgen.py"))
    with open(DOC, encoding="utf-8") as f:
        text = f.read()
    claims, bad = tool.load_claims(CLAIMS)
    if bad is not None:
        print("cannot load claims: %s" % (bad,))
        return 1
    base_findings = tool.check_text(text, claims=claims)
    if base_findings:
        print("the real document is not clean: %s" % [str(x) for x in base_findings[:3]])
        return 1

    def toggle_stride(t, tid):
        cur = set(dg.get_meta(t, tid, "stride").split(","))
        letter = "S" if cur != {"S"} else "D"
        return dg.set_meta(t, tid, "stride", ",".join(x for x in "STRIDE" if x in (cur ^ {letter})))

    def all_low_to_med(t, tid):
        for _ in range(12):
            try:
                t = dg.replace_in_card(t, tid, "[LOW]", "[MED]")
            except KeyError:
                break
        return t

    def blank_story(t, tid):
        lines = t.split("\n")
        s, e = dg._find_card(lines, tid)
        for i in range(s, e):
            if lines[i].startswith("> "):
                lines[i] = "> x"
                break
        return "\n".join(lines)

    D = []

    def d(desc, fn, expect):
        D.append((desc, fn, expect))

    d("T01 score 20 changed to 21", lambda t: dg.set_meta(t, "T01", "score", "21"), "TM-SCORE")
    d("T06 band HIGH changed to LOW", lambda t: dg.set_meta(t, "T06", "band", "LOW"), "TM-BAND")
    d("T05 likelihood set to 0", lambda t: dg.set_meta(t, "T05", "L", "0"), "TM-RANGE")
    d("T03 owner set to DEV-07", lambda t: dg.set_meta(t, "T03", "owner", "DEV-07"), "TM-OWNER")
    d("T02 when set to P2", lambda t: dg.set_meta(t, "T02", "when", "P2"), "TM-WHEN")
    d("T20 card deleted", lambda t: dg.delete_card(t, "T20"), "TM-COUNT")
    d("T02 and T03 swapped", lambda t: dg.swap_cards(t, "T02", "T03"), "TM-RANK")
    d("abuse case AC-05 row deleted", lambda t: dg.delete_row(t, "ABUSE", "AC-05"), "TM-ABUSE")
    d("matrix row E09 deleted", lambda t: dg.delete_row(t, "MATRIX", "E09"), "TM-MATRIX")
    d("T04 STRIDE letters changed", lambda t: toggle_stride(t, "T04"), "TM-STRIDE")
    d("T07 elements changed", lambda t: dg.set_meta(t, "T07", "elements", "E01"), "TM-ELEM")
    d("SEC-T01-01 marked PASSING", lambda t: dg.set_cell(t, "TESTS", "SEC-T01-01", 6, "PASSING"), "TM-TEST-STATUS")
    d("SEC-T05-02 row deleted", lambda t: dg.delete_row(t, "TESTS", "SEC-T05-02"), "TM-TEST-REF")
    d("C13 claims SOURCE_READ_5_5_0", lambda t: dg.set_cell(t, "CONTROLS", "C13", 4, "SOURCE_READ_5_5_0"), "TM-HDR-SRC")
    d("C02 changed from UNKNOWN to EXISTS", lambda t: dg.set_cell(t, "CONTROLS", "C02", 3, "EXISTS"), "TM-EXISTS")
    d("T09 loses every LOW-cost step", lambda t: all_low_to_med(t, "T09"), "TM-MIT")
    d("header flag approved=true", lambda t: t.replace("approved=false", "approved=true", 1), "TM-HDR-FLAG")
    d("header status APPROVED", lambda t: dg.replace_line(t, "status: DRAFT_UNAPPROVED", "status: APPROVED"), "TM-HDR-STATUS")
    d("'100% accurate' added", lambda t: t + "\nWe are 100% accurate.\n", "TM-LINT-CLAIM")
    d("unlabelled capacity line added", lambda t: t + "\nCapacity is 30 concurrent sessions.\n", "TM-LINT-TARGET")
    d("PAN-like text added", lambda t: t + "\nExample " + "ABCDE" + "1234F" + "\n", "TM-LINT-PII")
    d("summary residual edited", lambda t: t.replace("| 4 | 5 | 20 | CRITICAL | 10 | DEV-06 | P0 |", "| 4 | 5 | 20 | CRITICAL | 12 | DEV-06 | P0 |", 1), "TM-SUMMARY")
    d("T20 residual above current",
      lambda t: dg.set_meta(dg.set_meta(dg.set_meta(t, "T20", "residual_L", "5"), "T20", "residual_I", "5"), "T20", "residual_score", "25"),
      "TM-RESID")
    d("T03 card duplicated", lambda t: dg.duplicate_card(t, "T03"), "TM-ID")
    d("T08 abuse case removed from its card", lambda t: dg.set_meta(t, "T08", "abuse", "none"), "TM-ABUSE")
    d("T11 with-owner DEV-01", lambda t: dg.set_meta(t, "T11", "with", "DEV-01"), "TM-OWNER")
    d("level L10 row removed", lambda t: dg.delete_row(t, "LEVELS", "L10"), "TM-LEVEL")
    d("T15 loses a test reference", lambda t: dg.replace_in_card(t, "T15", " (tests: SEC-T15-05)", ""), "TM-MIT")
    d("W03 score raised to 12", lambda t: dg.set_cell(dg.set_cell(dg.set_cell(t, "WATCH", "W03", 2, "4"), "WATCH", "W03", 3, "3"), "WATCH", "W03", 4, "12"), "TM-WATCH")
    d("element E16 row removed", lambda t: dg.delete_row(t, "ELEMENTS", "E16"), "TM-ELEM")
    d("T12 story blanked", lambda t: blank_story(t, "T12"), "TM-STORY")
    d("expected_threats raised to 21", lambda t: dg.replace_line(t, "expected_threats:", "expected_threats: 21"), "TM-COUNT")
    d("T10 unknown field added", lambda t: dg.add_meta(t, "T10", "extra=1"), "TM-FIELD-UNKNOWN")
    d("T14 OWASP reference malformed", lambda t: dg.set_meta(t, "T14", "owasp", "API2:2019"), "TM-OWASP")
    d("SEC-T16-01 kind unknown", lambda t: dg.set_cell(t, "TESTS", "SEC-T16-01", 2, "MAGIC"), "TM-TEST-KIND")
    d("C25 loses its test ids", lambda t: dg.set_cell(t, "CONTROLS", "C25", 7, "-"), "TM-CTRL")
    d("'production-ready' added", lambda t: t + "\nThe server is production-ready.\n", "TM-LINT-CLAIM")
    d("e-mail address added", lambda t: t + "\nwrite to someone" + "@realdomain.in\n", "TM-LINT-PII")
    d("T01 mitigation names a test of T02", lambda t: dg.replace_in_card(t, "T01", "(tests: SEC-T01-02)", "(tests: SEC-T02-01)"), "TM-TEST-REF")
    d("T06 stride made empty", lambda t: dg.set_meta(t, "T06", "stride", ""), "TM-STRIDE")
    d("abuse table maps AC-02 to T01", lambda t: dg.set_cell(t, "ABUSE", "AC-02", 2, "T01"), "TM-ABUSE")
    d("asset A15 removed", lambda t: dg.delete_row(t, "ASSETS", "A15"), "TM-ASSET")
    d("control C28 points at a missing threat", lambda t: dg.set_cell(t, "CONTROLS", "C28", 6, "T88"), "TM-CTRL")

    caught = 0
    survivors = []
    for desc, fn, expect in D:
        try:
            changed = fn(text)
        except KeyError as exc:
            survivors.append((desc, "the defect could not be planted (%s)" % exc))
            print("INVALID  %s" % desc)
            continue
        if changed == text:
            survivors.append((desc, "the defect changed nothing"))
            print("INVALID  %s" % desc)
            continue
        codes = set(f.code for f in tool.check_text(changed, claims=claims))
        if expect in codes and "TM-INTERNAL" not in codes:
            caught += 1
            print("CAUGHT   %-9s %s" % (expect, desc))
        else:
            survivors.append((desc, "expected %s, got %s" % (expect, sorted(codes))))
            print("MISSED   %-9s %s" % (expect, desc))

    # defects in claims.json
    def drop_claim(c, cid):
        c = copy.deepcopy(c)
        c["claims"] = [x for x in c["claims"] if x["id"] != cid]
        return c

    def retarget(c, cid, ctrl):
        c = copy.deepcopy(c)
        for x in c["claims"]:
            if x["id"] == cid:
                x["control"] = ctrl
        return c

    def add_orphan(c):
        c = copy.deepcopy(c)
        c["claims"].append({"id": "CL-99", "control": "C99"})
        return c

    cd = [("claims.json loses CL-05", lambda c: drop_claim(c, "CL-05")),
          ("claims.json: CL-03 points at C05", lambda c: retarget(c, "CL-03", "C05")),
          ("claims.json gains a claim for a missing control", add_orphan)]
    for desc, fn in cd:
        codes = set(f.code for f in tool.check_text(text, claims=fn(claims)))
        if "TM-CLAIM" in codes:
            caught += 1
            print("CAUGHT   %-9s %s" % ("TM-CLAIM", desc))
        else:
            survivors.append((desc, "expected TM-CLAIM, got %s" % sorted(codes)))
            print("MISSED   %-9s %s" % ("TM-CLAIM", desc))

    total = len(D) + len(cd)
    print("DOCUMENT DEFECTS: planted=%d caught=%d missed_or_invalid=%d" % (total, caught, len(survivors)))
    for desc, why in survivors:
        print("  SURVIVED: %s (%s)" % (desc, why))
    return len(survivors)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Plant defects and check that the checks notice")
    ap.add_argument("--code", action="store_true", help="tool mutants only")
    ap.add_argument("--docs", action="store_true", help="document defects only")
    ap.add_argument("--tool", default=None, help="only mutants of this tool (prefix of the file name)")
    ap.add_argument("--slice", default=None, help="i/n: run every n-th mutant starting at i")
    ap.add_argument("--ids", default=None, help="comma list of mutant ids to run, for example M047,M050")
    ap.add_argument("--list", action="store_true", help="list the mutants and exit")
    ap.add_argument("--no-baseline", action="store_true", help="skip the unmutated baseline run")
    args = ap.parse_args(argv[1:])
    if args.list:
        for m in MUTANTS:
            print("%s %-24s %s" % (m["id"], m["tool"], m["desc"]))
        print("%d mutants" % len(MUTANTS))
        return 0
    do_code = args.code or not args.docs
    do_docs = args.docs or not args.code
    problems = 0
    if do_code:
        if not args.no_baseline:
            bad = run_baselines()
            if bad:
                for tool, tail in bad:
                    print("BASELINE FAILS for %s; mutation results would mean nothing:\n%s" % (tool, tail))
                return 2
            print("baseline: the unmutated tools pass their tests")
        problems += part_a(args)
    if do_docs:
        problems += part_b()
    print("RESULT: %s" % ("ALL CAUGHT" if problems == 0 else "%d survivors or invalid items" % problems))
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
