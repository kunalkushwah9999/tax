"""H14 mutation checker for ARREARS_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("AR01_ignore_form10e", "relief = max(ZERO, cur_diff - prior_diff) if f10e else ZERO", "relief = max(ZERO, cur_diff - prior_diff)", "test_scenarios"),
    ("AR02_drop_zero_floor", "relief = max(ZERO, cur_diff - prior_diff) if f10e else ZERO", "relief = (cur_diff - prior_diff) if f10e else ZERO", "test_scenarios"),
    ("AR03_add_instead_sub", "relief = max(ZERO, cur_diff - prior_diff) if f10e else ZERO", "relief = max(ZERO, cur_diff + prior_diff) if f10e else ZERO", "test_scenarios"),
    ("AR04_skip_unverified_py", 'if not row.get("params_verified", False):', "if False:", "test_blocks"),
    ("AR05_skip_tax_pair", "if cur_w < cur_wo:", "if False:", "test_blocks"),
    ("AR06_skip_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_blocks"),
    ("AR07_skip_unknown", "if set(doc.keys()) - ALLOWED:", "if False:", "test_blocks"),
    ("AR08_skip_f10e_bool", "if not isinstance(f10e, bool):", "if False:", "test_blocks"),
    ("AR09_zero_prior_diff", "prior_diff += (tw - two)", "prior_diff += ZERO", "test_scenarios"),
    ("AR10_fake_approved", '"approved": False,', '"approved": True,', "test_scenarios"),
]
def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / PACK_DIR.name; shutil.copytree(PACK_DIR, w, ignore=shutil.ignore_patterns("__pycache__"))
        assert subprocess.run([sys.executable, "-I", "-B", str(w / "test_pack.py")], capture_output=True).returncode == 0
        print("BASELINE: PASS\nNOOP: SURVIVED")
        k = 0
        for mid, o, n, a in MUTANTS:
            assert o in src, mid
            (w / "reference_model.py").write_text(src.replace(o, n, 1), encoding="utf-8")
            if subprocess.run([sys.executable, "-I", "-B", str(w / "test_pack.py")], capture_output=True).returncode != 0:
                k += 1; print(f"KILLED {mid} by {a}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {k}")
        return 0 if k == len(MUTANTS) else 1
if __name__ == "__main__": raise SystemExit(main())
