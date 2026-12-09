"""Mutation self-check for ICI_0_1 (STANDARDS section 6).

Copies this pack into a temporary directory, plants ONE single-line defect at a time,
runs test_pack.py of the copy in-process (no subprocess) and requires every mutant to
FAIL at least one test. A mutant that survives means the tests are too weak.

Usage:  python3 check_mutations.py [OUTPUT_JSON_PATH]
Only the given output path (if any) and a temporary directory are ever written.
"""
from __future__ import annotations

import hashlib
import importlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent
EXCLUDED_FROM_HASH = {"mutation_results.json", "MANIFEST.sha256"}

# (id, file, text to replace - must occur exactly once, replacement, what the defect is)
MUTANTS: list[tuple[str, str, str, str, str]] = [
    ("M01", "ici.schema.json", '"value": 60\n', '"value": 61\n', "senior age threshold 60 -> 61"),
    ("M02", "ici.schema.json", '"value": 80\n', '"value": 79\n', "super-senior age threshold 80 -> 79"),
    ("M03", "ici.schema.json", '"value": true\n', '"value": false\n', "preceding-day attainment rule switched off"),
    ("M04", "reference_model.py", "return date(start + 1, 3, 31) if start is not None else None", "return date(start + 1, 3, 30) if start is not None else None", "period end 31 March -> 30 March"),
    ("M05", "reference_model.py", "if int(match.group(2)) != (start + 1) % 100", "if int(match.group(2)) != (start + 2) % 100", "span suffix check off by one"),
    ("M06", "reference_model.py", "ay_start != fy_start + 1:", "ay_start < fy_start + 1:", "assessment year must be exactly FY+1 -> only not-earlier"),
    ("M07", "reference_model.py", 'if period.get("tax_year") is not None:', 'if period.get("tax_year") is None:', "tax_year null check inverted"),
    ("M08", "reference_model.py", "if dob < _EARLIEST_DOB:", "if dob <= _EARLIEST_DOB:", "sanity bound boundary moved"),
    ("M09", "reference_model.py", "if period_end is None or dob > period_end:", "if period_end is None or dob >= period_end:", "dob equal to period end wrongly rejected"),
    ("M10", "reference_model.py", "seen.add(bucket)", "seen.discard(bucket)", "duplicate buckets no longer remembered"),
    ("M11", "reference_model.py", "bucket not in BUCKETS[head]:", 'bucket not in BUCKETS["capital_gains"]:', "bucket allow-list of the wrong head"),
    ("M12", "reference_model.py", "if negatives and applied_count > 0:", "if negatives and applied_count > 1:", "ambiguous set-off threshold moved"),
    ("M13", "reference_model.py", "if total > sections_sum:", "if total >= sections_sum:", "equal total and sections wrongly an error"),
    ("M14", "reference_model.py", "elif total < sections_sum:", "elif total > sections_sum:", "below-sections warning unreachable"),
    ("M15", "reference_model.py", "if amount < 0 and not signed:", "if amount < 0 and signed:", "sign policy inverted"),
    ("M16", "reference_model.py", 'return _MONEY_RE.fullmatch(value) is not None and value != "-0.00"', "return _MONEY_RE.fullmatch(value) is not None", "negative zero accepted"),
    ("M17", "ici.schema.json", r'"value": "^-?(0|[1-9][0-9]{0,14})\\.[0-9]{2}$"', r'"value": "^-?(0|[1-9][0-9]{0,14})\\.[0-9]{1,2}$"', "money pattern accepts one decimal"),
    ("M18", "reference_model.py", 'out, signed=f"heads.{head}.{field}" in SIGNED_FIELDS)', "out, signed=True)", "every head field may be negative"),
    ("M19", "reference_model.py", 'doc["ici_version"] != ICI_VERSION:', 'doc["ici_version"] == ICI_VERSION:', "version check inverted"),
    ("M20", "reference_model.py", "if key not in required and key not in extra_ok:", "if key not in required and key in extra_ok:", "unknown keys never reported"),
    ("M21", "reference_model.py", "for regime in REGIMES:", "for regime in REGIMES[:1]:", "OLD block of a dual document not validated"),
    ("M22", "reference_model.py", 'if regime == "NEW" and amount != 0 and', 'if regime == "NEW" and amount == 0 and', "new-regime guard fires on zero instead of non-zero"),
    ("M23", "reference_model.py", 'taxpayer["age_category"] != expected:', 'taxpayer["age_category"] == expected:', "age category mismatch check inverted"),
    ("M24", "reference_model.py", "return date(day.year + years, 3, 1)", "return date(day.year + years, 2, 28)", "29 February anniversary moved to 28 February"),
    ("M25", "reference_model.py", "return anniversary - timedelta(days=1)", "return anniversary - timedelta(days=2)", "attainment two days before the birthday"),
    ("M26", "reference_model.py", "elif negatives:", "elif not negatives:", "pending set-off warning never emitted"),
    ("M27", "reference_model.py", "if amount is not None and amount < 0:", "if amount is not None and amount < 1:", "zero treated as a loss"),
    ("M28", "reference_model.py", "duplicate_reported = True", "duplicate_reported = False", "duplicate bucket reported for every repeat"),
]


def run_suite(pack_dir: Path) -> tuple[int, int, int, bool]:
    """Run test_pack.py of `pack_dir` in-process. Returns (tests_run, failures, errors, import_failed)."""
    saved_path = list(sys.path)
    for name in ("reference_model", "test_pack"):
        sys.modules.pop(name, None)
    sys.path.insert(0, str(pack_dir))
    importlib.invalidate_caches()
    try:
        module = importlib.import_module("test_pack")
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        return result.testsRun, len(result.failures), len(result.errors), False
    except Exception:  # a mutant that does not even import
        return 0, 0, 0, True
    finally:
        sys.path[:] = saved_path
        for name in ("reference_model", "test_pack"):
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
    with tempfile.TemporaryDirectory(prefix="ici_mut_") as scratch:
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
                results.append({"id": mutant_id, "file": file_name, "description": description, "status": "INVALID_MUTANT",
                                "detail": f"text occurs {occurrences} times, expected exactly 1"})
                continue
            target.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
            run, failures, errors, import_failed = run_suite(work_dir)
            if import_failed:
                status = "INVALID_MUTANT"
            else:
                status = "KILLED" if (failures or errors) else "SURVIVED"
            results.append({"id": mutant_id, "file": file_name, "description": description, "status": status,
                            "tests_run": run, "failures": failures, "errors": errors})
            shutil.rmtree(work_dir, ignore_errors=True)
    killed = sum(1 for r in results if r["status"] == "KILLED")
    survivors = [r["id"] for r in results if r["status"] == "SURVIVED"]
    invalid = [r["id"] for r in results if r["status"] == "INVALID_MUTANT"]
    summary = {
        "pack_id": "ICI_0_1", "pack_version": "0.1.0", "command": "python3 check_mutations.py mutation_results.json",
        "baseline_tests_run": base_run, "baseline_failures": base_fail + base_err,
        "mutants_planted": len(results), "mutants_killed": killed, "survivors": survivors, "invalid_mutants": invalid,
        "mutants": results, "file_hashes": file_hashes(),
    }
    print(f"baseline: {base_run} tests, 0 failures | mutants planted {len(results)}, killed {killed}, survived {survivors}, invalid {invalid}")
    for row in results:
        print(f"  {row['id']} {row['status']:<14} {row['file']:<18} {row['description']}")
    if len(argv) > 1:
        Path(argv[1]).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
