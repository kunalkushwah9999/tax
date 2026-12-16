"""Mutation self-check for LIABILITY_FY2526 (M3, STANDARDS section 6).

Copies this pack into a temporary directory, plants ONE defect at a time in
rules.json, reference_impl.py, reference_model.py or ici_check.py, runs test_pack.py
on the copy in-process, and requires every non-equivalent mutant to be killed.
"""
from __future__ import annotations

import hashlib
import importlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
EXCLUDED_FROM_HASH = {"mutation_results.json", "MANIFEST.sha256"}
MODULES = ("reference_impl", "liability_reference_impl", "reference_model", "ici_check", "test_pack")
IND = "            "


def row(lower: str, rate: str) -> str:
    return f'"lower": "{lower}",\n{IND}"rate_percent": "{rate}",'


def digit_or_step(source: str, unit: str, value: str) -> str:
    return f'"source": "{source}",\n        "unit": "{unit}",\n        "value": "{value}"'


MUTANTS: list[tuple[str, str, str, str, str]] = [
    ("P01", "rules.json", row("400000.00", "5"), row("400000.00", "6"), "new regime 5% slab becomes 6%"),
    ("P02", "rules.json", row("800000.00", "10"), row("800000.00", "11"), "new regime 10% slab becomes 11%"),
    ("P03", "rules.json", row("1200000.00", "15"), row("1200000.00", "16"), "new regime 15% slab becomes 16%"),
    ("P04", "rules.json", row("1600000.00", "20"), row("1600000.00", "21"), "new regime 20% slab becomes 21%"),
    ("P05", "rules.json", row("2000000.00", "25"), row("2000000.00", "24"), "new regime 25% slab becomes 24%"),
    ("P06", "rules.json", row("2400000.00", "30"), row("2400000.00", "31"), "new regime top rate 30% becomes 31%"),
    ("P07", "rules.json", '"lower": "400000.00",', '"lower": "410000.00",', "new regime 5% slab starts at 4,10,000"),
    ("P08", "rules.json", '"lower": "800000.00",', '"lower": "810000.00",', "new regime 10% slab starts at 8,10,000"),
    ("P09", "rules.json", '"lower": "1200000.00",', '"lower": "1210000.00",', "new regime 15% slab starts at 12,10,000"),
    ("P10", "rules.json", '"lower": "1600000.00",', '"lower": "1610000.00",', "new regime 20% slab starts at 16,10,000"),
    ("P11", "rules.json", '"lower": "2000000.00",', '"lower": "2010000.00",', "new regime 25% slab starts at 20,10,000"),
    ("P12", "rules.json", '"lower": "2400000.00",', '"lower": "2410000.00",', "new regime 30% slab starts at 24,10,000"),
    ("P13", "rules.json", '"lower": "250000.00",', '"lower": "260000.00",', "old below-60 5% slab starts at 2,60,000"),
    ("P14", "rules.json", f'"lower": "250000.00",\n{IND}"rate_percent": "5",\n{IND}"upper": "500000.00"\n          }},\n          {{\n{IND}"lower": "500000.00",\n{IND}"rate_percent": "20",',
     f'"lower": "250000.00",\n{IND}"rate_percent": "5",\n{IND}"upper": "500000.00"\n          }},\n          {{\n{IND}"lower": "500000.00",\n{IND}"rate_percent": "21",', "old below-60 20% slab becomes 21%"),
    ("P15", "rules.json", f'"lower": "300000.00",\n{IND}"rate_percent": "5",\n{IND}"upper": "500000.00"\n          }},\n          {{\n{IND}"lower": "500000.00",\n{IND}"rate_percent": "20",',
     f'"lower": "300000.00",\n{IND}"rate_percent": "5",\n{IND}"upper": "500000.00"\n          }},\n          {{\n{IND}"lower": "500000.00",\n{IND}"rate_percent": "21",', "old senior 20% slab becomes 21%"),
    ("P16", "rules.json", f'"rate_percent": "0",\n{IND}"upper": "500000.00"', f'"rate_percent": "0",\n{IND}"upper": "400000.00"', "old super-senior exemption 4,00,000"),
    ("P17", "rules.json", '"lower": "300000.00",', '"lower": "310000.00",', "old senior 5% slab starts at 3,10,000"),
    ("P18", "rules.json", '"value": "1200000.00"', '"value": "1200010.00"', "new rebate income limit 12,00,010"),
    ("P19", "rules.json", '"value": "60000.00"', '"value": "50000.00"', "new rebate maximum 50,000"),
    ("P20", "rules.json", '"value": "500000.00"', '"value": "500010.00"', "old rebate income limit 5,00,010"),
    ("P21", "rules.json", '"value": "12500.00"', '"value": "12000.00"', "old rebate maximum 12,000"),
    ("P22", "rules.json", '"value": "4"', '"value": "3"', "cess 3%"),
    ("P23", "rules.json", digit_or_step("S-ITA1961-288A", "digit", "5"), digit_or_step("S-ITA1961-288A", "digit", "6"), "288A rounds up from last figure 6"),
    ("P24", "rules.json", digit_or_step("S-ITA1961-288A", "INR", "10"), digit_or_step("S-ITA1961-288A", "INR", "5"), "288A step 5 instead of 10"),
    ("P25", "rules.json", digit_or_step("S-ITA1961-288B", "digit", "5"), digit_or_step("S-ITA1961-288B", "digit", "6"), "288B rounds up from last figure 6"),
    ("P26", "rules.json", digit_or_step("S-ITA1961-288B", "INR", "10"), digit_or_step("S-ITA1961-288B", "INR", "5"), "288B step 5 instead of 10"),
    ("P28", "rules.json", '"value": 60\n', '"value": 61\n', "senior age 61"),
    ("P29", "rules.json", '"value": 80\n', '"value": 79\n', "super-senior age 79"),
    ("P30", "rules.json", '"value": true\n', '"value": false\n', "age attained on the birthday instead of the day before"),
    ("P31", "rules.json", '"source": "S-TASK-DEV04-S1",\n        "value": [\n          "ROR"\n        ]', '"source": "S-TASK-DEV04-S1",\n        "value": [\n          "ROR",\n          "RNOR"\n        ]', "RNOR treated as supported"),
    ("P32", "rules.json", '"value": "2025-26"', '"value": "2024-25"', "supported income year 2024-25"),
    ("P33", "rules.json", '"LTCG_112A": "12.5",', '"LTCG_112A": "15",', "M3 LTCG_112A flat rate 15%"),
    ("P34", "rules.json", '"STCG_111A": "20",', '"STCG_111A": "15",', "M3 STCG_111A flat rate 15%"),
    ("P35", "rules.json", '"VDA_115BBH": "30",', '"VDA_115BBH": "20",', "M3 VDA_115BBH flat rate 20%"),
    ("P36", "rules.json", '"value": "0.15"', '"value": "0.20"', "M3 surcharge 15% cap raised to 20%"),
    ("P37", "rules.json", '"value": "0.25"', '"value": "0.20"', "M3 NEW surcharge max rate lowered to 20%"),
    ("P38", "rules.json", '"value": "HIGHEST_TAX_RATE_FIRST"', '"value": "LOWEST_RATE_FIRST"', "M3 shortfall order flipped"),
    ("C01", "reference_impl.py", "if remainder >= round_up_from:", "if remainder > round_up_from:", "rounding: last figure five stays down"),
    ("C02", "reference_impl.py", "whole = amount.to_integral_value(rounding=ROUND_DOWN)", "whole = amount.to_integral_value(rounding=ROUND_HALF_UP)", "rounding: paise rounded instead of ignored"),
    ("C03", "reference_impl.py", "top = income if upper is None else min(income, upper)", "top = income if upper is None else max(income, upper)", "slab top uses max"),
    ("C04", "reference_impl.py", "tax += (top - lower) * rate / _HUNDRED", "tax += (top - lower) * rate // _HUNDRED", "slab tax loses fractions of a rupee"),
    ("C05", "reference_impl.py", "if ti_reb_check <= new_reb_limit:", "if ti_reb_check < new_reb_limit:", "new rebate limit exclusive"),
    ("C06", "reference_impl.py", "elif reb_tax_base > excess:\n                    relief = reb_tax_base - excess", "elif reb_tax_base > excess:\n                    relief = _ZERO", "new marginal relief zeroed"),
    ("C07", "reference_impl.py", "rebate = min(reb_tax_base, new_reb_max)", "rebate = max(reb_tax_base, new_reb_max)", "new rebate uses max"),
    ("C08", "reference_impl.py", "if ti_reb_check <= old_reb_limit:", "if ti_reb_check < old_reb_limit:", "old rebate limit exclusive"),
    ("C09", "reference_impl.py", "rebate = min(reb_tax_base, old_reb_max)", "rebate = max(reb_tax_base, old_reb_max)", "old rebate uses max"),
    ("C10", "reference_impl.py", "cess_amt = (tax_after_reb + sur_amt) * cess_pct / _HUNDRED", "cess_amt = (norm_tax + sur_amt) * cess_pct / _HUNDRED", "cess computed before 87A"),
    ("C11", "reference_impl.py", "liability_before = tax_after_reb + sur_amt + cess_amt", "liability_before = tax_after_reb + sur_amt - cess_amt", "cess subtracted"),
    ("C12", "reference_impl.py", "normal_before = max(_ZERO, normal_gross - deductions)", "normal_before = normal_gross - deductions", "total income may go negative"),
    ("C13", "reference_impl.py", "ded_clamped_gross = deductions > gross", "ded_clamped_gross = deductions >= gross", "clamp warning at equality"),
    ("C14", "reference_impl.py", 'lbl = "NEW" if regime == "NEW" else f"OLD_{cat_use}"', 'lbl = "NEW" if regime == "NEW" else "OLD_BELOW_60"', "slab table label ignores the category"),
    ("C15", "reference_impl.py", 'tbl = new_slabs if regime == "NEW" else old_slabs_map[cat_use]', 'tbl = new_slabs if regime == "NEW" else old_slabs_map["BELOW_60"]', "old regime uses below-60 table"),
    ("C16", "reference_impl.py", 'if case["taxpayer"]["residency"] not in supported_residencies:', 'if case["taxpayer"]["residency"] in supported_residencies:', "residency check inverted"),
    ("C17", "reference_impl.py", 'if period["act"] != supported_act or period["income_fy"] != supported_fy:', 'if period["act"] != supported_act and period["income_fy"] != supported_fy:', "period check uses and"),
    ("C18", "reference_impl.py", 'if residency != "ROR" or normal_taxable >= basic_exemption_limit:', 'if True:', "M3 basic-exemption shortfall disabled"),
    ("C19", "reference_impl.py", 'if Decimal(block["exempt_income_for_rate"]["agricultural"]) != 0:', 'if Decimal(block["exempt_income_for_rate"]["agricultural"]) == 0:', "agricultural check inverted"),
    ("C20", "reference_impl.py", "if ti_rounded <= free_limit:", "if ti_rounded < free_limit:", "M3 surcharge limit exclusive"),
    ("C21", "reference_impl.py", 'cheaper = "EQUAL" if a == b else ("NEW" if a < b else "OLD")', 'cheaper = "EQUAL" if a == b else ("NEW" if a > b else "OLD")', "cheaper regime reversed"),
    ("C22", "reference_impl.py", "c_rate = min(b_rate, capped_15_max_rate)", "c_rate = b_rate", "M3 15% surcharge cap dropped"),
    ("C23", "reference_impl.py", 'net_diff = main["rounded_liability"] - credits_total', 'net_diff = main["rounded_liability"] + credits_total', "M3 credits added instead of subtracted"),
    ("C24", "reference_impl.py", "if raw_pay > best_cap:", "if False:", "M3 surcharge marginal relief disabled"),
    ("C25", "reference_impl.py", "if surcharge_override is not None:", "if False:", "M3 SURCHARGE_FY2526 override ignored"),
    ("C26", "reference_impl.py", '"approved": False,', '"approved": True,', "claim flag approved flipped true"),
    ("C27", "reference_model.py", 'raise ValueError(f"Duplicate JSON key: {k}")', "pass", "duplicate JSON key check removed"),
    ("C28", "reference_model.py", 'raise ValueError(f"Non-finite constant forbidden: {tok}")', 'return Decimal("0.00")', "NaN/Infinity allowed"),
    ("C29", "reference_impl.py", "elif lo < income <= hi:", "elif lo <= income < hi:", "surcharge band upper bound made exclusive"),
    ("K01", "ici_check.py", "if amount < 0 and not signed:", "if amount < 0 and signed:", "contract check: sign policy inverted"),
    ("K02", "ici_check.py", "if total > sections_sum:", "if total >= sections_sum:", "contract check: equal total flagged"),
    ("K03", "ici_check.py", "if key not in required and key not in extra_ok:", "if key not in required and key in extra_ok:", "contract check: unknown keys ignored"),
    ("K04", "ici_check.py", 'return _MONEY_RE.fullmatch(value) is not None and value != "-0.00"', "return _MONEY_RE.fullmatch(value) is not None", "contract check: negative zero accepted"),
    ("K05", "ici_check.py", 'taxpayer["age_category"] != expected:', 'taxpayer["age_category"] == expected:', "contract check: age category check inverted"),
]


