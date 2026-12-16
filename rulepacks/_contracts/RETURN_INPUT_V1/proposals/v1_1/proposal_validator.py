"""Additive RETURN_INPUT v1.1 proposal validator (backwards-compatible with RETURN_INPUT_V1 1.0)."""
from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal, InvalidOperation
import importlib.util
from pathlib import Path
import re
from typing import Any

PROPOSAL_DIR = Path(__file__).resolve().parent
CONTRACT_DIR = PROPOSAL_DIR.parent.parent
CORE_MODEL_PATH = CONTRACT_DIR / "reference_model.py"

RE_MONEY = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
RE_AY = re.compile(r"^[0-9]{4}-[0-9]{2}$")
RE_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
MAX_ITEMS_MEAL_COUNT = 2000
MAX_ITEMS_LEAVE_DAYS = 5000

ADDITIVE_BLOCKS = {
    "capital_gains": ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112", "cg_property_count"),
    "brought_forward_losses": None,
    "vda_transactions": ("consideration", "cost_of_acquisition"),
    "cg_exemptions_54": ("section", "claimed_amount"),
    "esop_deferrals": ("eligible_startup_deferred_tax",),
    "business_profession": ("scheme", "gross_turnover_digital", "gross_turnover_cash", "declared_profit", "speculative_net", "opt_out_10iea"),
    "salary_perquisites_ext": (
        "allowances_10_14",
        "perquisites_17_2",
        "gratuity_10_10",
        "leave_encashment_10_10aa",
        "rpf_contribution",
        "superannuation_contribution",
        "free_meals",
        "gift_vouchers",
        "other_perquisites",
        "has_accretion_17_2_viia",
        "esop_or_rsu_claimed",
    ),
    "salary_exemptions_ext": (
        "lta_details",
        "gratuity_details",
        "leave_encashment_details",
        "commuted_pension_details",
        "vrs_details",
        "form16_details",
        "employment_period",
    ),
    "other_sources_ext": ("online_games_net", "deemed_dividend", "unmodelled_category"),
    "advance_tax_installments": ("q1_jun15", "q2_sep15", "q3_dec15", "q4_mar15"),
    "director_din_details": ("has_active_din", "unlisted_shares_held"),
}


