"""H14 mutation checker for WP A15 period_registry.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "period_registry.py"
TEST_FILE = "test_period_registry.py"

MUTANTS = [
    ("PR01_enable_ty2627_prematurely", '"enabled": False,', '"enabled": True,', "test_ty2627_strictly_blocked_pending_f01"),
    ("PR02_skip_act_mismatch", 'if str(period_obj["act"]).upper() != entry["act"]:', 'if False:', "test_act_period_mismatch_and_unknown_period"),
    ("PR03_fallback_unknown_to_fy2526", 'if entry is None:\n        raise PeriodResolutionError("UNSUPPORTED_PERIOD", f"Unsupported tax period: {key}")', 'if entry is None:\n        entry = PERIOD_REGISTRY["FY2025-26"]', "test_act_period_mismatch_and_unknown_period"),
    ("PR04_drop_ita2025_branch", 'if act == "ITA_2025" or period_obj.get("tax_year"):', 'if False:', "test_ty2627_strictly_blocked_pending_f01"),
]


def _run_probe(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True, text=True, timeout=30)


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        c_src = src.replace("ENGINE_DIR.parent.parent", f"Path({str(ENGINE_DIR.parent.parent)!r})")
        (work / TARGET).write_text(c_src, encoding="utf-8")
        (work / TEST_FILE).write_text((ENGINE_DIR / TEST_FILE).read_text(encoding="utf-8"), encoding="utf-8")
        if _run_probe(work).returncode != 0:
            print("BASELINE FAILED")
            return 1
        print("BASELINE: PASS")
        if _run_probe(work).returncode != 0:
            print("NOOP KILLED")
            return 1
        print("NOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in c_src, f"Anchor missing for {mid}"
            (work / TARGET).write_text(c_src.replace(old, new, 1), encoding="utf-8")
            if _run_probe(work).returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
