"""Nightly runner for all check*mutations*.py scripts outside taxdesk/ and legacy/ (stdlib only)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_TOP_DIRS = {"taxdesk", "legacy", "incoming-zips", ".git"}
EXCLUDED_ANY_DIRS = {"__pycache__", "node_modules", ".git", "data", "tmp"}
MUTATION_NAME_RE = re.compile(r"^check[^/]*mutations[^/]*\.py$")

BASELINE_FAIL_RE = re.compile(
    r"^\s*(?:(?:ERROR:\s*)?BASELINE\s*[:\-]?\s*(?:FAILS?|FAILED|NOT\s+GREEN)|baseline\s+probes?\s+failed|baseline\s+failed)\b",
    re.IGNORECASE | re.MULTILINE,
)
STD_PLANTED_KILLED_RE = re.compile(
    r"mutants?\s+planted\s*:?\s*(\d+)\s*,\s*killed\s*:?\s*(\d+)",
    re.IGNORECASE,
)
DOC_DEFECTS_RE = re.compile(
    r"DOCUMENT\s+DEFECTS:\s*planted=(\d+)\s+caught=(\d+)\s+missed_or_invalid=(\d+)",
    re.IGNORECASE,
)
CODE_MUTANTS_RE = re.compile(
    r"CODE\s+MUTANTS:\s*planted=(\d+)\s+killed=(\d+)\s+survived=(\d+)\s+survived_equivalent=(\d+)\s+invalid=(\d+)",
    re.IGNORECASE,
)
REPORT_PLANTED_RE = re.compile(
    r"MUTATION\s+REPORT\s*\([^)]*\):\s*planted=(\d+),\s*killed=(\d+),\s*survivors=(\d+)",
    re.IGNORECASE,
)
SETOFF_RE = re.compile(
    r"MUTATION:\s*planted\s+(\d+),\s*killed\s+(\d+),\s*survivors:\s*(.+)",
    re.IGNORECASE,
)
SURVIVED_NUM_RE = re.compile(r"\bsurviv(?:ed|ors?)\s*[:=]?\s*(\d+)", re.IGNORECASE)
EQUIV_NUM_RE = re.compile(
    r"(?:documented\s+)?equivalent(?:\s+mutants?)?\s*[:=]\s*(\d+)|\b(\d+)\s+(?:documented\s+)?equivalent\b",
    re.IGNORECASE,
)
EQUIV_DOC_LINE_RE = re.compile(r"^EQUIVALENT\s*\(documented\):\s*\S+", re.MULTILINE)
EQUIV_LIST_LINE_RE = re.compile(r"EQUIVALENT\s+MUTANTS\s*\([^)]*\):\s*(\[[^\]]*\])", re.IGNORECASE)
INVALID_NUM_RE = re.compile(r"\binvalid\s*[:=]?\s*(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class MutationResult:
    script: str
    baseline: str
    planted: int | None
    killed: int | None
    equivalent: int
    survivors: int | None
    elapsed_ms: int
    returncode: int
    ok: bool
    note: str


def _is_excluded(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if not parts or parts[0] in EXCLUDED_TOP_DIRS:
        return True
    return any(p in EXCLUDED_ANY_DIRS for p in parts[:-1])


def discover_mutation_scripts(root: Path = ROOT) -> list[str]:
    """List check*mutations*.py scripts outside taxdesk/ and legacy/ via git ls-files (fallback: walk)."""
    root = root.resolve()
    candidates: list[str] = []
    if (root / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                rel = line.strip().replace("\\", "/")
                if not rel or _is_excluded(rel):
                    continue
                if MUTATION_NAME_RE.match(rel.rsplit("/", 1)[-1]):
                    candidates.append(rel)
            return sorted(set(candidates))

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(dirpath)
        rel_cur = cur.relative_to(root)
        depth = len(rel_cur.parts)
        kept: list[str] = []
        for dname in sorted(dirnames):
            if dname in EXCLUDED_ANY_DIRS:
                continue
            if depth == 0 and dname in EXCLUDED_TOP_DIRS:
                continue
            full_d = cur / dname
            if full_d.is_symlink():
                continue
            kept.append(dname)
        dirnames[:] = kept
        for fname in sorted(filenames):
            if MUTATION_NAME_RE.match(fname):
                rel = (rel_cur / fname).as_posix() if depth > 0 else fname
                if not _is_excluded(rel):
                    candidates.append(rel)
    return sorted(set(candidates))


def _parse_json_report(stdout: str) -> dict[str, object] | None:
    stripped = stdout.strip()
    if not stripped.startswith("{") or not stripped.endswith("}"):
        return None
    try:
        obj = json.loads(stripped)
    except ValueError:
        return None
    if isinstance(obj, dict) and "planted" in obj and "killed" in obj:
        return obj
    return None


def _parse_equivalent_count(text: str) -> int:
    total = 0
    doc_lines = EQUIV_DOC_LINE_RE.findall(text)
    if doc_lines:
        total += len(doc_lines)
    list_matches = EQUIV_LIST_LINE_RE.findall(text)
    for raw_list in list_matches:
        inner = raw_list.strip()[1:-1].strip()
        if inner:
            total += len([item for item in inner.split(",") if item.strip()])
    if total > 0:
        return total
    m = EQUIV_NUM_RE.search(text)
    if not m:
        return 0
    return int(m.group(1) or m.group(2))


def parse_mutation_output(
    script: str,
    stdout: str,
    stderr: str,
    returncode: int,
    elapsed_ms: int,
) -> MutationResult:
    """Parse H14 and repo-legacy mutation script output into a strict verdict."""
    combined = (stdout or "") + "\n" + (stderr or "")
    baseline_failed = BASELINE_FAIL_RE.search(combined) is not None
    baseline = "FAIL" if baseline_failed else "PASS"

    planted: int | None = None
    killed: int | None = None
    explicit_survivors: int | None = None
    invalid_count = 0
    equivalent = _parse_equivalent_count(combined)
    note = ""

    json_obj = _parse_json_report(stdout or "")
    if json_obj is not None:
        raw_p = json_obj.get("planted")
        raw_k = json_obj.get("killed")
        if isinstance(raw_p, int) and isinstance(raw_k, int):
            planted = raw_p
            killed = raw_k
        raw_surv = json_obj.get("survived")
        if isinstance(raw_surv, list):
            explicit_survivors = len(raw_surv)
        elif isinstance(raw_surv, int):
            explicit_survivors = raw_surv
        raw_eq = json_obj.get("documented_equivalent")
        if isinstance(raw_eq, int):
            equivalent = raw_eq
        elif isinstance(raw_eq, list):
            equivalent = len(raw_eq)
        raw_pe = json_obj.get("patch_errors")
        if isinstance(raw_pe, list):
            invalid_count = len(raw_pe)
    else:
        m_std = STD_PLANTED_KILLED_RE.search(combined)
        m_rep = REPORT_PLANTED_RE.search(combined)
        m_set = SETOFF_RE.search(combined)
        m_code = CODE_MUTANTS_RE.search(combined)
        m_doc = DOC_DEFECTS_RE.search(combined)
        if m_std:
            planted, killed = int(m_std.group(1)), int(m_std.group(2))
            m_sur = SURVIVED_NUM_RE.search(m_std.string[m_std.end():])
            if m_sur:
                explicit_survivors = int(m_sur.group(1))
            m_inv = INVALID_NUM_RE.search(m_std.string[m_std.end():])
            if m_inv:
                invalid_count = int(m_inv.group(1))
        elif m_rep:
            planted, killed, explicit_survivors = int(m_rep.group(1)), int(m_rep.group(2)), int(m_rep.group(3))
        elif m_set:
            planted, killed = int(m_set.group(1)), int(m_set.group(2))
            tail = m_set.group(3).strip().lower()
            if tail.startswith("none"):
                explicit_survivors = 0
            else:
                items = [x.strip() for x in tail.split(",") if x.strip()]
                explicit_survivors = len(items)
        elif m_code or m_doc:
            planted = (int(m_code.group(1)) if m_code else 0) + (int(m_doc.group(1)) if m_doc else 0)
            killed = (int(m_code.group(2)) if m_code else 0) + (int(m_doc.group(2)) if m_doc else 0)
            explicit_survivors = (int(m_code.group(3)) if m_code else 0) + (int(m_doc.group(3)) if m_doc else 0)
            equivalent = int(m_code.group(4)) if m_code else 0
            invalid_count = int(m_code.group(5)) if m_code else 0

    if planted is None or killed is None:
        if baseline_failed:
            note = "baseline failed"
        else:
            note = "missing planted/killed summary"
        return MutationResult(
            script=script,
            baseline="FAIL" if baseline_failed else "UNKNOWN",
            planted=None,
            killed=None,
            equivalent=equivalent,
            survivors=None,
            elapsed_ms=elapsed_ms,
            returncode=returncode,
            ok=False,
            note=note,
        )

    unexplained = max(0, planted - killed - equivalent)
    if explicit_survivors is not None and explicit_survivors > unexplained:
        # Respect explicit survivor count when a script reports more than math implies.
        unexplained = max(0, explicit_survivors - equivalent) if explicit_survivors > 0 and equivalent > 0 else explicit_survivors
    if invalid_count > 0:
        note = f"invalid={invalid_count}"
    elif baseline_failed:
        note = "baseline failed"
    elif unexplained > 0:
        note = f"{unexplained} unexplained survivor(s)"
    elif returncode != 0:
        note = f"exit={returncode}"

    ok = (
        returncode == 0
        and not baseline_failed
        and unexplained == 0
        and invalid_count == 0
    )
    return MutationResult(
        script=script,
        baseline=baseline,
        planted=planted,
        killed=killed,
        equivalent=equivalent,
        survivors=unexplained,
        elapsed_ms=elapsed_ms,
        returncode=returncode,
        ok=ok,
        note=note,
    )


def run_one_script(root: Path, rel_script: str, *, timeout_s: int = 300, python_exe: str = sys.executable) -> MutationResult:
    """Run one mutation script as an isolated subprocess."""
    cmd = [python_exe, "-I", "-B", rel_script]
    t0_ns = time.monotonic_ns()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        elapsed_ms = (time.monotonic_ns() - t0_ns) // 1_000_000
        return MutationResult(
            script=rel_script,
            baseline="UNKNOWN",
            planted=None,
            killed=None,
            equivalent=0,
            survivors=None,
            elapsed_ms=elapsed_ms,
            returncode=-1,
            ok=False,
            note=f"timeout after {timeout_s}s",
        )
    elapsed_ms = (time.monotonic_ns() - t0_ns) // 1_000_000
    return parse_mutation_output(rel_script, proc.stdout, proc.stderr, proc.returncode, elapsed_ms)


def format_table(results: list[MutationResult]) -> str:
    """Render deterministic ASCII summary table."""
    script_w = max([len("SCRIPT"), *(len(r.script) for r in results)])
    header = (
        f"{'SCRIPT':<{script_w}}  {'BASELINE':<8}  {'PLANTED':>7}  "
        f"{'KILLED':>6}  {'DOC_EQ':>6}  {'SURV':>4}  {'SECONDS':>7}  STATUS"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for r in results:
        p = "-" if r.planted is None else str(r.planted)
        k = "-" if r.killed is None else str(r.killed)
        s = "-" if r.survivors is None else str(r.survivors)
        sec = r.elapsed_ms / 1000  # not money
        status = "PASS" if r.ok else f"FAIL ({r.note or 'error'})"
        lines.append(
            f"{r.script:<{script_w}}  {r.baseline:<8}  {p:>7}  "
            f"{k:>6}  {r.equivalent:>6}  {s:>4}  {sec:>7.1f}  {status}"
        )
    lines.append(sep)
    passed = sum(1 for r in results if r.ok)
    tot_p = sum(r.planted or 0 for r in results)
    tot_k = sum(r.killed or 0 for r in results)
    tot_eq = sum(r.equivalent for r in results)
    tot_s = sum(r.survivors or 0 for r in results)
    tot_sec = sum(r.elapsed_ms for r in results) / 1000  # not money
    lines.append(
        f"SUMMARY: {passed}/{len(results)} scripts PASSED; "
        f"planted={tot_p} killed={tot_k} doc_eq={tot_eq} survivors={tot_s} elapsed={tot_sec:.1f}s"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all check*mutations*.py scripts (nightly CI).")
    parser.add_argument("--root", default=str(ROOT), help="Repository root directory")
    parser.add_argument("--list", action="store_true", dest="list_only", help="List discovered mutation scripts and exit")
    parser.add_argument("--only", action="append", default=[], help="Filter scripts by case-insensitive substring")
    parser.add_argument("--jobs", type=int, default=1, help="Parallel worker count (>= 1)")
    parser.add_argument("--timeout", type=int, default=300, help="Per-script timeout in seconds (>= 1)")
    parser.add_argument("--json", default=None, dest="json_out", help="Optional JSON report path")
    args = parser.parse_args(argv)

    if args.jobs < 1 or args.timeout < 1:
        print("error: --jobs and --timeout must be >= 1", file=sys.stderr)
        return 2

    root = Path(args.root).resolve()
    scripts = discover_mutation_scripts(root)
    if args.only:
        needles = [n.lower() for n in args.only]
        scripts = [s for s in scripts if any(n in s.lower() for n in needles)]

    if args.list_only:
        for rel in scripts:
            print(rel)
        return 0

    if not scripts:
        print("error: no mutation scripts matched", file=sys.stderr)
        return 2

    if args.jobs == 1:
        results = [run_one_script(root, rel, timeout_s=args.timeout) for rel in scripts]
    else:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(lambda rel: run_one_script(root, rel, timeout_s=args.timeout), scripts))

    print(format_table(results))

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scripts_total": len(results),
            "scripts_passed": sum(1 for r in results if r.ok),
            "results": [
                {
                    "script": r.script,
                    "baseline": r.baseline,
                    "planted": r.planted,
                    "killed": r.killed,
                    "equivalent": r.equivalent,
                    "survivors": r.survivors,
                    "elapsed_ms": r.elapsed_ms,
                    "returncode": r.returncode,
                    "ok": r.ok,
                    "note": r.note,
                }
                for r in results
            ],
        }
        out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")

    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
