"""Mutation harness for SALEXEMP_FY2526 reference_model.py and rules.json (stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, str, str, str]] = [
    ("M01_period_check_disabled", "reference_model.py", 'if doc["period"] != cfg["supported_period"]:', "if False:"),
    ("M02_act_check_disabled", "reference_model.py", 'if doc["act"] != cfg["supported_act"]:', "if False:"),
    ("M03_dup_employer_allowed", "reference_model.py", 'if eid in seen_emp_ids:', "if False:"),
    ("M04_unmodelled_block_disabled", "reference_model.py", 'if blocked_reasons:\n        return {', 'if False:\n        return {'),
    ("M05_new_gets_hra", "reference_model.py", '        if reg == "NEW":\n            hra_ex = ZERO', '        if reg == "NEW":\n            hra_ex = total_hra_old'),
    ("M06_new_gets_pt", "reference_model.py", '            hra_ex = ZERO\n            pt_allowed = ZERO', '            hra_ex = ZERO\n            pt_allowed = total_pt_paid'),
    ("M07_std_ded_wrong_max", "reference_model.py", 'std_ded = _q(min(gross_after_ex, std_cap))', 'std_ded = _q(max(gross_after_ex, std_cap))'),
    ("M08_pt_cap_ignored_old", "reference_model.py", 'pt_allowed = min(total_pt_paid, Decimal(cfg["professional_tax_cap"])) if cfg["professional_tax_allowed_old"] else ZERO', 'pt_allowed = total_pt_paid if cfg["professional_tax_allowed_old"] else ZERO'),
    ("M09_hra_floor_plus_instead_minus", "reference_model.py", 'excess_rent = max(ZERO, rent - floor)', 'excess_rent = max(ZERO, rent + floor)'),
    ("M10_hra_use_max_of_limbs", "reference_model.py", 'return _q(min(recv, excess_rent, pct_cap))', 'return _q(max(recv, excess_rent, pct_cap))'),
    ("M11_hra_exceeds_gross_disabled", "reference_model.py", 'if recv > gross:\n        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY"', 'if False:\n        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY"'),
    ("M12_allow_unknown_field", "reference_model.py", 'if k not in allowed:\n            raise PackInputError("UNKNOWN_FIELD"', 'if False:\n            raise PackInputError("UNKNOWN_FIELD"'),
    ("M13_allow_missing_field", "reference_model.py", 'if k not in node:\n            raise PackInputError("MISSING_FIELD"', 'if False:\n            raise PackInputError("MISSING_FIELD"'),
    ("M14_allow_duplicate_json_keys", "reference_model.py", 'if k in out:\n            raise PackInputError("DUPLICATE_KEY"', 'if False:\n            raise PackInputError("DUPLICATE_KEY"'),
    ("M15_allow_json_floats", "reference_model.py", 'raise PackInputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")', "return Decimal(token)"),
    ("M16_skip_depth_limit", "reference_model.py", 'if depth > max_depth:\n        raise PackInputError("BAD_JSON"', 'if depth > max_depth + 100:\n        raise PackInputError("BAD_JSON"'),
    ("M17_allow_claim_leak", "reference_model.py", "claims = {k: False for k in CLAIMS_KEYS}", "claims = {k: (k == 'approved') for k in CLAIMS_KEYS}"),
    ("M18_allow_oversize_json", "reference_model.py", 'if len(raw) > p["max_json_bytes"]:', "if False:"),
    ("M19_rounding_half_down", "reference_model.py", 'out = val.quantize(CENT, rounding=ROUND_HALF_UP)', 'out = val.quantize(CENT)'),
    ("M20_std_ded_new_wrong_param", "rules.json", '"value": "75000.00"', '"value": "50000.00"'),
    ("M21_std_ded_old_wrong_param", "rules.json", '"value": "50000.00"', '"value": "60000.00"'),
    ("M22_pt_cap_wrong_param", "rules.json", '"value": "2500.00"', '"value": "5000.00"'),
    ("M23_hra_floor_wrong_param", "rules.json", '"value": "0.10"', '"value": "0.20"'),
    ("M24_hra_metro_wrong_param", "rules.json", '"value": "0.50"', '"value": "0.60"'),
    ("M25_hra_non_metro_wrong_param", "rules.json", '"value": "0.40"', '"value": "0.30"'),
]


def main() -> int:
    files = {fname: (PACK_DIR / fname).read_text(encoding="utf-8") for fname in ("reference_model.py", "rules.json")}
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="sal_mut_") as tmp:
        wdir = Path(tmp) / "SALEXEMP_FY2526"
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
