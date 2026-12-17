"""Mutation self-check for LOTMATCH_FY2526 (plants mutants in a temp copy, never in place)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MODEL = "reference_model.py"
PARAMS = "params/FY2025-26.json"

MUTATIONS = [
    ("M01", "FIFO matches future lots (drops lot date > sale date guard)", MODEL,
     'if lot["date"] > sale["date"] or lot["remaining"] == QTY_ZERO:',
     'if lot["remaining"] == QTY_ZERO:'),
    ("M02", "FIFO takes latest lot first (LIFO instead of FIFO)", MODEL,
     'fifo_lots = sorted(lots_state, key=lambda l: (l["date"], l["idx"]))',
     'fifo_lots = sorted(lots_state, key=lambda l: (l["date"], l["idx"]), reverse=True)'),
    ("M03", "HOLDING boundary > moved to >= (12m exact becomes LONG)", MODEL,
     'return "LONG" if sell_date > cutoff else "SHORT"',
     'return "LONG" if sell_date >= cutoff else "SHORT"'),
    ("M04", "SELL_EXCEEDS_HOLDING guard disabled", MODEL,
     'if need > QTY_ZERO:\n                avail = sale["qty"] - need',
     'if False:\n                avail = sale["qty"] - need'),
    ("M05", "CORPORATE_ACTION_NOT_MODELLED list check dropped", MODEL,
     'if len(corp_actions) > 0:',
     'if False:'),
    ("M06", "AVERAGE_COST guard dropped", MODEL,
     'if asset_class not in avg_classes:',
     'if False:'),
    ("M07", "Grandfathering uses min(actual, max(fmv, sale)) instead of max(actual, min(fmv, sale))", MODEL,
     'eff_ucost = max(lot["unit_cost"], min(lot["fmv_2018_01_31"], sale["price"]))',
     'eff_ucost = min(lot["unit_cost"], max(lot["fmv_2018_01_31"], sale["price"]))'),
    ("M08", "Grandfathering cutoff > moved to >= (2018-01-31 rejected)", MODEL,
     'if bdate > gf_cutoff:',
     'if bdate >= gf_cutoff:'),
    ("M09", "Grandfathering SHORT check dropped", MODEL,
     'and (not norm["gf_req_lt"] or term == "LONG")',
     'and True'),
    ("M10", "Proportional buy expense formula drops division by lot qty", MODEL,
     'buy_exp_raw = (lot["expenses"] * take) / lot["qty"]',
     'buy_exp_raw = lot["expenses"]'),
    ("M11", "Proportional sell expense formula drops division by sale qty", MODEL,
     'sell_exp_raw = (sale["expenses"] * take) / sale["qty"]',
     'sell_exp_raw = sale["expenses"]'),
    ("M12", "Mid-way rounding planted on unit cost", MODEL,
     'acq_cost_raw = take * eff_ucost',
     'acq_cost_raw = take * _quantize_money(eff_ucost, store)'),
    ("M13", "Same-day buy/sell warning suppressed", MODEL,
     'if hdays == 0:',
     'if hdays < 0:'),
    ("M14", "SPECIFIC_ID future lot check dropped", MODEL,
     'if lot["date"] > sale["date"]:',
     'if False:'),
    ("M15", "SPECIFIC_ID remaining qty check dropped", MODEL,
     'if alloc["qty"] > lot["remaining"]:',
     'if False:'),
    ("M16", "SPECIFIC_ID allocation sum check dropped", MODEL,
     'if alloc_sum != sale["qty"]:',
     'if False:'),
    ("M17", "Lot remaining not decremented after FIFO match", MODEL,
     'lot["remaining"] -= take\n                need -= take',
     'lot["remaining"] -= QTY_ZERO\n                need -= take'),
    ("M18", "Negative zero money string accepted", MODEL,
     'if val == "-0.00" or re.fullmatch(r"-0(?:\\.0+)?", val):',
     'if False:'),
    ("M19", "Duplicate JSON keys accepted", MODEL,
     'if k in out:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"',
     'if False:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"'),
    ("M20", "JSON float literals accepted", MODEL,
     'raise PackBlockError("INPUT_FLOAT_NOT_ALLOWED", "$", f"Float literal not allowed: {tok!r}")',
     'return Decimal(tok)'),
    ("M21", "ADR-011 alternative comparison disabled", MODEL,
     'if not alt_errs and (',
     'if False and ('),
    ("M22", "Sales not sorted chronologically", MODEL,
     'ordered_sales = sorted(norm["sales"], key=lambda s: (s["date"], s["idx"]))',
     'ordered_sales = list(norm["sales"])'),
    ("M23", "Parameter listed equity 12m mutated to 24m", PARAMS,
     '"id": "L_HOLDING_MONTHS_LISTED_EQUITY",\n      "value": "12",',
     '"id": "L_HOLDING_MONTHS_LISTED_EQUITY",\n      "value": "24",'),
    ("M24", "Parameter unlisted shares 24m mutated to 12m", PARAMS,
     '"id": "L_HOLDING_MONTHS_UNLISTED_SHARES",\n      "value": "24",',
     '"id": "L_HOLDING_MONTHS_UNLISTED_SHARES",\n      "value": "12",'),
    ("M25", "Parameter PP_ROUNDING_MODE mutated to ROUND_DOWN", PARAMS,
     '"PP_ROUNDING_MODE": {\n      "value": "ROUND_HALF_UP",',
     '"PP_ROUNDING_MODE": {\n      "value": "ROUND_DOWN",'),
]


def _run_tests(pack_dir: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(pack_dir), "-p", "test*.py"],
        cwd=str(pack_dir),
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "base"
        shutil.copytree(HERE, base, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        rc, out = _run_tests(base)
        if rc != 0:
            print("Baseline failed in check_mutations.py:", out, file=sys.stderr)
            return 2

        planted = 0
        killed = 0
        survivors: list[str] = []
        for mid, desc, rel_file, old, new in MUTATIONS:
            planted += 1
            mdir = Path(td) / mid
            shutil.copytree(HERE, mdir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            target = mdir / rel_file
            txt = target.read_text(encoding="utf-8")
            cnt = txt.count(old)
            if cnt != 1:
                print(f"{mid} target match count {cnt} != 1 in {rel_file}", file=sys.stderr)
                return 2
            target.write_text(txt.replace(old, new, 1), encoding="utf-8", newline="\n")
            mrc, _mout = _run_tests(mdir)
            if mrc != 0:
                killed += 1
            else:
                survivors.append(f"{mid}: {desc}")

        if survivors:
            for s in survivors:
                print(f"SURVIVED: {s}", file=sys.stderr)
        print(f"mutants planted: {planted}, killed: {killed}")
        return 0 if killed == planted else 1


if __name__ == "__main__":
    raise SystemExit(main())
