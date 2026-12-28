"""H14 mutation checker for FOREIGN_FY2526 (16 mutants)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("F01_drop_min_cap", "allowed = min(ftax, ind_attr)", "allowed = ftax", "test_all_12_scenarios_exact"),
    ("F02_use_max_instead_min", "allowed = min(ftax, ind_attr)", "allowed = max(ftax, ind_attr)", "test_all_12_scenarios_exact"),
    ("F03_allow_nr_ftc", 'if residency != "ROR" or not form67 or total_inc <= ZERO or total_tax <= ZERO or inc <= ZERO:', 'if not form67 or total_inc <= ZERO or total_tax <= ZERO or inc <= ZERO:', "test_all_12_scenarios_exact"),
    ("F04_ignore_form67", 'if residency != "ROR" or not form67 or total_inc <= ZERO or total_tax <= ZERO or inc <= ZERO:', 'if residency != "ROR" or total_inc <= ZERO or total_tax <= ZERO or inc <= ZERO:', "test_all_12_scenarios_exact"),
    ("F05_zero_fa_flag", '"schedule_fa_required": bool(has_fa and residency == "ROR"),', '"schedule_fa_required": False,', "test_all_12_scenarios_exact"),
    ("F06_fa_for_nr", '"schedule_fa_required": bool(has_fa and residency == "ROR"),', '"schedule_fa_required": bool(has_fa),', "test_all_12_scenarios_exact"),
    ("F07_drop_total_ftc_sum", "total_ftc += allowed", "total_ftc += ZERO", "test_all_12_scenarios_exact"),
    ("F08_skip_form67_missing", "if entries and form67 is None:", "if False:", "test_blocks_missing_and_invalid"),
    ("F09_skip_entries_missing", "if not isinstance(entries, list):", "if False:", "test_blocks_missing_and_invalid"),
    ("F10_allow_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_blocks_missing_and_invalid"),
    ("F11_allow_unknown_keys", "if unknown:", "if False:", "test_blocks_missing_and_invalid"),
    ("F12_allow_bad_residency", 'if residency not in ("ROR", "RNOR", "NON_RESIDENT"):', "if False:", "test_blocks_missing_and_invalid"),
    ("F13_allow_bad_treaty_sec", 'if sec not in ("90", "90A", "91"):', "if False:", "test_blocks_missing_and_invalid"),
    ("F14_fake_approved_claim", '"approved": False,', '"approved": True,', "test_all_12_scenarios_exact"),
    ("F15_wrong_ici_key", '"foreign_tax_credit": result["results"]["ftc_allowed_total"]', '"ftc": result["results"]["ftc_allowed_total"]', "test_from_return_input_and_to_ici"),
    ("F16_zero_ind_attr", "ind_attr = _q(total_tax * inc / total_inc)", "ind_attr = ZERO", "test_all_12_scenarios_exact"),
]


def _run(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / "test_pack.py")], capture_output=True, text=True, timeout=30)


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "FOREIGN_FY2526"
        shutil.copytree(PACK_DIR, work, ignore=shutil.ignore_patterns("__pycache__"))
        assert _run(work).returncode == 0, "BASELINE FAILED"
        print("BASELINE: PASS\nNOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in src, f"Anchor missing: {mid}"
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
