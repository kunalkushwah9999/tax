"""Mutation checks for autoca/backend/saas_billing.py (payments off, HMAC, replay, quotas, GST bounds)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET = REPO_ROOT / "autoca" / "backend" / "saas_billing.py"
TEST = REPO_ROOT / "autoca" / "tests" / "test_saas_billing.py"

MUTANTS = [
    ("NOOP", "def _m(val: Decimal)", "def _m(val: Decimal)", False),
    ("M01_FLIP_LIVE_PAYMENTS_TRUE", "\nLIVE_PAYMENTS_ENABLED = False\n", "\nLIVE_PAYMENTS_ENABLED = True\n", True),
    ("M02_DROP_HMAC_CHECK", "if not hmac.compare_digest(expected, signature_hex):", "if False:", True),
    ("M03_DROP_REPLAY_CHECK", "if eid in seen_events:", "if False:", True),
    ("M04_DROP_QUOTA_GATE", "allowed = current_usage < limit", "allowed = True", True),
    ("M05_DROP_FEATURE_GATE", 'allowed = feat in plan["features"]', "allowed = True", True),
    ("M06_DROP_GST_BOUNDS", 'gst_rate < ZERO or gst_rate > Decimal("1")', "False", True),
]


def main() -> int:
    orig = TARGET.read_text(encoding="utf-8")
    try:
        def _run() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", str(TEST)], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
            return r.returncode == 0

        assert _run(), "BASELINE_FAILED on saas_billing"
        planted = 0
        killed = 0
        for mid, old, new, must_kill in MUTANTS:
            assert old in orig, f"Missing anchor {mid}"
            TARGET.write_text(orig.replace(old, new, 1), encoding="utf-8")
            ok = _run()
            TARGET.write_text(orig, encoding="utf-8")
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
        TARGET.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
