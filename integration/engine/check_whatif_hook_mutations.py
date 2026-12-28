"""H14 mutation checker for WP A13 whatif_hook.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "whatif_hook.py"
TEST_FILE = "test_whatif_hook.py"

MUTANTS = [
    ("WI01_disable_belated_guard", 'restricted = timeliness in ("BELATED", "UNKNOWN", "REVISED")', 'restricted = False', "test_belated_unknown_revised_suppress_regime_hint"),
    ("WI02_drop_unknown_guard", 'restricted = timeliness in ("BELATED", "UNKNOWN", "REVISED")', 'restricted = timeliness in ("BELATED", "REVISED")', "test_belated_unknown_revised_suppress_regime_hint"),
    ("WI03_keep_recommended_regime", 'r_copy["recommended_regime"] = None', 'pass', "test_belated_unknown_revised_suppress_regime_hint"),
    ("WI04_fake_ca_approved", '"independent_ca_approved": False,', '"independent_ca_approved": True,', "test_valid_fixture_on_time_runs_draft"),
]


def _run_probe(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True, text=True, timeout=60)


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        c_src = src.replace("REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})")
        t_src = (ENGINE_DIR / TEST_FILE).read_text(encoding="utf-8").replace("REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})")
        (work / TARGET).write_text(c_src, encoding="utf-8")
        (work / TEST_FILE).write_text(t_src, encoding="utf-8")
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
