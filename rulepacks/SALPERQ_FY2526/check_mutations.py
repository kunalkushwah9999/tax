"""Mutation harness for SALPERQ_FY2526 (25 mutants; stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("M01_period_check_disabled", "reference_model.py", 'if doc["period"] != supported_period:', "if False:"),
    ("M02_act_check_disabled", "reference_model.py", 'if doc["act"] != supported_act:', "if False:"),
    ("M03_dup_employer_allowed", "reference_model.py", 'if eid in seen_ids:', "if False:"),
    ("M04_esop_block_disabled", "reference_model.py", 'if esop_blocks:\n        return _envelope_blocked(', 'if False:\n        return _envelope_blocked('),
    ("M05_unmodelled_block_disabled", "reference_model.py", 'if unmodelled_blocks:\n        return _envelope_blocked(', 'if False:\n        return _envelope_blocked('),
    ("M06_esop_name_bypassed", "reference_model.py", 'if "ESOP" in upper_name or "RSU" in upper_name:', "if False:"),
    ("M07_fund_sequential_exempt_ignored", "reference_model.py", 'rem_exempt = max(ZERO, rem_exempt - used_exempt)', "rem_exempt = rem_exempt"),
    ("M08_meal_tea_remote_not_exempt", "reference_model.py", 'if not is_exempt_tea and mcost > ZERO:', 'if mcost > ZERO:'),
    ("M09_meal_recovery_ignored_old", "reference_model.py", 'meal_old = _q(max(ZERO, mcost - exempt_cap - mrec))', 'meal_old = _q(max(ZERO, mcost - exempt_cap))'),
    ("M10_meal_recovery_mismatch_disabled", "reference_model.py", 'if mrec > mcost:', 'if False:'),
    ("M11_new_gets_meal_exempt_bypass_param", "reference_model.py", 'meal_new = meal_old if meal_allowed_new else _q(max(ZERO, mcost - mrec))', 'meal_new = meal_old'),
    ("M12_gift_threshold_ge_instead_gt", "reference_model.py", 'gift_exceeds = total_gift_nc > gift_threshold', 'gift_exceeds = total_gift_nc >= gift_threshold'),
    ("M13_gift_whole_switched_to_excess", "reference_model.py", 'gift_nc_taxable = [e["gift_nc"] for e in parsed_emps] if gift_whole else _allocate_sequential_threshold([e["gift_nc"] for e in parsed_emps], gift_threshold)', 'gift_nc_taxable = _allocate_sequential_threshold([e["gift_nc"] for e in parsed_emps], gift_threshold)'),
    ("M14_cash_gift_ignored", "reference_model.py", 'g_tax = _q(gift_nc_taxable[idx] + e["gift_c"])', 'g_tax = _q(gift_nc_taxable[idx])'),
    ("M15_allow_unknown_field", "reference_model.py", 'if k not in allowed:\n            raise PackInputError("UNKNOWN_FIELD"', 'if False:\n            raise PackInputError("UNKNOWN_FIELD"'),
    ("M16_allow_missing_field", "reference_model.py", 'if k not in node:\n            raise PackInputError("MISSING_FIELD"', 'if False:\n            raise PackInputError("MISSING_FIELD"'),
    ("M17_allow_dup_json_keys", "reference_model.py", 'if k in out:\n            raise PackInputError("DUPLICATE_KEY"', 'if False:\n            raise PackInputError("DUPLICATE_KEY"'),
    ("M18_allow_json_floats", "reference_model.py", 'raise PackInputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")', "return Decimal(token)"),
    ("M19_skip_depth_limit", "reference_model.py", 'if depth > max_depth:\n        raise PackInputError("BAD_JSON"', 'if depth > max_depth + 100:\n        raise PackInputError("BAD_JSON"'),
    ("M20_claim_leak", "reference_model.py", '"claims": {k: False for k in CLAIMS_KEYS},', '"claims": {k: (k == "approved") for k in CLAIMS_KEYS},'),
    ("M21_missing_param_fallback", "reference_model.py", 'if not isinstance(cfg, Mapping) or key not in cfg or cfg[key] is None:', "if False:"),
    ("M22_adr011_flag_cleared", "reference_model.py", 'order_dep = True', 'order_dep = False'),
    ("M23_param_fund_750k_changed", "params/FY2025-26.json", '"value": "750000.00"', '"value": "500000.00"'),
    ("M24_param_meal_50_changed", "params/FY2025-26.json", '"value": "50.00"', '"value": "100.00"'),
    ("M25_param_gift_5000_changed", "params/FY2025-26.json", '"value": "5000.00"', '"value": "10000.00"'),
]


def main() -> int:
    files = {fname: (PACK_DIR / fname).read_text(encoding="utf-8") for fname in ("reference_model.py", "params/FY2025-26.json")}
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="perq_mut_") as tmp:
        wdir = Path(tmp) / "SALPERQ_FY2526"
        shutil.copytree(PACK_DIR, wdir)

        for name, fname, old, new in MUTATIONS:
            src = files[fname]
            if old not in src:
                print(f"MUTANT PATCH ERROR: {name} in {fname} not found", file=sys.stderr)
                return 2
            (wdir / fname).write_text(src.replace(old, new, 1), encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(wdir), "-p", "test*.py", "--failfast"],
                cwd=str(wdir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            (wdir / fname).write_text(src, encoding="utf-8", newline="\n")
            if proc.returncode != 0:
                killed += 1
            else:
                survivors.append(name)

    planted = len(MUTATIONS)
    if survivors:
        print(f"SURVIVING MUTANTS: {survivors}", file=sys.stderr)
    print(f"mutants planted: {planted}, killed: {killed}")
    return 0 if killed == planted else 1


if __name__ == "__main__":
    raise SystemExit(main())
