"""H14-compliant mutation checker for integration/dependency_tools (WP E07)."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TOOLS_DIR = Path(__file__).resolve().parent
INT_DIR = TOOLS_DIR.parent
REPO_ROOT = INT_DIR.parent

MUTANTS: list[tuple[str, str, str, str]] = [
    ("DEP01_banned_skip", "check_deps.py", "if pl in banned:", "if False:"),
    ("DEP02_unlisted_skip", "check_deps.py", "if pl not in allowed:", "if False:"),
    ("DEP03_hash_skip", "check_deps.py", "if require_hashes and not HASH_RE.search(tail):", "if False:"),
    ("DEP04_license_skip", "check_deps.py", 'if str(meta.get("license")) not in allowed_lic:', "if False:"),
    ("DEP05_drift_skip", "check_deps.py", "if man_deps != lock_deps:", "if False:"),
]
FIRST_FAIL_RE = re.compile(r"^(?:FAIL|ERROR): (\S+)", re.MULTILINE)


def _run(root: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(root / "integration" / "dependency_tools" / "test_dependency_tools.py"), "-v"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=30,
    )
    return proc.returncode == 0, (proc.stderr or "") + "\n" + (proc.stdout or "")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        (base / "integration").mkdir(parents=True)
        for nm in ("docs", "rulepacks"):
            (base / nm).symlink_to(REPO_ROOT / nm)
        for p in INT_DIR.iterdir():
            if p.name == "dependency_tools":
                continue
            (base / "integration" / p.name).symlink_to(p)
        shutil.copytree(TOOLS_DIR, base / "integration" / "dependency_tools")

        ok_b, out_b = _run(base)
        if not ok_b:
            print("BASELINE FAILED:\n" + out_b, file=sys.stderr)
            return 2
        print("BASELINE: PASS")
        cp = base / "integration" / "dependency_tools" / "check_deps.py"
        orig_c = cp.read_text(encoding="utf-8")
        cp.write_text(orig_c + "\n# noop\n", encoding="utf-8")
        ok_n, _ = _run(base)
        cp.write_text(orig_c, encoding="utf-8")
        if not ok_n:
            print("NOOP FAILED", file=sys.stderr)
            return 2
        print("NOOP: SURVIVED (expected)")

        killed = 0
        for mid, rel, tgt, repl in MUTANTS:
            fp = base / "integration" / "dependency_tools" / rel
            orig = fp.read_text(encoding="utf-8")
            if tgt not in orig:
                print(f"PATCH_ERROR {mid}")
                continue
            fp.write_text(orig.replace(tgt, repl, 1), encoding="utf-8")
            try:
                ok, out = _run(base)
                if ok:
                    print(f"SURVIVED {mid}")
                else:
                    killed += 1
                    m = FIRST_FAIL_RE.search(out)
                    print(f"KILLED {mid} by {m.group(1) if m else 'exit_nonzero'}")
            finally:
                fp.write_text(orig, encoding="utf-8")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
