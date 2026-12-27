"""Local pre-push gate for DEV-11 (std lib only): clean git, seal, namespace, manifests, scan_repo, tests."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TAXDESK_SEAL = "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8"
RE_HEX64 = re.compile(r"^[0-9a-f]{64}$")

RunnerFn = Callable[..., subprocess.CompletedProcess[str]]


def is_dev11_allowed_path(raw_path: str) -> bool:
    """Return True iff repo-relative POSIX path is within DEV-11 write boundaries."""
    if not isinstance(raw_path, str):
        return False
    rel = raw_path.strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if not rel or rel.startswith("/") or ".." in rel.split("/"):
        return False
    if rel == "rulepacks/_contracts/ICI_0_1" or rel.startswith("rulepacks/_contracts/ICI_0_1/"):
        return False
    if rel == "integration/contract_tests" or rel.startswith("integration/contract_tests/"):
        return False
    return (
        rel.startswith("rulepacks/_contracts/")
        or rel.startswith("rulepacks/ASSEMBLER_FY2526/")
        or rel.startswith("integration/")
        or rel.startswith("contrib/DEV-11/")
    )


def _run_cmd(
    cmd: list[str],
    cwd: Path,
    runner: RunnerFn = subprocess.run,
) -> subprocess.CompletedProcess[str]:
    return runner(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def check_git_clean(
    repo_root: Path,
    *,
    allow_dirty: bool = False,
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    proc = _run_cmd(["git", "status", "--porcelain"], repo_root, runner)
    if proc.returncode != 0:
        return False, f"git status failed (exit {proc.returncode}): {proc.stderr.strip()}"
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    if lines and not allow_dirty:
        sample = "; ".join(lines[:5])
        return False, f"working tree dirty ({len(lines)} entry/ies): {sample}"
    if lines and allow_dirty:
        return True, f"dirty allowed by flag ({len(lines)} entry/ies)"
    return True, "clean working tree"


def check_taxdesk_seal(
    repo_root: Path,
    *,
    expected_seal: str = EXPECTED_TAXDESK_SEAL,
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    proc = _run_cmd(["git", "rev-parse", "HEAD:taxdesk"], repo_root, runner)
    if proc.returncode != 0:
        return False, f"git rev-parse HEAD:taxdesk failed: {proc.stderr.strip()}"
    got = proc.stdout.strip()
    if got != expected_seal:
        return False, f"taxdesk seal mismatch: got {got!r}, expected {expected_seal!r}"
    return True, got


def check_dev11_namespace(
    repo_root: Path,
    *,
    base_ref: str = "origin/main",
    include_worktree: bool = False,
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    cmds: list[list[str]] = [["git", "diff", "--name-only", f"{base_ref}...HEAD"]]
    if include_worktree:
        cmds.extend(
            [
                ["git", "diff", "--cached", "--name-only"],
                ["git", "diff", "--name-only"],
                ["git", "ls-files", "--others", "--exclude-standard"],
            ]
        )
    changed: list[str] = []
    seen: set[str] = set()
    for idx, cmd in enumerate(cmds):
        proc = _run_cmd(cmd, repo_root, runner)
        if proc.returncode != 0:
            if idx == 0:
                return False, f"git diff against {base_ref} failed: {proc.stderr.strip()}"
            continue
        for raw in proc.stdout.splitlines():
            norm = raw.strip().replace("\\", "/")
            if norm and norm not in seen:
                seen.add(norm)
                changed.append(norm)
    bad = [p for p in changed if not is_dev11_allowed_path(p)]
    if bad:
        return False, f"out-of-namespace path(s) ({len(bad)}): {', '.join(bad[:5])}"
    return True, f"{len(changed)} path(s) inside DEV-11 boundaries"


def verify_manifest_fallback(target_dir: Path, repo_root: Path) -> tuple[bool, str]:
    """Verify MANIFEST.sha256 without local make_manifest.py (supports 1-space, 2-space, and repo-relative size formats)."""
    mpath = target_dir / "MANIFEST.sha256"
    if not mpath.is_file():
        return False, "missing MANIFEST.sha256"
    listed_rel_to_target: set[str] = set()
    checked = 0
    for lineno, line in enumerate(mpath.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        tokens = line.split()
        if len(tokens) == 2 and RE_HEX64.fullmatch(tokens[0]):
            digest, rel = tokens
            if rel.startswith("/") or "\\" in rel or ".." in rel.split("/"):
                return False, f"line {lineno}: invalid manifest path"
            fpath = (target_dir / rel).resolve()
            try:
                fpath.relative_to(target_dir.resolve())
            except ValueError:
                return False, f"line {lineno}: manifest path escapes target directory"
            expected_size = None
        elif len(tokens) == 3 and RE_HEX64.fullmatch(tokens[0]) and tokens[1].isascii() and tokens[1].isdigit():
            digest, size_str, repo_rel = tokens
            if repo_rel.startswith("/") or "\\" in repo_rel or ".." in repo_rel.split("/"):
                return False, f"line {lineno}: invalid manifest path"
            fpath = (repo_root / repo_rel).resolve()
            try:
                fpath.relative_to(repo_root.resolve())
            except ValueError:
                return False, f"line {lineno}: manifest path escapes repository root"
            expected_size = int(size_str)
        else:
            return False, f"line {lineno}: malformed manifest entry"

        if not fpath.is_file():
            return False, f"missing listed file: {line}"
        raw = fpath.read_bytes()
        if expected_size is not None and len(raw) != expected_size:
            return False, f"size mismatch: {line}"
        if hashlib.sha256(raw).hexdigest() != digest:
            return False, f"sha256 mismatch: {line}"
        checked += 1
        try:
            rel_t = fpath.relative_to(target_dir.resolve()).as_posix()
            listed_rel_to_target.add(rel_t)
        except ValueError:
            pass

    disk_files = {
        p.relative_to(target_dir).as_posix()
        for p in target_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name != "MANIFEST.sha256"
    }
    unlisted = sorted(disk_files - listed_rel_to_target)
    if unlisted:
        return False, f"unlisted disk file(s): {', '.join(unlisted[:5])}"
    return True, f"manifest verified ({checked} entry/ies)"


def check_all_manifests(
    repo_root: Path,
    *,
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    targets = sorted(
        list((repo_root / "rulepacks").rglob("MANIFEST.sha256")) + ([repo_root / "integration" / "MANIFEST.sha256"] if (repo_root / "integration" / "MANIFEST.sha256").is_file() else [])
    )
    if not targets:
        return False, "no MANIFEST.sha256 files discovered"

    failures: list[str] = []
    for mpath in targets:
        tdir = mpath.parent
        rel_dir = tdir.relative_to(repo_root).as_posix()
        local_mm = tdir / "make_manifest.py"
        if local_mm.is_file():
            cmd = [sys.executable, "-I", "-B", str(local_mm), "--check"]
            if rel_dir == "integration":
                cmd.append(str(tdir))
            proc = _run_cmd(cmd, repo_root, runner)
            if proc.returncode != 0:
                detail = (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr) else f"exit {proc.returncode}"
                failures.append(f"{rel_dir}: {detail}")
        else:
            ok_fb, msg_fb = verify_manifest_fallback(tdir, repo_root)
            if not ok_fb:
                failures.append(f"{rel_dir}: {msg_fb}")

    if failures:
        return False, f"{len(failures)}/{len(targets)} manifest(s) failed: " + "; ".join(failures[:5])
    return True, f"all {len(targets)} manifests OK"


def check_scan_repo(
    repo_root: Path,
    *,
    base_ref: str = "origin/main",
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    del base_ref
    proc = _run_cmd(
        [sys.executable, "-I", "-B", str(repo_root / "integration" / "scan_repo.py"), "--all"],
        repo_root,
        runner,
    )
    first = (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr) else f"exit {proc.returncode}"
    return proc.returncode == 0, first


def check_run_all_tests(
    repo_root: Path,
    *,
    runner: RunnerFn = subprocess.run,
) -> tuple[bool, str]:
    proc = _run_cmd(
        [sys.executable, "-I", "-B", str(repo_root / "integration" / "run_all_tests.py")],
        repo_root,
        runner,
    )
    lines = [ln.strip() for ln in (proc.stdout or proc.stderr).splitlines() if ln.strip()]
    summary = next((ln for ln in reversed(lines) if ln.startswith("SUMMARY:")), lines[-1] if lines else f"exit {proc.returncode}")
    return proc.returncode == 0, summary


def run_prepush(
    repo_root: Path = REPO_ROOT,
    *,
    base_ref: str = "origin/main",
    allow_dirty: bool = False,
    skip_tests: bool = False,
    runner: RunnerFn = subprocess.run,
) -> dict[str, Any]:
    """Run all Stage A pre-push gates and return structured PASS/FAIL report."""
    checks: list[dict[str, Any]] = []
    specs = [
        ("git_clean", lambda: check_git_clean(repo_root, allow_dirty=allow_dirty, runner=runner)),
        ("taxdesk_seal", lambda: check_taxdesk_seal(repo_root, runner=runner)),
        ("dev11_namespace", lambda: check_dev11_namespace(repo_root, base_ref=base_ref, include_worktree=allow_dirty, runner=runner)),
        ("manifests", lambda: check_all_manifests(repo_root, runner=runner)),
        ("scan_repo", lambda: check_scan_repo(repo_root, base_ref=base_ref, runner=runner)),
    ]
    if not skip_tests:
        specs.append(("run_all_tests", lambda: check_run_all_tests(repo_root, runner=runner)))

    for name, fn in specs:
        ok, detail = fn()
        checks.append({"check": name, "ok": ok, "detail": detail})

    overall = all(c["ok"] for c in checks)
    return {
        "schema_version": "prepush-v1",
        "status": "PASS" if overall else "FAIL",
        "overall_ok": overall,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEV-11 local pre-push gate.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root directory")
    parser.add_argument("--base", default="origin/main", help="Git base ref for namespace & scan_repo")
    parser.add_argument("--allow-dirty", action="store_true", help="Do not fail on uncommitted files (local test mode)")
    parser.add_argument("--skip-tests", action="store_true", help="Skip full run_all_tests invocation")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    rep = run_prepush(
        root,
        base_ref=args.base,
        allow_dirty=args.allow_dirty,
        skip_tests=args.skip_tests,
    )
    if args.as_json:
        print(json.dumps(rep, indent=2))
    else:
        for item in rep["checks"]:
            tag = "PASS" if item["ok"] else "FAIL"
            print(f"[{tag}] {item['check']}: {item['detail']}")
        print(f"PREPUSH: {rep['status']}")
    return 0 if rep["overall_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
