"""Mutation testing harness for COMPLIANCE_FY2526 (mutates temp COPY only)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PACK_DIR = Path(__file__).resolve().parent


def _code_mutants() -> list[tuple[str, str, str]]:
    return [
        ("M01_119a_inclusive_month", "if _add_months(base_excl, months) < target_incl:", "if _add_months(base_excl, months) <= target_incl:"),
        ("M02_119a_base_floor_drop", "k = val // step_rs\n    return k * step_rs", "return val"),
        ("M03_234a_due_date_exclusive", "if filing_date <= due_date:", "if filing_date < due_date:"),
        ("M04_234b_safe_ratio_gt", "if total_adv_fy >= net_after_tds * b_safe_ratio:", "if total_adv_fy > net_after_tds * b_safe_ratio:"),
        ("M05_adv_min_liab_gt", "adv_liable = (not senior_exempt) and (net_after_tds >= adv_min_liab)", "adv_liable = (not senior_exempt) and (net_after_tds > adv_min_liab)"),
        ("M06_senior_exempt_off", "senior_exempt = tp_residency == \"ROR\" and tp_age in (\"SENIOR\", \"SUPER_SENIOR\") and not tp_has_biz", "senior_exempt = False"),
        ("M07_234c_ignore_safe_harbor", "if paid_by_inst >= required_safe:", "if paid_by_inst >= required_target:"),
        ("M08_234c_safe_exclusive", "if paid_by_inst >= required_safe:", "if paid_by_inst > required_safe:"),
        ("M09_234c_mar31_counts", "and pd <= inst_date", "and pd <= fy_end"),
        ("M10_234c_cg_proviso_off", "later_cg_tax = sum((amt for ev_d, amt in cg_events if ev_d > inst_date), Fraction(0)) if proviso_eligible else Fraction(0)", "later_cg_tax = Fraction(0)"),
        ("M11_234f_fee_lim_lt", "return fee_low if total_income <= fee_low_lim else fee_high", "return fee_low if total_income < fee_low_lim else fee_high"),
        ("M12_234f_disable_bel", "if mode_02 == \"EXEMPT_BELOW_BASIC_EXEMPTION\" and total_income <= bel and not mand_trigger:", "if False:"),
        ("M13_244a_min_ratio_off", "if assessed_tax > 0 and excess_refund < assessed_tax * min_ref_ratio:", "if False:"),
        ("M14_244a_belated_from_apr1", "start_excl = (ay_start - timedelta(days=1)) if filing_date <= due_date else (filing_date - timedelta(days=1))", "start_excl = ay_start - timedelta(days=1)"),
        ("M15_allow_neg_zero", "if value == \"-0.00\" or value.startswith(\"-\"):", "if False:"),
        ("M16_allow_float_json", "raise ComplianceError(\"FLOAT_NOT_ALLOWED\", \"JSON float literals are forbidden.\")", "return Decimal(_val)"),
        ("M17_allow_dup_key", "if k in out:\n            raise ComplianceError(\"DUPLICATE_KEY\", f\"Duplicate JSON key: {k}\")", "if False:\n            pass"),
        ("M18_flip_claim_approved", "\"approved\": False,", "\"approved\": True,"),
        ("M19_rd01_alt_drop", "if _frac_to_dec(alt_234a) != _frac_to_dec(int_234a):", "if False:"),
        ("M20_119a_zero_guard_drop", "if target_incl <= base_excl:\n        return 0", "if target_incl < base_excl:\n        return 0"),
    ]


def _mutate_params(base: dict, name: str) -> dict:
    p = copy.deepcopy(base)
    pm = p["parameters"]
    if name == "P01_234a_rate_002":
        pm["L_234A_MONTHLY_RATE"]["value"] = "0.02"
    elif name == "P02_234b_rate_002":
        pm["L_234B_MONTHLY_RATE"]["value"] = "0.02"
    elif name == "P03_234c_jun_months_2":
        pm["L_234C_SCHEDULE_STANDARD"]["value"][0]["months"] = 2
    elif name == "P04_234b_safe_085":
        pm["L_234B_SAFE_THRESHOLD_RATIO"]["value"] = "0.85"
    elif name == "P05_adv_min_12000":
        pm["L_ADVANCE_TAX_MIN_LIABILITY"]["value"] = "12000.00"
    elif name == "P06_234f_high_4000":
        pm["L_234F_FEE_HIGH_AMOUNT"]["value"] = "4000.00"
    elif name == "P07_244a_rate_006":
        pm["L_244A_MONTHLY_RATE"]["value"] = "0.006"
    elif name == "P08_rule119a_step_10":
        pm["L_RULE_119A_BASE_STEP"]["value"] = "10.00"
    elif name == "P09_pres_due_dec15":
        pm["L_234C_SCHEDULE_PRESUMPTIVE"]["value"][0]["due_date"] = "2025-12-15"
    return p


def main() -> int:
    repo_root = PACK_DIR.parent.parent
    total = 0
    killed = 0
    survivors: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        tmp_pack = Path(td) / "rulepacks" / "COMPLIANCE_FY2526"
        shutil.copytree(PACK_DIR, tmp_pack, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        contracts = repo_root / "rulepacks" / "_contracts"
        if contracts.exists():
            shutil.copytree(contracts, Path(td) / "rulepacks" / "_contracts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        orig_ref = (PACK_DIR / "reference_model.py").read_text(encoding="utf-8")
        orig_params = json.loads((PACK_DIR / "params" / "FY2025-26.json").read_text(encoding="utf-8"))

        def _ok() -> bool:
            r = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "rulepacks/COMPLIANCE_FY2526", "-p", "test*.py", "-f"], cwd=td, capture_output=True)
            return r.returncode == 0

        for mname, old, new in _code_mutants():
            total += 1
            assert old in orig_ref, f"Missing anchor {mname}"
            (tmp_pack / "reference_model.py").write_text(orig_ref.replace(old, new, 1), encoding="utf-8")
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(orig_params, indent=2) + "\n", encoding="utf-8")
            if not _ok():
                killed += 1
            else:
                survivors.append(mname)

        (tmp_pack / "reference_model.py").write_text(orig_ref, encoding="utf-8")
        for pname in ("P01_234a_rate_002", "P02_234b_rate_002", "P03_234c_jun_months_2", "P04_234b_safe_085", "P05_adv_min_12000", "P06_234f_high_4000", "P07_244a_rate_006", "P08_rule119a_step_10", "P09_pres_due_dec15"):
            total += 1
            (tmp_pack / "params" / "FY2025-26.json").write_text(json.dumps(_mutate_params(orig_params, pname), indent=2) + "\n", encoding="utf-8")
            if not _ok():
                killed += 1
            else:
                survivors.append(pname)

    known_equivalent = {"M03_234a_due_date_exclusive"}
    unexpected = [s for s in survivors if s not in known_equivalent]
    equiv = [s for s in survivors if s in known_equivalent]
    if equiv:
        print(f"EQUIVALENT MUTANTS (documented in REPORT): {equiv}", file=sys.stderr)
    if unexpected:
        print(f"SURVIVING MUTANTS: {unexpected}", file=sys.stderr)
    print(f"mutants planted: {total}, killed: {killed}")
    return 0 if not unexpected else 1


if __name__ == "__main__":
    raise SystemExit(main())
