"""H14 mutation checker for BUSINESS_BP_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("BP01_40a3_ge", "if amt > cap_40a3: add_40a3 += amt", "if amt >= cap_40a3: add_40a3 += amt", "test_scenarios"),
    ("BP02_44ab_ge", "audit_req = turnover > audit_thr", "audit_req = turnover >= audit_thr", "test_scenarios"),
    ("BP03_drop_book_dep", "taxable_bp = _q(np_books + book_dep + add_43b + add_40a3 - it_dep)", "taxable_bp = _q(np_books + add_43b + add_40a3 - it_dep)", "test_scenarios"),
    ("BP04_drop_43b", "taxable_bp = _q(np_books + book_dep + add_43b + add_40a3 - it_dep)", "taxable_bp = _q(np_books + book_dep + add_40a3 - it_dep)", "test_scenarios"),
    ("BP05_full_year_instead_half", 'it_dep += _q(base_full * rt) + _q(base_half * rt / Decimal("2"))', "it_dep += _q(base_full * rt) + _q(base_half * rt)", "test_scenarios"),
    ("BP06_add_it_dep", "taxable_bp = _q(np_books + book_dep + add_43b + add_40a3 - it_dep)", "taxable_bp = _q(np_books + book_dep + add_43b + add_40a3 + it_dep)", "test_scenarios"),
    ("BP07_skip_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961": return _blk("UNSUPPORTED_PERIOD", "period")', "pass", "test_blocks"),
    ("BP08_skip_unknown", 'if set(doc.keys()) - ALLOWED: return _blk("UNKNOWN_FIELD", "unknown keys")', "pass", "test_blocks"),
    ("BP09_allow_neg_turn", "if turnover < ZERO or book_dep < ZERO or add_43b < ZERO:", "if book_dep < ZERO or add_43b < ZERO:", "test_blocks"),
    ("BP10_fake_approved", '"approved": False,', '"approved": True,', "test_scenarios"),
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
