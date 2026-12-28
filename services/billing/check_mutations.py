"""Mutation checks for WP C12 billing/fake gateway (HMAC, replay, transitions, GST bounds)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent

MUTANTS = [
    ("NOOP", "def _money(", "def _money(", False),
    ("M01_DROP_HMAC_CHECK", "if not hmac.compare_digest(expected, signature_hex):", "if False:", True),
    ("M02_DROP_REPLAY_CHECK", "if eid in self._seen_events:", "if False:", True),
    ("M03_ALLOW_REFUND_FROM_CREATED", 'if cur != "PAID":', "if False:", True),
    ("M04_DROP_GST_BOUND", 'gst_rate < Decimal("0") or gst_rate > Decimal("1")', "False", True),
    ("M05_FLIP_LIVE_PAYMENTS", "LIVE_PAYMENTS_ENABLED = False", "LIVE_PAYMENTS_ENABLED = True", True),
    ("M06_DROP_DICT_CHECK", "if not isinstance(evt, dict):", "if False:", True),
]


def main() -> int:
    target = SVC_DIR / "billing.py"
    orig = target.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(SVC_DIR / "test_billing.py")], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on billing"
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
