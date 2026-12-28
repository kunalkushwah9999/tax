"""H14 mutation checker for integration/run_all_tests.py and integration/run_all_mutations.py."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent

FAIL_LINE_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)

# (id, rel_file, old, new, desc)
MUTANTS: list[tuple[str, str, str, str, str]] = [
    ("SN01", "run_all_tests.py", "ok = res.returncode == 0", "ok = True", "ignore non-zero exit code"),
    ("SN02", "run_all_tests.py", "if not matches or int(matches[-1]) == 0:", "if False:", "allow zero-test unittest exit 0"),
    ("SN09", "run_all_tests.py", 'err_matches = RAN_TESTS_RE.findall(res.stderr or "")', "err_matches = []", "let nested stdout zero line override stderr unittest count"),
    ("SN03", "run_all_tests.py", "if missing is not None:", "if False:", "hide missing required toolchain"),
    ("SN04", "run_all_tests.py", "return sorted(d for d in discover_unittest_dirs(root) if d not in covered)", "return []", "disable uncovered test-dir detection"),
    ("SN05", "run_all_mutations.py", "baseline_failed = BASELINE_FAIL_RE.search(combined) is not None", "baseline_failed = False", "ignore baseline failure when exit is 0"),
    ("SN06", "run_all_mutations.py", "and unexplained == 0", "and True", "ignore unexplained surviving mutants"),
    ("SN07", "run_all_mutations.py", "if planted is None or killed is None:", "if False:", "pass unparsed mutation output"),
    ("SN08", "run_all_mutations.py", "doc_lines = EQUIV_DOC_LINE_RE.findall(text)", "doc_lines = []", "drop ASSEMBLER documented equivalent lines"),
]


def _run_probe(int_copy: Path) -> tuple[bool, list[str]]:
    cmd = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "unittest",
        "discover",
        "-s",
        str(int_copy / "tests"),
        "-p",
        "test_run_all_*.py",
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(int_copy.parent),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    failed_tests = FAIL_LINE_RE.findall(out)
    return proc.returncode == 0, failed_tests


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="sn_mut_") as td:
        tmp_root = Path(td)
        base_copy = tmp_root / "integration"
        shutil.copytree(INT_DIR, base_copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "MANIFEST.sha256"))

        # (a) Baseline MUST pass on unmutated source
        base_ok, base_fails = _run_probe(base_copy)
        if not base_ok:
            print(f"BASELINE FAILED in temp copy: {base_fails}")
            return 2

        sources = {
            rel: (base_copy / rel).read_text(encoding="utf-8")
            for rel in ("run_all_tests.py", "run_all_mutations.py")
        }

        # (b) No-op mutant MUST survive
        noop_ok, noop_fails = _run_probe(base_copy)
        if not noop_ok:
            print(f"NOOP MUTANT KILLED UNEXPECTEDLY: {noop_fails}")
            return 2
        print("NOOP: survived (expected)")

        # Verify anchors uniquely match
        for mid, rel, old, new, _ in MUTANTS:
            cnt = sources[rel].count(old)
            if cnt != 1 or old == new:
                print(f"INVALID ANCHOR: {mid} ({rel}: count={cnt})")
                return 2

        killed = 0
        survivors: list[str] = []
        for idx, (mid, rel, old, new, desc) in enumerate(MUTANTS):
            work_copy = tmp_root / f"m_{idx}" / "integration"
            shutil.copytree(base_copy, work_copy)
            target = work_copy / rel
            target.write_text(sources[rel].replace(old, new, 1), encoding="utf-8", newline="\n")
            ok, failed_tests = _run_probe(work_copy)
            if ok:
                survivors.append(f"{mid} ({desc})")
                print(f"SURVIVED {mid}: {desc}")
            else:
                killed += 1
                killer = ", ".join(failed_tests[:2]) if failed_tests else "nonzero-exit"
                print(f"KILLED   {mid}: {killer} ({desc})")

    print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
    if survivors:
        print(f"SURVIVORS: {survivors}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
