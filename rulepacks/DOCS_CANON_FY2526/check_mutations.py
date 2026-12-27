"""H14 mutation checker for DOCS_CANON_FY2526."""
from __future__ import annotations
from pathlib import Path
import shutil, subprocess, sys, tempfile
PACK_DIR = Path(__file__).resolve().parent
MUTANTS = [
    ("DC01_skip_type", 'if dt not in CATALOGUE: return _blk("UNKNOWN_DOC_TYPE", f"Unknown doc_type {dt}")', "pass", "test_blocks"),
    ("DC02_skip_status", 'if st not in VALID_STATUSES: return _blk("INVALID_DOC_STATUS", f"Bad status {st}")', "pass", "test_blocks"),
    ("DC03_skip_period", 'if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":', "if False:", "test_blocks"),
    ("DC04_fake_approved", '"approved": False,', '"approved": True,', "test_scenarios"),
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
