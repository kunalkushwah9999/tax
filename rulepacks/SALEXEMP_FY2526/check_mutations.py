"""Mutation harness for SALEXEMP_FY2526 M2 (40 mutants; stdlib only)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent

MUTATIONS: list[tuple[str, tuple[str, ...], str, str]] = [
    ("M01_period_check_disabled", ("reference_model.py",), 'if doc["period"] != supported_period:', "if False:"),
    ("M02_act_check_disabled", ("reference_model.py",), 'if doc["act"] != supported_act:', "if False:"),
    ("M03_dup_employer_allowed", ("reference_model.py",), 'if eid in seen_emp_ids:', "if False:"),
    ("M04_unmodelled_block_disabled", ("reference_model.py",), 'if blocked_reasons:\n        return _envelope_blocked(', 'if False:\n        return _envelope_blocked('),
    ("M05_new_gets_hra", ("reference_model.py",), 'hra_ex = total_hra_old if rf["hra"] else ZERO', 'hra_ex = total_hra_old'),
    ("M06_new_gets_lta", ("reference_model.py",), 'lta_ex = total_lta_old if rf["lta"] else ZERO', 'lta_ex = total_lta_old'),
    ("M07_new_gets_pt", ("reference_model.py",), 'pt_allowed = min(total_pt_paid, pt_cap) if rf["professional_tax"] else ZERO', 'pt_allowed = min(total_pt_paid, pt_cap)'),
    ("M08_std_ded_wrong_max", ("reference_model.py",), 'std_ded = _q(min(gross_after_ex, std_cap))', 'std_ded = _q(max(gross_after_ex, std_cap))'),
    ("M09_pt_cap_ignored_old", ("reference_model.py",), 'pt_allowed = min(total_pt_paid, pt_cap) if rf["professional_tax"] else ZERO', 'pt_allowed = total_pt_paid if rf["professional_tax"] else ZERO'),
    ("M10_hra_floor_plus_instead_minus", ("reference_model.py",), 'excess_rent = max(ZERO, rent - floor)', 'excess_rent = max(ZERO, rent + floor)'),
    ("M11_hra_use_max_of_limbs", ("reference_model.py",), 'return _q(min(recv, excess_rent, pct_cap)), recv', 'return _q(max(recv, excess_rent, pct_cap)), recv'),
    ("M12_hra_exceeds_gross_disabled", ("reference_model.py",), 'if recv > gross:\n        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY"', 'if False:\n        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY"'),
    ("M13_hra_basic_exceeds_gross_disabled", ("reference_model.py",), 'if basic > gross:\n        raise PackInputError("HRA_BASIC_EXCEEDS_GROSS"', 'if False:\n        raise PackInputError("HRA_BASIC_EXCEEDS_GROSS"'),
    ("M14_allow_unknown_field", ("reference_model.py",), 'if k not in allowed:\n            raise PackInputError("UNKNOWN_FIELD"', 'if False:\n            raise PackInputError("UNKNOWN_FIELD"'),
    ("M15_allow_missing_field", ("reference_model.py",), 'if k not in node:\n            raise PackInputError("MISSING_FIELD"', 'if False:\n            raise PackInputError("MISSING_FIELD"'),
    ("M16_allow_duplicate_json_keys", ("reference_model.py",), 'if k in out:\n            raise PackInputError("DUPLICATE_KEY"', 'if False:\n            raise PackInputError("DUPLICATE_KEY"'),
    ("M17_allow_json_floats", ("reference_model.py",), 'raise PackInputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")', "return Decimal(token)"),
    ("M18_skip_depth_limit", ("reference_model.py",), 'if depth > max_depth:\n        raise PackInputError("BAD_JSON"', 'if depth > max_depth + 100:\n        raise PackInputError("BAD_JSON"'),
    ("M19_allow_claim_leak", ("reference_model.py",), '"claims": {k: False for k in CLAIMS_KEYS},', '"claims": {k: (k == "approved") for k in CLAIMS_KEYS},'),
    ("M20_allow_oversize_json", ("reference_model.py",), 'if len(raw) > max_bytes:', "if False:"),
    ("M21_rounding_half_down", ("reference_model.py",), 'out = val.quantize(CENT, rounding=ROUND_HALF_UP)', 'out = val.quantize(CENT)'),
    ("M22_missing_param_fallback", ("reference_model.py",), 'if not isinstance(cfg, Mapping) or key not in cfg or cfg[key] is None:', 'if False:'),
    ("M23_lta_foreign_allowed", ("reference_model.py",), 'if not lta["within"] or lta["journeys"] == 0 or rem_lta_slots == 0:', 'if lta["journeys"] == 0 or rem_lta_slots == 0:'),
    ("M24_lta_use_max_not_min", ("reference_model.py",), 'e["lta_old"] = _q(min(lta["recv"], lta["actual"], lta["limit"]))', 'e["lta_old"] = _q(max(lta["recv"], lta["actual"], lta["limit"]))'),
    ("M25_lta_split_block_disabled", ("reference_model.py",), 'if rem_lta_slots > 0:\n            return _envelope_blocked(', 'if False:\n            return _envelope_blocked('),
    ("M26_grat_6_months_rounds_up_ge", ("reference_model.py",), 'eff_yrs = Decimal(yrs + (1 if mos > ru_months else 0))', 'eff_yrs = Decimal(yrs + (1 if mos >= ru_months else 0))'),
    ("M27_grat_non_covered_uses_26", ("reference_model.py",), 'den = Decimal(str(_req_param(cfg, "gratuity_non_covered_denominator")))', 'den = Decimal(str(_req_param(cfg, "gratuity_covered_denominator")))'),
    ("M28_grat_cumulative_cap_disabled", ("reference_model.py",), 'rem = max(ZERO, rem - kept)', 'rem = rem'),
    ("M29_leave_during_service_exempt", ("reference_model.py",), 'if not on_ret:\n        raw_ex = ZERO\n    elif is_govt:', 'if False:\n        raw_ex = ZERO\n    elif is_govt:'),
    ("M30_leave_days_cap_ignored", ("reference_model.py",), 'eff_days = min(days, yrs * days_per_yr)', 'eff_days = days'),
    ("M31_cp_uses_1_2_when_gratuity_paid", ("reference_model.py",), 'n_key = "commuted_pension_with_gratuity_num" if with_grat else "commuted_pension_without_gratuity_num"', 'n_key = "commuted_pension_with_gratuity_num"'),
    ("M32_cp_den_swapped", ("reference_model.py",), 'd_key = "commuted_pension_with_gratuity_den" if with_grat else "commuted_pension_without_gratuity_den"', 'd_key = "commuted_pension_without_gratuity_den"'),
    ("M33_vrs_2ba_disabled", ("reference_model.py",), 'raw_ex = recv if (meets_2ba and not prior_claimed) else ZERO', 'raw_ex = recv'),
    ("M34_form16_mismatch_disabled", ("reference_model.py",), 'if s17_1 + s17_2 + s17_3 != gross:', 'if False:'),
    ("M35_overlap_warning_disabled", ("reference_model.py",), 'if max(s_a, s_b) <= min(e_a, e_b):', 'if False:'),
    ("M36_std_ded_new_wrong_param", ("rules.json", "params/FY2025-26.json"), '"value": "75000.00"', '"value": "50000.00"'),
    ("M37_grat_ceiling_wrong_param", ("rules.json", "params/FY2025-26.json"), '"value": "2000000.00"', '"value": "1000000.00"'),
    ("M38_leave_ceiling_wrong_param", ("rules.json", "params/FY2025-26.json"), '"value": "2500000.00"', '"value": "300000.00"'),
    ("M39_vrs_ceiling_wrong_param", ("rules.json", "params/FY2025-26.json"), '"value": "500000.00"', '"value": "300000.00"'),
    ("M40_hra_metro_wrong_param", ("rules.json", "params/FY2025-26.json"), '"value": "0.50"', '"value": "0.60"'),
]


def main() -> int:
    targets = ("reference_model.py", "rules.json", "params/FY2025-26.json")
    files = {fname: (PACK_DIR / fname).read_text(encoding="utf-8") for fname in targets}
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="sal_mut_") as tmp:
        wdir = Path(tmp) / "SALEXEMP_FY2526"
        shutil.copytree(PACK_DIR, wdir)

        for name, fnames, old, new in MUTATIONS:
            for fname in fnames:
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
            for fname in fnames:
                (wdir / fname).write_text(files[fname], encoding="utf-8", newline="\n")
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
