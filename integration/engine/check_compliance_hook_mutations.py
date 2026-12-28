"""H14 mutation checker for WP A11 compliance_hook.py."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "compliance_hook.py"
TEST_FILE = "test_compliance_hook.py"

MUTANTS = [
    (
        "CMP01_bypass_missing_tax_summary",
        'if adapted.get("missing_tax_details") is True:',
        'if False:',
        "test_missing_tax_summary_fails_closed",
    ),
    (
        "CMP02_break_belated_h8_guard",
        'return date.fromisoformat(filing_date) > date.fromisoformat(due_date)',
        'return False',
        "test_h8_belated_guard_exact_boundary",
    ),
    (
        "CMP03_off_by_one_belated_ge",
        'return date.fromisoformat(filing_date) > date.fromisoformat(due_date)',
        'return date.fromisoformat(filing_date) >= date.fromisoformat(due_date)',
        "test_h8_belated_guard_exact_boundary",
    ),
    (
        "CMP04_zero_fee_234f",
        '"fee_234f": r.get("fee_234f", "0.00"),',
        '"fee_234f": "0.00",',
        "test_all_12_valid_compliance_fixtures_match_expected",
    ),
    (
        "CMP05_fake_filing_ready",
        '"filing_ready": False,',
        '"filing_ready": True,',
        "test_all_12_valid_compliance_fixtures_match_expected",
    ),
]


def _run_probe(work: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", "-B", str(work / TEST_FILE)], capture_output=True, text=True, timeout=60)


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        c_src = src.replace("REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})")
        t_src = (ENGINE_DIR / TEST_FILE).read_text(encoding="utf-8").replace(
            "REPO_ROOT = ENGINE_DIR.parent.parent", f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})"
        )
        (work / TARGET).write_text(c_src, encoding="utf-8")
        (work / TEST_FILE).write_text(t_src, encoding="utf-8")
        if _run_probe(work).returncode != 0:
            print("BASELINE FAILED")
            return 1
        print("BASELINE: PASS")
        if _run_probe(work).returncode != 0:
            print("NOOP KILLED")
            return 1
        print("NOOP: SURVIVED")
        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in c_src, f"Anchor missing for {mid}"
            (work / TARGET).write_text(c_src.replace(old, new, 1), encoding="utf-8")
            res = _run_probe(work)
            if res.returncode != 0:
                killed += 1
                print(f"KILLED {mid} by {attr}")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
