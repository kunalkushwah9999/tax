"""H14 mutation checker for RESIDENCY_FY2526 (20 mutants)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACK_DIR = Path(__file__).resolve().parent

MUTANTS = [
    ("R01_182_gt_instead_ge", "res_by_182 = days_fy >= d182", "res_by_182 = days_fy > d182", "test_all_scenarios_match_expected"),
    ("R02_60_gt_instead_ge", "if days_fy >= d60:", "if days_fy > d60:", "test_all_scenarios_match_expected"),
    ("R03_365_gt_instead_ge", "if days_4y >= d365:", "if days_4y > d365:", "test_all_scenarios_match_expected"),
    ("R04_120_gt_instead_ge", "if days_fy >= d120 and days_4y >= d365:", "if days_fy > d120 and days_4y >= d365:", "test_all_scenarios_match_expected"),
    ("R05_120_inc_ge_instead_gt", "if ind_inc > inc_thr:", "if ind_inc >= inc_thr:", "test_all_scenarios_match_expected"),
    ("R06_rnor_nr_gt_instead_ge", "if nr_10 >= rnor_nr or days_7y <= rnor_7y:", "if nr_10 > rnor_nr or days_7y <= rnor_7y:", "test_all_scenarios_match_expected"),
    ("R07_rnor_7y_lt_instead_le", "if nr_10 >= rnor_nr or days_7y <= rnor_7y:", "if nr_10 >= rnor_nr or days_7y < rnor_7y:", "test_all_scenarios_match_expected"),
    ("R08_disable_deemed_6_1a", "deemed_6_1a = True", "deemed_6_1a = False", "test_all_scenarios_match_expected"),
    ("R09_flip_liable_abroad", "if liable_abroad is False:", "if liable_abroad is True:", "test_all_scenarios_match_expected"),
    ("R10_disable_leave_exception", "elif special_leave:", "elif False:", "test_all_scenarios_match_expected"),
    ("R11_disable_visit_120", "res_by_120 = True", "res_by_120 = False", "test_all_scenarios_match_expected"),
    ("R12_allow_unknown_keys", "if unknown:", "if False:", "test_rejects_unknown_keys_bad_period_and_floats"),
    ("R13_allow_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_rejects_unknown_keys_bad_period_and_floats"),
    ("R14_allow_bool_int", "if isinstance(val, bool) or not isinstance(val, int) or val < 0 or val > max_val:", "if not isinstance(val, int) or val < 0 or val > max_val:", "test_rejects_unknown_keys_bad_period_and_floats"),
    ("R15_skip_stay_missing", "if days_fy is None:", "if False:", "test_missing_facts_emit_needs_info_blocks"),
    ("R16_skip_citizen_missing", "if is_citizen is None:", "if False:", "test_missing_facts_emit_needs_info_blocks"),
    ("R17_skip_rnor_history_missing", "if nr_10 is None or days_7y is None:", "if False:", "test_missing_facts_emit_needs_info_blocks"),
    ("R18_skip_liable_missing", "if liable_abroad is None:", "if False:", "test_missing_facts_emit_needs_info_blocks"),
    ("R19_fake_approved_claim", '"approved": False,', '"approved": True,', "test_all_scenarios_match_expected"),
    ("R20_flip_deemed_to_ror", 'if deemed_6_1a or res_by_120:\n        status = "RNOR"', 'if deemed_6_1a or res_by_120:\n        status = "ROR"', "test_all_scenarios_match_expected"),
]


def _run(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / "test_pack.py")], capture_output=True, text=True, timeout=30)


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "RESIDENCY_FY2526"
        shutil.copytree(PACK_DIR, work, ignore=shutil.ignore_patterns("__pycache__"))
        if _run(work).returncode != 0:
            print("BASELINE FAILED")
            return 1
        print("BASELINE: PASS")
        if _run(work).returncode != 0:
            print("NOOP KILLED")
            return 1
        print("NOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in src, f"Anchor missing for {mid}"
            (work / "reference_model.py").write_text(src.replace(old, new, 1), encoding="utf-8")
            if _run(work).returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
