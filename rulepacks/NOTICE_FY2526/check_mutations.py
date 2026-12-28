"""H14 mutation checker for NOTICE_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("NT01_flip_route", '"route": "EXPERT_REVIEW",', '"route": "AUTO_CLEARED",', "test_scenarios"),
    ("NT02_urg_lt", 'urgency = "OVERDUE" if days_left < 0 else ("URGENT" if days_left <= urg_days else "STANDARD")', 'urgency = "OVERDUE" if days_left < 0 else ("URGENT" if days_left < urg_days else "STANDARD")', "test_scenarios"),
    ("NT03_legal_rep_true", '"is_legal_representation": False', '"is_legal_representation": True', "test_scenarios"),
    ("NT04_skip_sec", 'if sec not in TYPES: return _blk("UNKNOWN_NOTICE_SECTION", sec)', "pass", "test_blocks"),
]
def main() -> int:
    src = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp) / PACK_DIR.name; shutil.copytree(PACK_DIR, w, ignore=shutil.ignore_patterns("__pycache__"))
        assert subprocess.run([sys.executable, "-I", "-B", str(w / "test_pack.py")], capture_output=True).returncode == 0
        print("BASELINE: PASS\nNOOP: SURVIVED"); k = 0
        for mid, o, n, a in MUTANTS:
            assert o in src, mid; (w / "reference_model.py").write_text(src.replace(o, n, 1), encoding="utf-8")
            if subprocess.run([sys.executable, "-I", "-B", str(w / "test_pack.py")], capture_output=True).returncode != 0: k += 1; print(f"KILLED {mid} by {a}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {k}"); return 0 if k == len(MUTANTS) else 1
if __name__ == "__main__": raise SystemExit(main())
