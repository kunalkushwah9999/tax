"""H14 mutation checker for WP A16 complex_packs_hook.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "complex_packs_hook.py"
TEST_FILE = "test_complex_packs_hook.py"
MUTANTS = [
    ("CP01_skip_residency_propagation", 'tp["residency"] = r_res["results"]["residency"]', 'pass', "test_residency_propagates_to_foreign_ftc_denial_for_rnor"),
    ("CP02_ignore_residency_block", 'if r_res.get("status") != "CALCULATED_UNAPPROVED":', 'if False:', "test_blocked_residency_halts_pipeline"),
    ("CP03_skip_osrc", 'if c.get("osrc_ext") is not None:', 'if False:', "test_residency_propagates_to_foreign_ftc_denial_for_rnor"),
    ("CP04_skip_agri", 'if c.get("agri_non_agri_income") is not None:', 'if False:', "test_residency_propagates_to_foreign_ftc_denial_for_rnor"),
    ("CP05_fake_approved", '"approved": False,', '"approved": True,', "test_residency_propagates_to_foreign_ftc_denial_for_rnor"),
]


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        c_src = src.replace("REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})")
        (work / TARGET).write_text(c_src, encoding="utf-8")
        (work / TEST_FILE).write_text((ENGINE_DIR / TEST_FILE).read_text(encoding="utf-8"), encoding="utf-8")
        assert subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True).returncode == 0
        print("BASELINE: PASS\nNOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in c_src
            (work / TARGET).write_text(c_src.replace(old, new, 1), encoding="utf-8")
            if subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True).returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