def run_suite(pack_dir: Path) -> tuple[int, int, int, bool]:
    """Run test_pack.py of pack_dir in-process."""
    saved_path = list(sys.path)
    for name in MODULES:
        sys.modules.pop(name, None)
    sys.path.insert(0, str(pack_dir))
    importlib.invalidate_caches()
    try:
        module = importlib.import_module("test_pack")
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0, failfast=True).run(suite)
        return result.testsRun, len(result.failures), len(result.errors), False
    except Exception:
        return 0, 0, 0, True
    finally:
        sys.path[:] = saved_path
        for name in MODULES:
            sys.modules.pop(name, None)


def file_hashes() -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(PACK_DIR.rglob("*")):
        relative = path.relative_to(PACK_DIR).as_posix()
        if not path.is_file() or "__pycache__" in path.parts or relative in EXCLUDED_FROM_HASH:
            continue
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def main(argv: list[str]) -> int:
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="liab_mut_") as scratch:
        scratch_dir = Path(scratch)
        baseline_dir = scratch_dir / "baseline"
        shutil.copytree(PACK_DIR, baseline_dir, ignore=shutil.ignore_patterns("__pycache__"))
        base_run, base_fail, base_err, base_import = run_suite(baseline_dir)
        if base_import or base_fail or base_err:
            print(f"BASELINE FAILS: run={base_run} failures={base_fail} errors={base_err} import_failed={base_import}")
            return 2
        for mutant_id, file_name, old, new, description in MUTANTS:
            work_dir = scratch_dir / mutant_id
            shutil.copytree(PACK_DIR, work_dir, ignore=shutil.ignore_patterns("__pycache__"))
            target = work_dir / file_name
            source = target.read_text(encoding="utf-8")
            occurrences = source.count(old)
            if occurrences != 1:
                results.append(
                    {
                        "id": mutant_id,
                        "file": file_name,
                        "description": description,
                        "status": "INVALID_MUTANT",
                        "detail": f"text occurs {occurrences} times, expected 1",
                    }
                )
                shutil.rmtree(work_dir, ignore_errors=True)
                continue
            target.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
            run, failures, errors, import_failed = run_suite(work_dir)
            status = "INVALID_MUTANT" if import_failed else ("KILLED" if (failures or errors) else "SURVIVED")
            results.append({"id": mutant_id, "file": file_name, "description": description, "status": status, "tests_run": run, "failures": failures, "errors": errors})
            shutil.rmtree(work_dir, ignore_errors=True)
    killed = sum(1 for r in results if r["status"] == "KILLED")
    survivors = [r["id"] for r in results if r["status"] == "SURVIVED"]
    invalid = [r["id"] for r in results if r["status"] == "INVALID_MUTANT"]
    summary = {
        "pack_id": "LIABILITY_FY2526",
        "pack_version": "0.3.0",
        "command": "python -I -B check_mutations.py",
        "baseline_tests_run": base_run,
        "baseline_failures": base_fail + base_err,
        "mutants_planted": len(results),
        "mutants_killed": killed,
        "survivors": survivors,
        "invalid_mutants": invalid,
        "mutants": results,
        "file_hashes": file_hashes(),
    }
    print(f"baseline: {base_run} tests, 0 failures | mutants planted: {len(results)}, killed: {killed}")
    for row_ in results:
        if row_["status"] != "KILLED":
            print(f"  {row_['id']} {row_['status']:<14} {row_['file']:<18} {row_['description']}")
    if len(argv) > 1:
        Path(argv[1]).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    known_equivalent = {"C20"}
    non_eq_survivors = [s for s in survivors if s not in known_equivalent]
    equiv_found = [s for s in survivors if s in known_equivalent]
    if equiv_found:
        print(f"EQUIVALENT MUTANTS (documented in REPORT): {equiv_found}", file=sys.stderr)
    if non_eq_survivors or invalid:
        print(f"SURVIVING/INVALID: {non_eq_survivors} {invalid}", file=sys.stderr)
    return 0 if (not non_eq_survivors and not invalid) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
