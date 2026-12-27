"""H14 mutation checker for WP A10 business_hooks.py."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "business_hooks.py"
TEST_FILE = "test_business_hooks.py"

MUTANTS = [
    (
        "BIZ01_allow_missing_business_context",
        'if screening.get("business_income") is True and pres_context is None and trader_context is None:',
        'if False:',
        "test_missing_context_fails_closed",
    ),
    (
        "BIZ02_drop_44ab_audit_escalation",
        'if r.get("tax_audit_44ab_required") is True:',
        'if False:',
        "test_trader_valid_fixtures_and_audit_trigger",
    ),
    (
        "BIZ03_drop_pres_flag",
        'if r.get("ici_business_flag"):',
        'if False:',
        "test_pres_valid_fixtures",
    ),
    (
        "BIZ04_skip_trader_net_sum",
        'biz_net += _d(r.get("business_net"))',
        'biz_net += ZERO',
        "test_combined_pres_and_trader_sums_business_net",
    ),
    (
        "BIZ05_fake_ca_reviewed",
        '"ca_reviewed": False,',
        '"ca_reviewed": True,',
        "test_pres_valid_fixtures",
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
