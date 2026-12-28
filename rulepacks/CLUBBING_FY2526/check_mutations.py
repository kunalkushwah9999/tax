"""H14 mutation checker for CLUBBING_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("CL01_give_10_32_in_new", 'ex = min(inc, ex_cap) if regime == "OLD" else ZERO', "ex = min(inc, ex_cap)", "test_scenarios"),
    ("CL02_drop_10_32_in_old", 'ex = min(inc, ex_cap) if regime == "OLD" else ZERO', "ex = ZERO", "test_scenarios"),
    ("CL03_include_disabled_child", 'if k.get("is_disabled_80u") or k.get("earned_by_own_skill"):', 'if k.get("earned_by_own_skill"):', "test_scenarios"),
    ("CL04_include_own_skill", 'if k.get("is_disabled_80u") or k.get("earned_by_own_skill"):', 'if k.get("is_disabled_80u"):', "test_scenarios"),
    ("CL05_drop_spouse", "total = minor_clubbed + spouse + revoked", "total = minor_clubbed + revoked", "test_scenarios"),
    ("CL06_drop_revoked", "total = minor_clubbed + spouse + revoked", "total = minor_clubbed + spouse", "test_scenarios"),
    ("CL07_skip_bad_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961": return _blk("UNSUPPORTED_PERIOD", "period")', "pass", "test_blocks"),
    ("CL08_skip_unknown", 'if set(doc.keys()) - ALLOWED: return _blk("UNKNOWN_FIELD", "unknown keys")', "pass", "test_blocks"),
    ("CL09_skip_regime", 'if regime not in ("NEW", "OLD"): return _blk("INVALID_REGIME", "regime")', "pass", "test_blocks"),
    ("CL10_fake_approved", '"approved": False,', '"approved": True,', "test_scenarios"),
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
