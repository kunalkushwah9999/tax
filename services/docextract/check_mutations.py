"""Mutation checks for WP S01 docextract service (H14)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent

MUTANTS = [
    ("NOOP", "service.py", "def _sha256_hex(", "def _sha256_hex(", False),
    ("M01_AUTO_APPLY_TRUE", "service.py", "\"auto_applied_to_return\": False,", "\"auto_applied_to_return\": True,", True),
    ("M02_ALLOW_FAILED_VALIDATION", "service.py", "and f[\"validation_status\"] != \"FAILED_VALIDATION\":", "and True:", True),
    ("M03_DROP_SIZE_CHECK", "service.py", "if len(raw) > MAX_INPUT_BYTES:", "if False:", True),
    ("M04_DROP_CSV_FORMULA_FLAG", "service.py", "if isinstance(val, str) and val and (val[0] in (\"=\", \"+\", \"-\", \"@\", \"\\t\", \"\\r\") or val.lstrip()[:1] in (\"=\", \"+\", \"-\", \"@\")):", "if False:", True),
    ("M05_ENABLE_OCR_BY_DEFAULT", "service.py", "\"ocr_enabled\": False,", "\"ocr_enabled\": True,", True),
    ("M06_ALLOW_DUP_JSON_KEY", "service.py", "if k in obj:", "if False:", True),
]


def main() -> int:
    svc_file = SVC_DIR / "service.py"
    orig = svc_file.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(SVC_DIR / "test_service.py")], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on S01"
        planted = 0
        killed = 0
        for mid, _fn, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            svc_file.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            svc_file.write_text(orig, encoding="utf-8")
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
        svc_file.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
