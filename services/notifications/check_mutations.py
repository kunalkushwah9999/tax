"""Mutation checks for WP C03 notifications/mailer (anti-phishing, backup codes, masking)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent

MUTANTS = [
    ("NOOP", "class SentMessage:", "class SentMessage:", False),
    ("M01_DROP_ANTI_PHISHING_EN", 'footer = ANTI_PHISHING_HI if lang == "hi" else ANTI_PHISHING_EN', 'footer = ""', True),
    ("M02_ALLOW_BACKUP_REUSE", "return True, stored_hashes[:idx] + stored_hashes[idx + 1:]", "return True, list(stored_hashes)", True),
    ("M03_DROP_COUNT_BOUND", "count < 1 or count > 20", "False", True),
    ("M04_LEAK_RAW_EMAIL", 'masked = (local[:1] + "***@" + dom) if (sep and dom) else "***"', "masked = to_email", True),
    ("M05_ALLOW_EMPTY_CODE", "if not isinstance(code, str) or not code.strip():", "if False:", True),
]


def main() -> int:
    target = SVC_DIR / "mailer.py"
    orig = target.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(SVC_DIR / "test_mailer.py")], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on mailer"
        planted = 0
        killed = 0
        for mid, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            target.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            target.write_text(orig, encoding="utf-8")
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
        target.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
