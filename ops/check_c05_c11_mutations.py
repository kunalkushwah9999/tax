"""Mutation checks for C05 (audit anchor + restore drill) and C11 (deploy seal + rollback)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

OPS_DIR = Path(__file__).resolve().parent
REPO_ROOT = OPS_DIR.parent

MUTANTS = [
    ("NOOP", "deploy.py", "def check_python_version()", "def check_python_version()", False),
    ("M01_SEAL_BYPASS", "deploy.py", "if out != expected:", "if False:", True),
    ("M02_NO_ROLLBACK", "deploy.py", "if simulate_smoke_fail:", "if False:", True),
    ("M03_ANCHOR_FORCE_OK", "audit_anchor_push.py", "all_ok = False", "all_ok = True", True),
    ("M04_DRILL_SKIP_FK", "backup_restore_drill.py", "and int(ver_info.get(\"fk_errors\", 1)) == 0", "", True),
    ("M05_DRILL_FORCE_PASS", "backup_restore_drill.py", "if (integrity_ok and audit_ok) else \"FAIL\"", "if True else \"FAIL\"", True),
]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ops_mut_") as td:
        tmp = Path(td)
        # Copy only targeted scripts + tests into temp repo overlay by patching in-place with restore!
        # Wait: mutate in-place? No, safer to copy ops/ into a scratch repo view or mutate files directly in try/finally.
        # Here we copy OPS_DIR to tmp/ops and invoke tests via PYTHONPATH pointing at REPO_ROOT?
        # Wait: python -I ignores PYTHONPATH, so edit cleanly inside REPO_ROOT with atomic finally restore!
        targets = {m[1]: (OPS_DIR / m[1]).read_text(encoding="utf-8") for m in MUTANTS}
        try:
            def _run() -> bool:
                r = subprocess.run(
                    [sys.executable, "-I", "-B", str(OPS_DIR / "tests" / "test_ops_c05_c11.py")],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                return r.returncode == 0

            assert _run(), "BASELINE_FAILED on unmutated ops C05/C11"
            planted = 0
            killed = 0
            for mid, fname, old, new, must_kill in MUTANTS:
                fp = OPS_DIR / fname
                orig = targets[fname]
                assert old in orig, f"Anchor missing for {mid} in {fname}"
                fp.write_text(orig.replace(old, new, 1), encoding="utf-8")
                ok = _run()
                fp.write_text(orig, encoding="utf-8")
                if must_kill:
                    planted += 1
                    if not ok:
                        killed += 1
                        print(f"  KILLED   {mid}")
                    else:
                        print(f"  SURVIVED {mid}")
                        return 1
                else:
                    if not ok:
                        print(f"  BAD_NOOP {mid}")
                        return 1
                    print(f"  NOOP_OK  {mid}")
            print(f"mutants planted: {planted}, killed: {killed}")
            return 0
        finally:
            for fname, orig in targets.items():
                (OPS_DIR / fname).write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
