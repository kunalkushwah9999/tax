"""H14 mutation checker for AMT_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("AM01_apply_in_new", 'applicable = (regime == "OLD") and has_q and (ati > thr)', "applicable = has_q and (ati > thr)", "test_scenarios"),
    ("AM02_thr_ge", 'applicable = (regime == "OLD") and has_q and (ati > thr)', 'applicable = (regime == "OLD") and has_q and (ati >= thr)', "test_scenarios"),
    ("AM03_drop_qual_ded", 'applicable = (regime == "OLD") and has_q and (ati > thr)', 'applicable = (regime == "OLD") and (ati > thr)', "test_scenarios"),
    ("AM04_zero_credit_created", "credit_created = max(ZERO, amt_tax - reg) if applicable else ZERO", "credit_created = ZERO", "test_scenarios"),
    ("AM05_zero_credit_used", 'credit_used = min(bf_cr, max(ZERO, reg - amt_tax)) if (regime == "OLD" and reg > amt_tax) else ZERO', "credit_used = ZERO", "test_scenarios"),
    ("AM06_use_credit_in_new", 'if (regime == "OLD" and reg > amt_tax)', "if (reg > amt_tax)", "test_scenarios"),
    ("AM07_skip_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961": return _blk("UNSUPPORTED_PERIOD", "period")', "pass", "test_blocks"),
    ("AM08_skip_unknown", 'if set(doc.keys()) - ALLOWED: return _blk("UNKNOWN_FIELD", "unknown keys")', "pass", "test_blocks"),
    ("AM09_skip_regime", 'if regime not in ("NEW", "OLD"): return _blk("INVALID_REGIME", "regime")', "pass", "test_blocks"),
    ("AM10_fake_approved", '"approved": False,', '"approved": True,', "test_scenarios"),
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
