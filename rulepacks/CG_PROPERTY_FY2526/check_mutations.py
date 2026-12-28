"""Mutation self-check for CG_PROPERTY_FY2526."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MODEL = "reference_model.py"
PARAMS = "params/FY2025-26.json"

MUTATIONS = [
    ("M01", "s.50C tolerance <= changed to < (110.00% triggers SDV)", MODEL,
     'if sdv_100 <= thresh_100:',
     'if sdv_100 < thresh_100:'),
    ("M02", "s.50C disabled (always uses sale consideration)", MODEL,
     'fvc = p["stamp_duty_value"]\n                    s50c_applied = True',
     'fvc = p["sale_consideration"]\n                    s50c_applied = False'),
    ("M03", "2001 FMV cap min changed to max (ignores SDV 2001 cap)", MODEL,
     'capped_fmv = min(p["fmv_2001_04_01"], p["sdv_2001_04_01"])',
     'capped_fmv = max(p["fmv_2001_04_01"], p["sdv_2001_04_01"])'),
    ("M04", "2001 base_cost uses min instead of max(actual, fmv)", MODEL,
     'base_cost = max(p["cost_of_acquisition"], capped_fmv)',
     'base_cost = min(p["cost_of_acquisition"], capped_fmv)'),
    ("M05", "Post-2001 FMV guard dropped", MODEL,
     'if acq_dt >= base_date:\n                raise PackBlockError("FMV_2001_NOT_APPLICABLE", f"{pp}.fmv_2001_04_01"',
     'if False:\n                raise PackBlockError("FMV_2001_NOT_APPLICABLE", f"{pp}.fmv_2001_04_01"'),
    ("M06", "Pre-2001 improvement allowed instead of ignored", MODEL,
     'if imp["date"] < base_date:\n                warn("PRE_2001_IMPROVEMENT_IGNORED"',
     'if False:\n                warn("PRE_2001_IMPROVEMENT_IGNORED"'),
    ("M07", "Pre-acquisition improvement check dropped", MODEL,
     'if idt < acq_dt:',
     'if False:'),
    ("M08", "Post-sale improvement check dropped", MODEL,
     'if idt > sale_dt:',
     'if False:'),
    ("M09", "CII_YEAR_MISSING guard dropped (returns 100)", MODEL,
     'if fy not in cii_table:\n        raise PackBlockError("CII_YEAR_MISSING"',
     'if fy not in cii_table:\n        return Decimal(100)\n    if False:\n        raise PackBlockError("CII_YEAR_MISSING"'),
    ("M10", "CII indexing division inverted (cii_acq / cii_sale)", MODEL,
     'idx_exact = (base_cost * cii_sale) / cii_acq',
     'idx_exact = (base_cost * cii_acq) / cii_sale'),
    ("M11", "Dual option comparison < changed to > (picks worse tax)", MODEL,
     'if tax_idx < tax_no_idx:',
     'if tax_idx > tax_no_idx:'),
    ("M12", "NON_RESIDENT wrongly given dual option", MODEL,
     'and norm["residency"] in ("ROR", "RNOR")',
     'and True'),
    ("M13", "OTHER_LONG_TERM_ASSET wrongly given dual option", MODEL,
     'p["asset_class"] == "LAND_BUILDING"\n            and norm["residency"]',
     'True\n            and norm["residency"]'),
    ("M14", "Proviso negative indexed gain floor disabled", MODEL,
     'if gain_no_idx > ZERO and raw_gain_idx < ZERO and rd_loss_floor == "FLOORED_ZERO_TAX_CAP":',
     'if False:'),
    ("M15", "Holding boundary > changed to >=", MODEL,
     'term = "LONG" if p["sale_date"] > cutoff else "SHORT"',
     'term = "LONG" if p["sale_date"] >= cutoff else "SHORT"'),
    ("M16", "SDV on OTHER_ASSET guard dropped", MODEL,
     'if ac != "LAND_BUILDING":\n                raise PackBlockError("SDV_NOT_APPLICABLE_TO_ASSET", f"{pp}.stamp_duty_value"',
     'if False:\n                raise PackBlockError("SDV_NOT_APPLICABLE_TO_ASSET", f"{pp}.stamp_duty_value"'),
    ("M17", "NON_INDIVIDUAL_UNSUPPORTED guard dropped", MODEL,
     'if tp_type != "INDIVIDUAL":',
     'if False:'),
    ("M18", "STCL does not absorb LTCG", MODEL,
     'for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):\n        t = min(stcl, pos[b])',
     'for b in ():\n        t = min(stcl, pos[b])'),
    ("M19", "ADR-011 alternative check disabled", MODEL,
     'if primary["any_dual_eligible"]:',
     'if False:'),
    ("M20", "Negative zero money accepted", MODEL,
     'if val == "-0.00" or re.fullmatch(r"-0(?:\\.0+)?", val):',
     'if False:'),
    ("M21", "Duplicate JSON keys accepted", MODEL,
     'if k in out:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"',
     'if False:\n                raise PackBlockError("INPUT_DUPLICATE_KEY"'),
    ("M22", "Parameter L_50C_TOLERANCE_PERCENT mutated 10 -> 15", PARAMS,
     '"id": "L_50C_TOLERANCE_PERCENT",\n      "value": "10",',
     '"id": "L_50C_TOLERANCE_PERCENT",\n      "value": "15",'),
    ("M23", "Parameter L_RATE_112_NO_INDEX mutated 0.125 -> 0.20", PARAMS,
     '"id": "L_RATE_112_NO_INDEX",\n      "value": "0.125",',
     '"id": "L_RATE_112_NO_INDEX",\n      "value": "0.20",'),
    ("M24", "Parameter CII 2025-26 mutated 376 -> 363", PARAMS,
     '"2025-26": 376',
     '"2025-26": 363'),
    ("M25", "Parameter L_HOLDING_MONTHS_PROPERTY mutated 24 -> 36", PARAMS,
     '"id": "L_HOLDING_MONTHS_PROPERTY",\n      "value": "24",',
     '"id": "L_HOLDING_MONTHS_PROPERTY",\n      "value": "36",'),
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
            print("Baseline failed:", out, file=sys.stderr)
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
            if txt.count(old) != 1:
                print(f"{mid} match count {txt.count(old)} != 1 in {rel_file}", file=sys.stderr)
                return 2
            target.write_text(txt.replace(old, new, 1), encoding="utf-8", newline="\n")
            mrc, _ = _run_tests(mdir)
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
