"""H14 mutation checker for AGRI_FY2526 (14 mutants)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("A01_trigger_ge_instead_gt", "applies = (eff_agri > trigger) and (non_agri > bel)", "applies = (eff_agri >= trigger) and (non_agri > bel)", "test_all_12_scenarios_exact"),
    ("A02_bel_ge_instead_gt", "applies = (eff_agri > trigger) and (non_agri > bel)", "applies = (eff_agri > trigger) and (non_agri >= bel)", "test_all_12_scenarios_exact"),
    ("A03_treat_farm_loss_as_gain", "eff_agri = max(ZERO, agri)", "eff_agri = abs(agri)", "test_all_12_scenarios_exact"),
    ("A04_drop_step2_subtraction", "step3 = max(ZERO, step1 - step2)", "step3 = max(ZERO, step1)", "test_all_12_scenarios_exact"),
    ("A05_disable_integration", "if applies:", "if False:", "test_all_12_scenarios_exact"),
    ("A06_always_integrate", "if applies:", "if True:", "test_all_12_scenarios_exact"),
    ("A07_allow_neg_non_agri", "if non_agri < ZERO:", "if False:", "test_blocks_bad_inputs"),
    ("A08_allow_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_blocks_bad_inputs"),
    ("A09_allow_unknown_keys", "if unknown:", "if False:", "test_blocks_bad_inputs"),
    ("A10_allow_bad_regime", 'if regime not in ("NEW", "OLD"):', "if False:", "test_blocks_bad_inputs"),
    ("A11_allow_bad_age", 'if age not in ("BELOW_60", "SENIOR", "SUPER_SENIOR"):', "if False:", "test_blocks_bad_inputs"),
    ("A12_fake_approved_claim", '"approved": False,', '"approved": True,', "test_all_12_scenarios_exact"),
    ("A13_wrong_ici_key", '"slab_tax_with_integration": result["results"]["step3_slab_tax"]', '"slab_tax": result["results"]["step3_slab_tax"]', "test_from_return_input_and_to_ici"),
    ("A14_old_skip_top_slab", "if inc > high_up:", "if False:", "test_all_12_scenarios_exact"),
]


def _run(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / "test_pack.py")], capture_output=True, text=True, timeout=30)


def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "AGRI_FY2526"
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