def _core_mod() -> Any:
    name = "ri_core_for_v1_1_proposal"
    spec = importlib.util.spec_from_file_location(name, CORE_MODEL_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check_money_str(val: Any, field: str, findings: list[dict[str, str]], *, allow_neg: bool = False) -> None:
    if isinstance(val, (float, bool, int)) or not isinstance(val, str):
        findings.append({"severity": "ERROR", "code": "BAD_MONEY", "field": field, "message": "Money must be 2-decimal string"})
        return
    pat = re.compile(r"^-?(?:0|[1-9][0-9]*)\.[0-9]{2}$") if allow_neg else RE_MONEY
    if not pat.fullmatch(val):
        findings.append({"severity": "ERROR", "code": "BAD_MONEY", "field": field, "message": f"Invalid money string {val!r}"})
        return
    try:
        Decimal(val)
    except InvalidOperation:
        findings.append({"severity": "ERROR", "code": "BAD_MONEY", "field": field, "message": "Invalid Decimal"})


def _check_date_str(val: Any, field: str, findings: list[dict[str, str]]) -> None:
    if not isinstance(val, str) or not RE_DATE.fullmatch(val):
        findings.append({"severity": "ERROR", "code": "BAD_DATE", "field": field, "message": "Expected YYYY-MM-DD date"})
        return
    try:
        date.fromisoformat(val)
    except ValueError:
        findings.append({"severity": "ERROR", "code": "BAD_DATE", "field": field, "message": f"Invalid date {val!r}"})


def _check_int_range(val: Any, low: int, high: int, field: str, findings: list[dict[str, str]]) -> None:
    if isinstance(val, bool) or not isinstance(val, int) or val < low or val > high:
        findings.append({"severity": "ERROR", "code": "BAD_INT", "field": field, "message": f"Expected integer {low}..{high}"})


def _check_dict_closed(obj: Any, allowed: tuple[str, ...], path: str, findings: list[dict[str, str]]) -> bool:
    return _validate_dict_closed(obj, allowed, path, findings)


def _validate_dict_closed(obj: Any, allowed: tuple[str, ...], path: str, findings: list[dict[str, str]]) -> bool:
    if not isinstance(obj, dict):
        findings.append({"severity": "ERROR", "code": "BAD_TYPE", "field": path, "message": "Expected object"})
        return False
    unknown = sorted(set(obj.keys()) - set(allowed))
    if unknown:
        findings.append({"severity": "ERROR", "code": "UNKNOWN_FIELD", "field": f"{path}.{unknown[0]}", "message": f"Unknown field {unknown[0]!r}"})
        return False
    return True


def validate_v1_1(doc: Any) -> list[dict[str, str]]:
    """Validate RETURN_INPUT 1.0 or additive 1.1 payload without altering core 1.0 semantics."""
    if not isinstance(doc, dict):
        return _core_mod().validate(doc)

    findings: list[dict[str, str]] = []
    ver = doc.get("return_input_version")
    if ver not in ("1.0", "1.1"):
        return _core_mod().validate(doc)

    core_doc = copy.deepcopy(doc)
    core_doc["return_input_version"] = "1.0"
    extras: dict[str, Any] = {}
    for k in list(core_doc.keys()):
        if k in ADDITIVE_BLOCKS:
            extras[k] = core_doc.pop(k)

    # Validate v1.0 core first
    findings.extend(_core_mod().validate(core_doc))

    if ver == "1.0" and extras:
        first_k = sorted(extras)[0]
        findings.append({"severity": "ERROR", "code": "UNKNOWN_FIELD", "field": first_k, "message": "Additive v1.1 blocks require return_input_version='1.1'"})
        return findings

    # Validate any supplied v1.1 additive blocks strictly
    for blk, val in extras.items():
        if blk == "brought_forward_losses":
            if not isinstance(val, list) or len(val) > 50:
                findings.append({"severity": "ERROR", "code": "BAD_TYPE", "field": blk, "message": "Expected array <= 50 items"})
                continue
            for idx, item in enumerate(val):
                p = f"{blk}[{idx}]"
                if _validate_dict_closed(item, ("assessment_year", "kind", "amount"), p, findings):
                    if not isinstance(item.get("assessment_year"), str) or not RE_AY.fullmatch(item["assessment_year"]):
                        findings.append({"severity": "ERROR", "code": "BAD_AY", "field": f"{p}.assessment_year", "message": "Bad AY"})
                    if item.get("kind") not in ("HP_LOSS", "STCL", "LTCL", "BUSINESS_NON_SPEC", "SPECULATIVE"):
                        findings.append({"severity": "ERROR", "code": "BAD_ENUM", "field": f"{p}.kind", "message": "Bad BF loss kind"})
                    _check_money_str(item.get("amount"), f"{p}.amount", findings)
            continue

        allowed = ADDITIVE_BLOCKS[blk]
        assert allowed is not None
        if not _validate_dict_closed(val, allowed, blk, findings):
            continue

        if blk == "capital_gains":
            for mf in ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112"):
                if mf in val:
                    _check_money_str(val[mf], f"{blk}.{mf}", findings, allow_neg=True)
            if "cg_property_count" in val:
                c = val["cg_property_count"]
                if isinstance(c, bool) or not isinstance(c, int) or c < 0 or c > 20:
                    findings.append({"severity": "ERROR", "code": "BAD_INT", "field": f"{blk}.cg_property_count", "message": "Bad count"})
        elif blk == "cg_exemptions_54":
            if val.get("section") not in ("54", "54EC", "54F"):
                findings.append({"severity": "ERROR", "code": "BAD_ENUM", "field": f"{blk}.section", "message": "Unsupported 54 section"})
            if "claimed_amount" in val:
                _check_money_str(val["claimed_amount"], f"{blk}.claimed_amount", findings)
        elif blk == "business_profession":
            if val.get("scheme") not in ("44AD", "44ADA", "44AE", "REGULAR", "TRADER_FNO"):
                findings.append({"severity": "ERROR", "code": "BAD_ENUM", "field": f"{blk}.scheme", "message": "Invalid business scheme"})
            for mf in ("gross_turnover_digital", "gross_turnover_cash"):
                if mf in val:
                    _check_money_str(val[mf], f"{blk}.{mf}", findings)
            for mf in ("declared_profit", "speculative_net"):
                if mf in val:
                    _check_money_str(val[mf], f"{blk}.{mf}", findings, allow_neg=True)
            if "opt_out_10iea" in val and not isinstance(val["opt_out_10iea"], bool):
                findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.opt_out_10iea", "message": "Expected boolean"})
        elif blk == "director_din_details":
            for bf in ("has_active_din", "unlisted_shares_held"):
                if bf in val and not isinstance(val[bf], bool):
                    findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.{bf}", "message": "Expected boolean"})
        elif blk == "salary_perquisites_ext":
            for mf in ("allowances_10_14", "perquisites_17_2", "gratuity_10_10", "leave_encashment_10_10aa", "rpf_contribution", "superannuation_contribution"):
                if mf in val:
                    _check_money_str(val[mf], f"{blk}.{mf}", findings)
            for bf in ("has_accretion_17_2_viia", "esop_or_rsu_claimed"):
                if bf in val and not isinstance(val[bf], bool):
                    findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.{bf}", "message": "Expected boolean"})
            if "free_meals" in val:
                fm = val["free_meals"]
                if _validate_dict_closed(fm, ("meal_count", "employer_cost_total", "employee_recovered", "is_tea_snacks_or_remote"), f"{blk}.free_meals", findings):
                    mc = fm.get("meal_count")
                    if isinstance(mc, bool) or not isinstance(mc, int) or mc < 0 or mc > MAX_ITEMS_MEAL_COUNT:
                        findings.append({"severity": "ERROR", "code": "BAD_INT", "field": f"{blk}.free_meals.meal_count", "message": f"Expected meal_count 0..{MAX_ITEMS_MEAL_COUNT}"})
                    for mf in ("employer_cost_total", "employee_recovered"):
                        if mf in fm:
                            _check_money_str(fm[mf], f"{blk}.free_meals.{mf}", findings)
                        else:
                            findings.append({"severity": "ERROR", "code": "MISSING_KEY", "field": f"{blk}.free_meals.{mf}", "message": f"Missing {mf}"})
                    if not isinstance(fm.get("is_tea_snacks_or_remote"), bool):
                        findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.free_meals.is_tea_snacks_or_remote", "message": "Expected boolean"})
            if "gift_vouchers" in val:
                gv = val["gift_vouchers"]
                if _validate_dict_closed(gv, ("non_cash_gift_value", "cash_gift_value"), f"{blk}.gift_vouchers", findings):
                    for mf in ("non_cash_gift_value", "cash_gift_value"):
                        if mf in gv:
                            _check_money_str(gv[mf], f"{blk}.gift_vouchers.{mf}", findings)
                        else:
                            findings.append({"severity": "ERROR", "code": "MISSING_KEY", "field": f"{blk}.gift_vouchers.{mf}", "message": f"Missing {mf}"})
            if "other_perquisites" in val:
                op = val["other_perquisites"]
                if not isinstance(op, list) or any(not isinstance(x, str) or not x.strip() for x in op):
                    findings.append({"severity": "ERROR", "code": "BAD_TYPE", "field": f"{blk}.other_perquisites", "message": "Expected list of non-empty strings"})
        elif blk == "salary_exemptions_ext":
            if "lta_details" in val:
                ld = val["lta_details"]
                if _validate_dict_closed(ld, ("lta_received", "actual_travel_fare_spent", "permissible_limit_fare", "within_india", "journey_count_in_block", "block_year_prior_claims_count", "block_label"), f"{blk}.lta_details", findings):
                    for mf in ("lta_received", "actual_travel_fare_spent", "permissible_limit_fare"):
                        if mf in ld:
                            _check_money_str(ld[mf], f"{blk}.lta_details.{mf}", findings)
                    if "within_india" in ld and not isinstance(ld["within_india"], bool):
                        findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.lta_details.within_india", "message": "Expected boolean"})
                    for inf, hi in (("journey_count_in_block", 20), ("block_year_prior_claims_count", 20)):
                        if inf in ld:
                            _check_int_range(ld[inf], 0, hi, f"{blk}.lta_details.{inf}", findings)
            if "gratuity_details" in val:
                gd = val["gratuity_details"]
                if _validate_dict_closed(gd, ("gratuity_received", "employee_category", "completed_years_service", "excess_months_service", "last_drawn_salary_basic_da", "prior_exempt_gratuity_claimed"), f"{blk}.gratuity_details", findings):
                    for mf in ("gratuity_received", "last_drawn_salary_basic_da", "prior_exempt_gratuity_claimed"):
                        if mf in gd:
                            _check_money_str(gd[mf], f"{blk}.gratuity_details.{mf}", findings)
                    if "employee_category" in gd and gd["employee_category"] not in ("GOVERNMENT", "COVERED_POGA", "NOT_COVERED"):
                        findings.append({"severity": "ERROR", "code": "BAD_ENUM", "field": f"{blk}.gratuity_details.employee_category", "message": "Invalid employee_category"})
                    if "completed_years_service" in gd:
                        _check_int_range(gd["completed_years_service"], 0, 70, f"{blk}.gratuity_details.completed_years_service", findings)
                    if "excess_months_service" in gd:
                        _check_int_range(gd["excess_months_service"], 0, 11, f"{blk}.gratuity_details.excess_months_service", findings)
            if "leave_encashment_details" in val:
                lv = val["leave_encashment_details"]
                if _validate_dict_closed(lv, ("leave_encashment_received", "is_government_employee", "on_retirement_or_separation", "completed_years_service", "unavailed_earned_leave_days", "ten_month_avg_salary", "prior_exempt_leave_encashment"), f"{blk}.leave_encashment_details", findings):
                    for mf in ("leave_encashment_received", "ten_month_avg_salary", "prior_exempt_leave_encashment"):
                        if mf in lv:
                            _check_money_str(lv[mf], f"{blk}.leave_encashment_details.{mf}", findings)
                    for bf in ("is_government_employee", "on_retirement_or_separation"):
                        if bf in lv and not isinstance(lv[bf], bool):
                            findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.leave_encashment_details.{bf}", "message": "Expected boolean"})
                    if "completed_years_service" in lv:
                        _check_int_range(lv["completed_years_service"], 0, 70, f"{blk}.leave_encashment_details.completed_years_service", findings)
                    if "unavailed_earned_leave_days" in lv:
                        _check_int_range(lv["unavailed_earned_leave_days"], 0, MAX_ITEMS_LEAVE_DAYS, f"{blk}.leave_encashment_details.unavailed_earned_leave_days", findings)
            if "commuted_pension_details" in val:
                cp = val["commuted_pension_details"]
                if _validate_dict_closed(cp, ("commuted_pension_received", "full_commutable_pension_value", "is_government_employee", "receives_gratuity"), f"{blk}.commuted_pension_details", findings):
                    for mf in ("commuted_pension_received", "full_commutable_pension_value"):
                        if mf in cp:
                            _check_money_str(cp[mf], f"{blk}.commuted_pension_details.{mf}", findings)
                    for bf in ("is_government_employee", "receives_gratuity"):
                        if bf in cp and not isinstance(cp[bf], bool):
                            findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.commuted_pension_details.{bf}", "message": "Expected boolean"})
            if "vrs_details" in val:
                vr = val["vrs_details"]
                if _validate_dict_closed(vr, ("vrs_compensation_received", "scheme_meets_rule_2ba", "prior_s10_10c_claimed"), f"{blk}.vrs_details", findings):
                    if "vrs_compensation_received" in vr:
                        _check_money_str(vr["vrs_compensation_received"], f"{blk}.vrs_details.vrs_compensation_received", findings)
                    for bf in ("scheme_meets_rule_2ba", "prior_s10_10c_claimed"):
                        if bf in vr and not isinstance(vr[bf], bool):
                            findings.append({"severity": "ERROR", "code": "BAD_BOOL", "field": f"{blk}.vrs_details.{bf}", "message": "Expected boolean"})
            if "form16_details" in val:
                f16 = val["form16_details"]
                if _validate_dict_closed(f16, ("salary_17_1", "perquisites_17_2", "profits_in_lieu_17_3", "tds_deducted", "employer_category", "certificate_ref"), f"{blk}.form16_details", findings):
                    for mf in ("salary_17_1", "perquisites_17_2", "profits_in_lieu_17_3", "tds_deducted"):
                        if mf in f16:
                            _check_money_str(f16[mf], f"{blk}.form16_details.{mf}", findings)
            if "employment_period" in val:
                ep = val["employment_period"]
                if _validate_dict_closed(ep, ("from_date", "to_date"), f"{blk}.employment_period", findings):
                    for df in ("from_date", "to_date"):
                        if df in ep:
                            _check_date_str(ep[df], f"{blk}.employment_period.{df}", findings)
        elif blk == "other_sources_ext":
            for mf in ("online_games_net", "deemed_dividend"):
                if mf in val:
                    _check_money_str(val[mf], f"{blk}.{mf}", findings)
            if "unmodelled_category" in val and val["unmodelled_category"] not in ("OTHER", "WINNINGS_115BBJ_ONLINE_GAMING", "IMMOVABLE_PROPERTY_GIFT"):
                findings.append({"severity": "ERROR", "code": "BAD_ENUM", "field": f"{blk}.unmodelled_category", "message": "Invalid unmodelled_category"})
        else:
            for k, mv in val.items():
                _check_money_str(mv, f"{blk}.{k}", findings)

    return findings
