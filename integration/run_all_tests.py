"""Unified offline verification runner across the full repository (Python stdlib only)."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_TOP_DIRS = {"taxdesk", "legacy", "incoming-zips", ".git"}
EXCLUDED_ANY_DIRS = {"__pycache__", "node_modules", ".git", "data", "tmp", ".venv", "venv"}

# Directories holding test*.py that cannot pass inside the full monorepo because
# they assert an isolated single-developer drop-zip root layout. Reported honestly
# as SKIPPED_NOT_RUN (never counted as PASSED).
KNOWN_STANDALONE_SKIP_DIRS: dict[str, str] = {
    "app/tests": (
        "standalone DEV-06 drop-zip layout check asserts repo root == {'app', 'contrib'} "
        "(test_s1_hygiene.py:60); see integration/GAPS.md G-INT-06"
    ),
}

RAN_TESTS_RE = re.compile(r"^Ran (\d+) tests?\b", re.MULTILINE)


@dataclass(frozen=True)
class SuiteSpec:
    name: str
    cmd: list[str]
    cwd: str = "."
    kind: str = "command"
    requires: tuple[str, ...] = ()
    depends_on: str | None = None
    target_dir: str | None = None
    skip_reason: str | None = None


def discover_unittest_dirs(root: Path) -> list[str]:
    """Return sorted POSIX relative dirs containing test*.py outside excluded roots."""
    found: set[str] = set()
    root_resolved = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved, topdown=True, followlinks=False):
        cur = Path(dirpath)
        rel_cur = cur.relative_to(root_resolved)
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
        if depth == 0:
            continue
        if any(fn.startswith("test") and fn.endswith(".py") for fn in filenames):
            found.add(rel_cur.as_posix())
    return sorted(found)


def _display_name_for_unittest_dir(rel_dir: str) -> str:
    prefix = "rulepacks/_contracts/"
    if rel_dir.startswith(prefix):
        return "contract/" + rel_dir[len(prefix):]
    return rel_dir


def _discover_service_suites(root: Path) -> list[SuiteSpec]:
    services_dir = root / "services"
    if not services_dir.is_dir():
        return []
    specs: list[SuiteSpec] = []
    for entry in sorted(services_dir.iterdir()):
        if not entry.is_dir() or entry.is_symlink() or entry.name in EXCLUDED_ANY_DIRS:
            continue
        manifest = entry / "suite.json"
        name = f"services/{entry.name}"
        if not manifest.is_file():
            specs.append(
                SuiteSpec(
                    name=name,
                    cmd=[],
                    cwd=entry.relative_to(root).as_posix(),
                    kind="service",
                    skip_reason="missing suite.json",
                )
            )
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            specs.append(
                SuiteSpec(
                    name=name,
                    cmd=[sys.executable, "-I", "-B", "-c", f"raise SystemExit('invalid suite.json: {type(exc).__name__}')"],
                    cwd=".",
                    kind="service_invalid",
                )
            )
            continue
        if not isinstance(data, dict):
            specs.append(
                SuiteSpec(
                    name=name,
                    cmd=[sys.executable, "-I", "-B", "-c", "raise SystemExit('suite.json must be an object')"],
                    cwd=".",
                    kind="service_invalid",
                )
            )
            continue
        raw_cmd = data.get("command")
        raw_reqs = data.get("requires", [])
        raw_cwd = data.get("cwd", ".")
        if (
            not isinstance(raw_cmd, list)
            or not raw_cmd
            or not all(isinstance(part, str) and part for part in raw_cmd)
            or not isinstance(raw_reqs, list)
            or not all(isinstance(r, str) and r for r in raw_reqs)
            or not isinstance(raw_cwd, str)
            or raw_cwd.startswith("/")
            or "\\" in raw_cwd
            or ".." in raw_cwd.split("/")
        ):
            specs.append(
                SuiteSpec(
                    name=name,
                    cmd=[sys.executable, "-I", "-B", "-c", "raise SystemExit('invalid suite.json schema')"],
                    cwd=".",
                    kind="service_invalid",
                )
            )
            continue
        svc_rel = entry.relative_to(root).as_posix()
        cwd_rel = svc_rel if raw_cwd in ("", ".") else f"{svc_rel}/{raw_cwd}"
        specs.append(
            SuiteSpec(
                name=name,
                cmd=list(raw_cmd),
                cwd=cwd_rel,
                kind="service",
                requires=tuple(raw_reqs),
                target_dir=svc_rel,
            )
        )
    return specs


def _autoca_binary_path(root: Path) -> Path:
    exe = "tax_engine.exe" if os.name == "nt" else "tax_engine"
    return root / "autoca" / "cpp_engine" / exe


def build_suite_specs(root: Path = ROOT, *, python_exe: str = sys.executable) -> list[SuiteSpec]:
    """Build deterministic ordered list of all suites for root without importing packs."""
    root = root.resolve()
    specs: list[SuiteSpec] = []
    discovered = discover_unittest_dirs(root)

    contracts = [d for d in discovered if d.startswith("rulepacks/_contracts/")]
    rulepacks = [d for d in discovered if d.startswith("rulepacks/") and not d.startswith("rulepacks/_contracts/")]
    integration = [d for d in discovered if d.startswith("integration/")]
    others = [
        d for d in discovered
        if not d.startswith("rulepacks/") and not d.startswith("integration/") and d != "autoca/tests"
    ]

    ordered_dirs: list[str] = []
    if "integration/tests" in integration:
        ordered_dirs.append("integration/tests")
        integration.remove("integration/tests")
    ordered_dirs.extend(sorted(contracts))
    ordered_dirs.extend(sorted(rulepacks))
    ordered_dirs.extend(sorted(integration))
    ordered_dirs.extend(sorted(others))

    for rel_dir in ordered_dirs:
        if rel_dir in KNOWN_STANDALONE_SKIP_DIRS:
            specs.append(
                SuiteSpec(
                    name=rel_dir,
                    cmd=[],
                    kind="unittest",
                    target_dir=rel_dir,
                    skip_reason=KNOWN_STANDALONE_SKIP_DIRS[rel_dir],
                )
            )
            continue
        specs.append(
            SuiteSpec(
                name=_display_name_for_unittest_dir(rel_dir),
                cmd=[python_exe, "-I", "-B", "-m", "unittest", "discover", "-s", rel_dir, "-p", "test*.py"],
                kind="unittest",
                target_dir=rel_dir,
            )
        )

    web_tests_dir = root / "web" / "tests"
    if web_tests_dir.is_dir():
        mjs_files = sorted(web_tests_dir.glob("*.test.mjs"))
        if mjs_files:
            rel_mjs = [p.relative_to(root / "web").as_posix() for p in mjs_files]
            specs.append(
                SuiteSpec(
                    name="web/node_tests",
                    cmd=["node", "--test", *rel_mjs],
                    cwd="web",
                    kind="command",
                    requires=("node",),
                    target_dir="web/tests",
                )
            )
        web_mut = web_tests_dir / "check_mutations.py"
        if web_mut.is_file():
            specs.append(
                SuiteSpec(
                    name="web/check_mutations",
                    cmd=[python_exe, "-I", "-B", "web/tests/check_mutations.py"],
                    kind="command",
                    target_dir="web/tests",
                )
            )

    cpp_dir = root / "autoca" / "cpp_engine"
    cpp_build_name: str | None = None
    if (cpp_dir / "tax_engine.cpp").is_file():
        cpp_build_name = "autoca/cpp_build"
        has_make = shutil.which("make") is not None
        has_gxx = shutil.which("g++") is not None
        if has_make and has_gxx and (cpp_dir / "Makefile").is_file():
            build_cmd = ["make", "-C", "autoca/cpp_engine"]
            reqs: tuple[str, ...] = ("make", "g++")
        else:
            out_name = "tax_engine.exe" if os.name == "nt" else "tax_engine"
            build_cmd = [
                "g++",
                "-std=c++20",
                "-O3",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                "-fno-exceptions",
                "-o",
                out_name,
                "tax_engine.cpp",
            ]
            reqs = ("g++",)
        specs.append(
            SuiteSpec(
                name=cpp_build_name,
                cmd=build_cmd,
                cwd="." if build_cmd[0] == "make" else "autoca/cpp_engine",
                kind="build",
                requires=reqs,
                target_dir="autoca/cpp_engine",
            )
        )

    if "autoca/tests" in discovered:
        specs.append(
            SuiteSpec(
                name="autoca/tests",
                cmd=[python_exe, "-I", "-B", "-m", "unittest", "discover", "-s", "autoca/tests", "-p", "test*.py"],
                kind="unittest",
                depends_on=cpp_build_name,
                target_dir="autoca/tests",
            )
        )

    if (root / "autoca" / "make_manifest.py").is_file():
        specs.append(
            SuiteSpec(
                name="autoca/manifest",
                cmd=[python_exe, "-I", "-B", "autoca/make_manifest.py", "--check"],
                kind="command",
                target_dir="autoca",
            )
        )

    specs.extend(_discover_service_suites(root))
    return specs


def find_uncovered_test_dirs(
    root: Path = ROOT,
    specs: list[SuiteSpec] | None = None,
    known_skipped: dict[str, str] | None = None,
) -> list[str]:
    """Return any dir with test*.py not assigned to a suite or explicitly skipped."""
    suite_list = build_suite_specs(root) if specs is None else specs
    skip_map = KNOWN_STANDALONE_SKIP_DIRS if known_skipped is None else known_skipped
    covered = {s.target_dir for s in suite_list if s.target_dir}
    covered.update(skip_map.keys())
    return sorted(d for d in discover_unittest_dirs(root) if d not in covered)


def _missing_tool(reqs: tuple[str, ...]) -> str | None:
    for tool in reqs:
        if shutil.which(tool) is None:
            return tool
    return None


def run_suites(
    root: Path = ROOT,
    specs: list[SuiteSpec] | None = None,
    *,
    only: str | None = None,
) -> tuple[int, dict[str, object]]:
    """Execute suites as isolated subprocesses; SKIPPED_NOT_RUN never counts as PASS."""
    root = root.resolve()
    suite_list = build_suite_specs(root) if specs is None else specs
    if only:
        needle = only.lower()
        suite_list = [s for s in suite_list if needle in s.name.lower()]

    passed: list[str] = []
    failed: list[str] = []
    skipped: list[tuple[str, str]] = []
    statuses: dict[str, str] = {}
    t_start_ns = time.monotonic_ns()

    for spec in suite_list:
        if spec.skip_reason:
            print(f"=== SKIPPED_NOT_RUN {spec.name}: {spec.skip_reason} ===", flush=True)
            skipped.append((spec.name, spec.skip_reason))
            statuses[spec.name] = "SKIPPED_NOT_RUN"
            continue

        if spec.depends_on is not None:
            dep_status = statuses.get(spec.depends_on)
            if dep_status == "FAIL":
                reason = f"dependency {spec.depends_on} failed"
                print(f"=== SKIPPED_NOT_RUN {spec.name}: {reason} ===", flush=True)
                skipped.append((spec.name, reason))
                statuses[spec.name] = "SKIPPED_NOT_RUN"
                continue
            if dep_status == "SKIPPED_NOT_RUN" and not _autoca_binary_path(root).is_file():
                reason = f"dependency {spec.depends_on} skipped and binary missing"
                print(f"=== SKIPPED_NOT_RUN {spec.name}: {reason} ===", flush=True)
                skipped.append((spec.name, reason))
                statuses[spec.name] = "SKIPPED_NOT_RUN"
                continue

        missing = _missing_tool(spec.requires)
        if missing is not None:
            reason = f"missing required tool: {missing}"
            print(f"=== SKIPPED_NOT_RUN {spec.name}: {reason} ===", flush=True)
            skipped.append((spec.name, reason))
            statuses[spec.name] = "SKIPPED_NOT_RUN"
            continue

        print(f"=== RUN {spec.name} ===", flush=True)
        suite_t0_ns = time.monotonic_ns()
        res = subprocess.run(
            spec.cmd,
            cwd=str((root / spec.cwd).resolve()),
            capture_output=True,
            text=True,
            check=False,
        )
        suite_ms = (time.monotonic_ns() - suite_t0_ns) // 1_000_000
        if res.stdout:
            print(res.stdout, end="" if res.stdout.endswith("\n") else "\n", flush=True)
        if res.stderr:
            print(res.stderr, end="" if res.stderr.endswith("\n") else "\n", flush=True)

        ok = res.returncode == 0
        if ok and spec.kind == "unittest":
            err_matches = RAN_TESTS_RE.findall(res.stderr or "")
            out_matches = RAN_TESTS_RE.findall(res.stdout or "")
            matches = err_matches if err_matches else out_matches
            if not matches or int(matches[-1]) == 0:
                print(f"FAIL {spec.name}: exited 0 but did not execute any unittest cases", flush=True)
                ok = False
        if not ok:
            print(f"FAIL {spec.name}: exit={res.returncode} ({suite_ms} ms)", flush=True)
            failed.append(spec.name)
            statuses[spec.name] = "FAIL"
        else:
            passed.append(spec.name)
            statuses[spec.name] = "PASS"

    elapsed_ms = (time.monotonic_ns() - t_start_ns) // 1_000_000
    elapsed_sec = elapsed_ms / 1000  # not money
    run_total = len(passed) + len(failed)
    print(
        f"\nSUMMARY: {len(passed)}/{run_total} suites PASSED; "
        f"skipped_not_run={len(skipped)}; failed={failed}; elapsed={elapsed_sec:.1f}s",
        flush=True,
    )
    if skipped:
        for s_name, s_reason in skipped:
            print(f"  SKIPPED_NOT_RUN: {s_name} ({s_reason})", flush=True)

    summary: dict[str, object] = {
        "passed": passed,
        "failed": failed,
        "skipped_not_run": [{"name": n, "reason": r} for n, r in skipped],
        "run_total": run_total,
        "elapsed_ms": elapsed_ms,
    }
    return (0 if not failed else 1), summary


SUITES: list[tuple[str, list[str]]] = [(s.name, s.cmd) for s in build_suite_specs(ROOT)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Unified offline verification runner (stdlib only).")
    parser.add_argument("--root", default=str(ROOT), help="Repository root directory")
    parser.add_argument("--list", action="store_true", help="List discovered suites without running them")
    parser.add_argument("--only", default=None, help="Run only suites whose name contains this substring")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    specs = build_suite_specs(root)
    if args.list:
        for spec in specs:
            if spec.skip_reason:
                print(f"SKIPPED_NOT_RUN  {spec.name}  ({spec.skip_reason})")
            else:
                print(f"SUITE            {spec.name}")
        uncovered = find_uncovered_test_dirs(root, specs)
        if uncovered:
            print(f"UNCOVERED: {uncovered}", file=sys.stderr)
            return 1
        return 0

    uncovered = find_uncovered_test_dirs(root, specs)
    if uncovered:
        print(f"ERROR: uncovered test directories detected: {uncovered}", file=sys.stderr)
        return 1

    rc, _ = run_suites(root, specs, only=args.only)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
