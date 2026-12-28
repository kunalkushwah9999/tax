"""Mutation tests for integration/prepush.py (>= 20 mutants)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import types

TESTS_DIR = Path(__file__).resolve().parent
INT_DIR = TESTS_DIR.parent
REPO_ROOT = INT_DIR.parent
SRC_PATH = INT_DIR / "prepush.py"

MUTANTS: list[tuple[str, str, str]] = [
    ("01_allow_ici_0_1", '    if rel == "rulepacks/_contracts/ICI_0_1" or rel.startswith("rulepacks/_contracts/ICI_0_1/"):\n        return False', '    if False:\n        return False'),
    ("02_allow_contract_tests", '    if rel == "integration/contract_tests" or rel.startswith("integration/contract_tests/"):\n        return False', '    if False:\n        return False'),
    ("03_allow_path_traversal", '    if not rel or rel.startswith("/") or ".." in rel.split("/"):\n        return False', '    if False:\n        return False'),
    ("04_allow_other_rulepacks", '        or rel.startswith("contrib/DEV-11/")', '        or rel.startswith("contrib/DEV-11/")\n        or rel.startswith("rulepacks/")'),
    ("05_allow_taxdesk_write", '        rel.startswith("rulepacks/_contracts/")', '        rel.startswith("rulepacks/_contracts/") or rel.startswith("taxdesk/")'),
    ("06_skip_git_clean_fail", '    if lines and not allow_dirty:\n        sample = "; ".join(lines[:5])\n        return False, f"working tree dirty ({len(lines)} entry/ies): {sample}"', '    if False and lines and not allow_dirty:\n        return False, ""'),
    ("07_ignore_git_status_error", '    if proc.returncode != 0:\n        return False, f"git status failed (exit {proc.returncode}): {proc.stderr.strip()}"', '    if False:\n        return False, ""'),
    ("08_skip_seal_mismatch", '    if got != expected_seal:\n        return False, f"taxdesk seal mismatch: got {got!r}, expected {expected_seal!r}"', '    if False:\n        return False, ""'),
    ("09_ignore_seal_cmd_error", '    if proc.returncode != 0:\n        return False, f"git rev-parse HEAD:taxdesk failed: {proc.stderr.strip()}"', '    if False:\n        return False, ""'),
    ("10_ignore_git_diff_error", '            if idx == 0:\n                return False, f"git diff against {base_ref} failed: {proc.stderr.strip()}"', '            if False:\n                return False, ""'),
    ("11_skip_namespace_fail", '    if bad:\n        return False, f"out-of-namespace path(s) ({len(bad)}): {\', \'.join(bad[:5])}"', '    if False and bad:\n        return False, ""'),
    ("12_skip_manifest_missing", '        if not fpath.is_file():\n            return False, f"missing listed file: {line}"', '        if False:\n            return False, ""'),
    ("13_skip_manifest_size", '        if expected_size is not None and len(raw) != expected_size:\n            return False, f"size mismatch: {line}"', '        if False:\n            return False, ""'),
    ("14_skip_manifest_sha256", '        if hashlib.sha256(raw).hexdigest() != digest:\n            return False, f"sha256 mismatch: {line}"', '        if False:\n            return False, ""'),
    ("15_skip_manifest_unlisted", '    if unlisted:\n        return False, f"unlisted disk file(s): {\', \'.join(unlisted[:5])}"', '    if False:\n        return False, ""'),
    ("16_skip_local_manifest_fail", '            if proc.returncode != 0:\n                detail = (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr) else f"exit {proc.returncode}"\n                failures.append(f"{rel_dir}: {detail}")', '            if False:\n                pass'),
    ("17_skip_fallback_fail", '            if not ok_fb:\n                failures.append(f"{rel_dir}: {msg_fb}")', '            if False:\n                pass'),
    ("18_ignore_scan_repo_exit", '    return proc.returncode == 0, first', '    return True, first'),
    ("19_ignore_tests_exit", '    return proc.returncode == 0, summary', '    return True, summary'),
    ("20_drop_tests_by_default", '    if not skip_tests:', '    if False:'),
    ("21_force_overall_true", '    overall = all(c["ok"] for c in checks)', '    overall = True'),
    ("22_flip_main_exit_code", '    return 0 if rep["overall_ok"] else 1', '    return 0'),
    ("23_drop_scan_all_flag", '        [sys.executable, "-I", "-B", str(repo_root / "integration" / "scan_repo.py"), "--all"],', '        [sys.executable, "-I", "-B", str(repo_root / "integration" / "scan_repo.py")],'),
]


def _mock_runner(ov: dict[str, tuple[int, str, str]] | None = None):
    m = ov or {}

    def _run(cmd: list[str], cwd: str = "", capture_output: bool = True, text: bool = True, check: bool = False):
        del cwd, capture_output, text, check
        j = " ".join(cmd)
        if "git status --porcelain" in j:
            rc, o, e = m.get("status", (0, "", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        if "git rev-parse HEAD:taxdesk" in j:
            rc, o, e = m.get("seal", (0, "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8\n", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        if "git diff --name-only" in j:
            rc, o, e = m.get("diff", (0, "integration/prepush.py\ncontrib/DEV-11/PROGRESS.md\n", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        if "make_manifest.py" in j:
            rc, o, e = m.get("manifest", (0, "manifest OK\n", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        if "scan_repo.py" in j:
            assert "--all" in cmd, f"scan_repo.py must be invoked with --all: {cmd}"
            rc, o, e = m.get("scan", (0, "scan_repo: CLEAN (0 findings)\n", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        if "run_all_tests.py" in j:
            rc, o, e = m.get("tests", (0, "SUMMARY: 16/16 suites PASSED; failed=[]\n", ""))
            return subprocess.CompletedProcess(cmd, rc, o, e)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    return _run


def _run_probe(mod: types.ModuleType) -> None:
    assert mod.is_dev11_allowed_path("integration/prepush.py")
    assert not mod.is_dev11_allowed_path("rulepacks/_contracts/ICI_0_1/spec.md")
    assert not mod.is_dev11_allowed_path("integration/contract_tests/x.py")
    assert not mod.is_dev11_allowed_path("rulepacks/HPOS_FY2526/reference_model.py")
    assert not mod.is_dev11_allowed_path("taxdesk/golden_cases_v0.json")
    assert not mod.is_dev11_allowed_path("integration/../escape.py")
    assert not mod.is_dev11_allowed_path("../escape.py")

    ok_r = mod.run_prepush(REPO_ROOT, runner=_mock_runner())
    assert ok_r["overall_ok"] is True and ok_r["status"] == "PASS" and len(ok_r["checks"]) == 6

    for key, ov in (
        ("git_clean", {"status": (0, " M integration/prepush.py\n", "")}),
        ("git_clean", {"status": (128, "", "not a git repo")}),
        ("taxdesk_seal", {"seal": (0, "1" * 40 + "\n", "")}),
        ("taxdesk_seal", {"seal": (128, "d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8\n", "bad rev")}),
        ("dev11_namespace", {"diff": (0, "web/src/main.js\n", "")}),
        ("dev11_namespace", {"diff": (128, "", "bad base")}),
        ("manifests", {"manifest": (1, "manifest FAIL\n", "")}),
        ("scan_repo", {"scan": (1, "scan_repo: 1 finding(s)\n", "")}),
        ("run_all_tests", {"tests": (1, "SUMMARY: 15/16 suites PASSED\n", "")}),
    ):
        bad_r = mod.run_prepush(REPO_ROOT, runner=_mock_runner(ov))
        assert not bad_r["overall_ok"] and bad_r["status"] == "FAIL", key
        assert not {c["check"]: c["ok"] for c in bad_r["checks"]}[key], key

    # Fallback manifest check tests (missing, size, sha256, unlisted)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tdir = root / "rulepacks" / "PACK_X"
        tdir.mkdir(parents=True)
        (tdir / "a.txt").write_bytes(b"hello")
        import hashlib
        dig = hashlib.sha256(b"hello").hexdigest()
        (tdir / "MANIFEST.sha256").write_text(f"{dig} 5 rulepacks/PACK_X/a.txt\n", encoding="utf-8")
        assert mod.verify_manifest_fallback(tdir, root)[0] is True

        # Unlisted file
        (tdir / "extra.txt").write_bytes(b"x")
        assert mod.verify_manifest_fallback(tdir, root)[0] is False
        (tdir / "extra.txt").unlink()

        # Hash mismatch (same size)
        (tdir / "a.txt").write_bytes(b"world")
        assert mod.verify_manifest_fallback(tdir, root)[0] is False

        # Size mismatch (same valid sha256 so only size check kills mutant 13)
        (tdir / "a.txt").write_bytes(b"hello")
        (tdir / "MANIFEST.sha256").write_text(f"{dig} 99 rulepacks/PACK_X/a.txt\n", encoding="utf-8")
        assert mod.verify_manifest_fallback(tdir, root)[0] is False

        # Missing file
        (tdir / "a.txt").unlink()
        assert mod.verify_manifest_fallback(tdir, root)[0] is False

        # Live check_all_manifests failing on broken fallback dir
        orig_rglob = Path.rglob
        assert not mod.check_all_manifests(root, runner=_mock_runner())[0]
        del orig_rglob

    # Main exit code check on failure (uses real temp dir with no .git/manifests so checks return FAIL cleanly)
    import contextlib, io
    with tempfile.TemporaryDirectory() as empty_td, contextlib.redirect_stdout(io.StringIO()):
        assert mod.main(["--root", empty_td, "--allow-dirty", "--skip-tests"]) == 1


def main() -> int:
    source = SRC_PATH.read_text(encoding="utf-8")
    base_mod = types.ModuleType("prepush_baseline")
    base_mod.__file__ = str(SRC_PATH)
    exec(compile(source, str(SRC_PATH), "exec"), base_mod.__dict__)
    _run_probe(base_mod)
    planted = len(MUTANTS)
    killed = 0
    survived: list[str] = []

    for name, old, new in MUTANTS:
        assert old in source, f"Mutant target missing in source: {name}"
        mutated = source.replace(old, new, 1)
        mod = types.ModuleType(f"prepush_mutant_{name}")
        mod.__file__ = str(SRC_PATH)
        try:
            exec(compile(mutated, str(SRC_PATH), "exec"), mod.__dict__)
            _run_probe(mod)
            survived.append(name)
        except BaseException:
            killed += 1

    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
