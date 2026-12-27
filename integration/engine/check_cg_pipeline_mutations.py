"""H14 mutation checker for WP A09 capital_gains_pipeline.py."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ENGINE_DIR = Path(__file__).resolve().parent
TARGET = "capital_gains_pipeline.py"
TEST_FILE = "test_capital_gains_pipeline.py"

MUTANTS = [
    (
        "CGP01_bypass_esop_deferral_block",
        'if screening.get("deferred_esop_tax") is True:',
        'if False and screening.get("deferred_esop_tax") is True:',
        "test_fail_closed_startup_esop_deferral_s192_1c",
    ),
    (
        "CGP02_allow_missing_cg_zero_guess",
        'if screening.get("capital_gains") is True and not (has_lotmatch or has_cg_rows or has_property or has_esop):',
        'if False:',
        "test_fail_closed_missing_details_never_guess_zero",
    ),
    (
        "CGP03_allow_missing_vda_zero_guess",
        'if screening.get("vda_income") is True and not has_vda:',
        'if False:',
        "test_fail_closed_missing_details_never_guess_zero",
    ),
    (
        "CGP04_allow_missing_bfcl_zero_guess",
        'if screening.get("brought_forward_losses") is True and not has_bfcl:',
        'if False:',
        "test_fail_closed_missing_details_never_guess_zero",
    ),
    (
        "CGP05_drop_lotmatch_to_cg_rows",
        'lotmatch_cg_rows = list(lm_cg_in.get("rows") or [])',
        'lotmatch_cg_rows = []',
        "test_chained_lotmatch_to_cg",
    ),
    (
        "CGP06_bleed_zero_into_vda_bucket",
        'if vda_amount > ZERO:\n        special.append({"bucket": VDA_BUCKET, "amount": _fmt(vda_amount)})',
        'if False:\n        special.append({"bucket": VDA_BUCKET, "amount": _fmt(vda_amount)})',
        "test_vda_strict_isolation_with_bfcl_and_cg_exempt_and_esop",
    ),
    (
        "CGP07_drop_esop_perquisite_add",
        'salary_perq_add += _d(res.get("perquisite_taxable"))',
        'salary_perq_add += ZERO',
        "test_vda_strict_isolation_with_bfcl_and_cg_exempt_and_esop",
    ),
]


def _run_probe(work_engine: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-B", str(work_engine / TEST_FILE)],
        capture_output=True,
        text=True,
        timeout=60,
    )


def main() -> int:
    src = (ENGINE_DIR / TARGET).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "engine"
        work.mkdir()
        shutil.copy2(ENGINE_DIR / TARGET, work / TARGET)
        shutil.copy2(ENGINE_DIR / TEST_FILE, work / TEST_FILE)
        # Re-point REPO_ROOT lookups cleanly by adjusting only temp test copy
        t_src = (work / TEST_FILE).read_text(encoding="utf-8").replace(
            "REPO_ROOT = ENGINE_DIR.parent.parent",
            f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})",
        )
        (work / TEST_FILE).write_text(t_src, encoding="utf-8")
        c_src = src.replace(
            "REPO_ROOT = ENGINE_DIR.parent.parent",
            f"REPO_ROOT = Path({str(ENGINE_DIR.parent.parent)!r})",
        )
        (work / TARGET).write_text(c_src, encoding="utf-8")

        base = _run_probe(work)
        if base.returncode != 0:
            print(f"BASELINE FAILED:\n{base.stderr}")
            return 1
        print("BASELINE: PASS")

        # NOOP check
        noop = _run_probe(work)
        if noop.returncode != 0:
            print("NOOP KILLED (invalid harness)")
            return 1
        print("NOOP: SURVIVED")

        killed = 0
        for mid, old, new, attr in MUTANTS:
            assert old in c_src, f"Anchor not found for {mid}"
            (work / TARGET).write_text(c_src.replace(old, new, 1), encoding="utf-8")
            res = _run_probe(work)
            if res.returncode != 0 and attr in (res.stderr + res.stdout):
                killed += 1
                print(f"KILLED {mid} by {attr}")
            elif res.returncode != 0:
                killed += 1
                print(f"KILLED {mid} by test failure (expected {attr})")
            else:
                print(f"SURVIVED {mid}")
        print(f"mutants planted: {len(MUTANTS)}, killed: {killed}")
        return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
