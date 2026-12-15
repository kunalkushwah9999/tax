"""LIABILITY_FY2526 reference implementation (pack kind RULES) - milestone M1 core.

Owner DEV-04. Status DRAFT_UNAPPROVED; nothing here is approved, verified or filing-ready.
Computes, for a resident individual under the 1961 Act for the financial year ending 31 March 2026, the tax liability from an ICI 0.1 document:
rounding of total income (R-LIAB-04), slab tax (R-LIAB-06/07), rebate and marginal relief (R-LIAB-08/09/10),
cess (R-LIAB-12), rounding of the liability (R-LIAB-13) and a comparison of two regimes (R-LIAB-14).
Anything outside the milestone scope returns SCOPE_BLOCKED (R-LIAB-02); malformed input raises PackInputError (R-LIAB-01).

Standard library only; no network; no I/O inside compute(). Every legal number is read ONCE, at import time,
from rules.json in this folder (rule parameters); nothing legal is hard-coded in this file.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, localcontext
from pathlib import Path
from typing import Any


def _load_ici_check() -> Any:
    existing = sys.modules.get("ici_check")
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location("ici_check", Path(__file__).with_name("ici_check.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ici_check"] = mod
    spec.loader.exec_module(mod)
    return mod


_ici_mod = _load_ici_check()
PackInputError = _ici_mod.PackInputError
validate = _ici_mod.validate

PACK_ID = "LIABILITY_FY2526"
PACK_VERSION = "0.1.0"
_RULES_FILE = Path(__file__).resolve().parent / "rules.json"


def _read_parameters() -> dict[str, Any]:
    """Collect the value of every parameter of every rule in rules.json (names are unique)."""
    with _RULES_FILE.open("r", encoding="utf-8") as handle:
        rules = json.load(handle, parse_float=Decimal)
    return {name: entry["value"] for rule in rules for name, entry in rule["parameters"].items()}


_PARAMS = _read_parameters()
Slab = tuple[Decimal, Decimal | None, Decimal]


def _table(name: str) -> tuple[Slab, ...]:
    return tuple((Decimal(row["lower"]), None if row["upper"] is None else Decimal(row["upper"]), Decimal(row["rate_percent"])) for row in _PARAMS[name])


_NEW_SLABS = _table("new_regime_slabs")
_OLD_SLABS = {"BELOW_60": _table("old_regime_slabs_below_60"), "SENIOR": _table("old_regime_slabs_senior"), "SUPER_SENIOR": _table("old_regime_slabs_super_senior")}
_NEW_REBATE_LIMIT = Decimal(_PARAMS["new_rebate_income_limit"])
_NEW_REBATE_MAX = Decimal(_PARAMS["new_rebate_max"])
_OLD_REBATE_LIMIT = Decimal(_PARAMS["old_rebate_income_limit"])
_OLD_REBATE_MAX = Decimal(_PARAMS["old_rebate_max"])
_CESS_PERCENT = Decimal(_PARAMS["cess_rate_percent"])
_SURCHARGE_FREE_LIMIT = Decimal(_PARAMS["surcharge_free_limit"])
_SUPPORTED_ACT: str = _PARAMS["supported_act"]
_SUPPORTED_FY: str = _PARAMS["supported_income_fy"]
_SUPPORTED_RESIDENCIES: tuple[str, ...] = tuple(_PARAMS["supported_residencies"])
_TI_STEP = Decimal(_PARAMS["total_income_rounding_step"])
_TI_UP_FROM = Decimal(_PARAMS["total_income_round_up_from_last_figure"])
_TAX_STEP = Decimal(_PARAMS["tax_rounding_step"])
_TAX_UP_FROM = Decimal(_PARAMS["tax_round_up_from_last_figure"])
_HUNDRED = Decimal(100)
_ZERO = Decimal("0")
_SCOPE_ORDER = ("PERIOD_NOT_SUPPORTED", "RESIDENCY_NOT_SUPPORTED", "SET_OFF_REQUIRED", "SPECIAL_RATE_INCOME_NOT_IN_M1",
                "AGRICULTURAL_INCOME_NOT_IN_M1", "SURCHARGE_RANGE_NOT_IN_M1")


def _money(value: Decimal) -> str:
    """Two-decimal rupee string. Every amount here is a multiple of 0.02, so no paise are ever rounded away."""
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def round_off(amount: Decimal, step: Decimal, round_up_from: Decimal) -> Decimal:
    """Sections 288A / 288B (R-LIAB-04, R-LIAB-13): ignore paise, then round to a multiple of `step`; a last figure
    of `round_up_from` or more goes up to the next multiple, a smaller one goes down to the previous multiple."""
    whole = amount.to_integral_value(rounding=ROUND_DOWN)
    remainder = whole % step
    if remainder >= round_up_from:
        return whole - remainder + step
    return whole - remainder


def slab_tax(table: tuple[Slab, ...], income: Decimal) -> Decimal:
    """R-LIAB-06 / R-LIAB-07: sum of rate x the part of income that falls inside each slab."""
    tax = _ZERO
    for lower, upper, rate in table:
        if income <= lower:
            break
        top = income if upper is None else min(income, upper)
        tax += (top - lower) * rate / _HUNDRED
    return tax


def _head_sum(heads: dict[str, Any]) -> Decimal:
    """R-LIAB-03: the normal-rate head amounts."""
    amounts = (heads["salary"]["net"], heads["house_property"]["net"], heads["business_profession"]["net"],
               heads["business_profession"]["speculative_net"], heads["capital_gains"]["normal_rate"], heads["other_sources"]["normal_rate"])
    return sum((Decimal(a) for a in amounts), _ZERO)


def _scope_reasons(case: dict[str, Any], blocks: dict[str, dict[str, Any]]) -> dict[str, str]:
    """R-LIAB-02 reasons that can be seen without computing; code -> explanation."""
    found: dict[str, str] = {}
    period = case["period"]
    if period["act"] != _SUPPORTED_ACT or period["income_fy"] != _SUPPORTED_FY:
        found["PERIOD_NOT_SUPPORTED"] = f"act {period['act']} and income year {period['income_fy']} are not {_SUPPORTED_ACT} {_SUPPORTED_FY}"
    if case["taxpayer"]["residency"] not in _SUPPORTED_RESIDENCIES:
        found["RESIDENCY_NOT_SUPPORTED"] = f"residency {case['taxpayer']['residency']} is not one of {list(_SUPPORTED_RESIDENCIES)}"
    for regime, block in blocks.items():
        heads = block["heads"]
        if any(Decimal(v) < 0 for v in (heads["house_property"]["net"], heads["business_profession"]["net"], heads["business_profession"]["speculative_net"])):
            found.setdefault("SET_OFF_REQUIRED", f"{regime}: a signed head is negative (a loss before set-off)")
        for bucket in heads["capital_gains"]["special"] + heads["other_sources"]["special"]:
            if Decimal(bucket["amount"]) != 0:
                found.setdefault("SPECIAL_RATE_INCOME_NOT_IN_M1", f"{regime}: special-rate bucket {bucket['bucket']} has a non-zero amount")
        if Decimal(block["exempt_income_for_rate"]["agricultural"]) != 0:
            found.setdefault("AGRICULTURAL_INCOME_NOT_IN_M1", f"{regime}: agricultural income is non-zero")
    return found


def _regime_block(regime: str, category: str, block: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """Compute one regime. Returns (result, workings, warning codes)."""
    gross = _head_sum(block["heads"])
    deductions = Decimal(block["deductions"]["chapter_via_allowed"])
    clamped = deductions > gross
    before = max(_ZERO, gross - deductions)
    rounded_income = round_off(before, _TI_STEP, _TI_UP_FROM)
    label = "NEW" if regime == "NEW" else f"OLD_{category}"
    table = _NEW_SLABS if regime == "NEW" else _OLD_SLABS[category]
    tax = slab_tax(table, rounded_income)
    rebate = _ZERO
    relief = _ZERO
    if regime == "NEW":
        if rounded_income <= _NEW_REBATE_LIMIT:
            rebate = min(tax, _NEW_REBATE_MAX)
        else:
            relief = max(_ZERO, tax - (rounded_income - _NEW_REBATE_LIMIT))
    elif rounded_income <= _OLD_REBATE_LIMIT:
        rebate = min(tax, _OLD_REBATE_MAX)
    after = tax - rebate - relief
    surcharge = _ZERO
    cess = (after + surcharge) * _CESS_PERCENT / _HUNDRED
    liability = after + surcharge + cess
    rounded_liability = round_off(liability, _TAX_STEP, _TAX_UP_FROM)
    result = {
        "gross_total_income": _money(gross), "chapter_via_deductions": _money(deductions),
        "total_income_before_rounding": _money(before), "total_income_rounded": _money(rounded_income),
        "slab_table": label, "tax_on_normal_income": _money(tax), "tax_on_special_rate": [],
        "rebate_87a": _money(rebate), "marginal_relief": _money(relief), "tax_after_rebate": _money(after),
        "surcharge": _money(surcharge), "cess": _money(cess),
        "tax_liability_before_rounding": _money(liability), "tax_liability_rounded": _money(rounded_liability),
    }
    workings = [
        {"step": f"L-{regime}-01", "rule_id": "R-LIAB-03", "text": f"{regime}: gross total income from the normal-rate heads", "values": {"gross_total_income": result["gross_total_income"]}},
        {"step": f"L-{regime}-02", "rule_id": "R-LIAB-03", "text": f"{regime}: Chapter VI-A deductions supplied and total income before rounding" + (" (clamped at zero)" if clamped else ""),
         "values": {"deductions": result["chapter_via_deductions"], "total_income_before_rounding": result["total_income_before_rounding"]}},
        {"step": f"L-{regime}-03", "rule_id": "R-LIAB-04", "text": f"{regime}: total income rounded under section 288A", "values": {"before": result["total_income_before_rounding"], "rounded": result["total_income_rounded"]}},
        {"step": f"L-{regime}-04", "rule_id": "R-LIAB-06" if regime == "NEW" else "R-LIAB-07", "text": f"{regime}: slab tax using table {label}", "values": {"total_income": result["total_income_rounded"], "tax": result["tax_on_normal_income"]}},
        {"step": f"L-{regime}-05", "rule_id": "R-LIAB-08" if regime == "NEW" else "R-LIAB-10", "text": f"{regime}: rebate under 87A and marginal relief", "values": {"rebate": result["rebate_87a"], "marginal_relief": result["marginal_relief"], "tax_after": result["tax_after_rebate"]}},
        {"step": f"L-{regime}-06", "rule_id": "R-LIAB-12", "text": f"{regime}: surcharge (none in M1) and health and education cess", "values": {"surcharge": result["surcharge"], "cess": result["cess"]}},
        {"step": f"L-{regime}-07", "rule_id": "R-LIAB-13", "text": f"{regime}: tax liability rounded under section 288B", "values": {"before": result["tax_liability_before_rounding"], "rounded": result["tax_liability_rounded"]}},
    ]
    return result, workings, (["DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME"] if clamped else [])


def _comparison(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """R-LIAB-14: arithmetic comparison of the two rounded liabilities."""
    a, b = Decimal(new["tax_liability_rounded"]), Decimal(old["tax_liability_rounded"])
    difference = abs(a - b)
    cheaper = "EQUAL" if a == b else ("NEW" if a < b else "OLD")
    explanation = [
        f"Tax liability after rounding: NEW {_money(a)}, OLD {_money(b)}.",
        "Both regimes give the same figure." if cheaper == "EQUAL" else f"The {cheaper} regime gives the lower figure by {_money(difference)}.",
        f"Total income after rounding: NEW {new['total_income_rounded']}, OLD {old['total_income_rounded']}.",
        f"Chapter VI-A deductions subtracted: NEW {new['chapter_via_deductions']}, OLD {old['chapter_via_deductions']}.",
        f"Rebate under section 87A: NEW {new['rebate_87a']}, OLD {old['rebate_87a']}; marginal relief: NEW {new['marginal_relief']}, OLD {old['marginal_relief']}.",
        "This is arithmetic on the supplied figures only; it is not advice.",
    ]
    return {"cheaper": cheaper, "difference": _money(difference), "explanation": explanation}


def _envelope(status: str, results: Any, workings: list[dict[str, Any]], warnings: list[dict[str, str]], scope_blocked: Any) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": status, "results": results, "workings": workings,
            "warnings": warnings, "scope_blocked": scope_blocked}


def compute(case: dict[str, Any]) -> dict[str, Any]:
    """Pure, deterministic. Input: an ICI 0.1 document (DUAL or SINGLE). Output: the STANDARDS section 4 envelope."""
    if not isinstance(case, dict):
        raise PackInputError("NOT_AN_OBJECT", "$", "an ICI document must be a JSON object")
    findings = validate(case)
    errors = [f for f in findings if f["severity"] == "ERROR"]
    if errors:
        raise PackInputError(errors[0]["code"], errors[0]["field"], errors[0]["message"])
    warnings = [{"code": f["code"], "text": f"{f['field']}: {f['message']}"} for f in findings if f["severity"] == "WARNING" and f["code"] not in ("SET_OFF_PENDING",)]
    blocks = {"NEW": case["by_regime"]["NEW"], "OLD": case["by_regime"]["OLD"]} if "by_regime" in case else {case["regime"]: case}
    reasons = _scope_reasons(case, blocks)
    category = case["taxpayer"]["age_category"]
    with localcontext() as context:
        context.prec = 28
        results: dict[str, Any] = {}
        workings: list[dict[str, Any]] = []
        if not reasons:
            for regime, block in blocks.items():
                result, steps, codes = _regime_block(regime, category, block)
                if Decimal(result["total_income_rounded"]) > _SURCHARGE_FREE_LIMIT:
                    reasons["SURCHARGE_RANGE_NOT_IN_M1"] = f"{regime}: rounded total income {result['total_income_rounded']} is above {_money(_SURCHARGE_FREE_LIMIT)}; surcharge is milestone M2"
                results[regime] = result
                workings += steps
                warnings += [{"code": c, "text": f"{regime}: Chapter VI-A deductions exceed gross total income; total income clamped at zero"} for c in codes]
    if reasons:
        ordered = [code for code in _SCOPE_ORDER if code in reasons]
        blocked = {"code": ordered[0], "reasons": [f"{code}: {reasons[code]}" for code in ordered]}
        return _envelope("SCOPE_BLOCKED", None, [], warnings, blocked)
    results["regime_comparison"] = _comparison(results["NEW"], results["OLD"]) if "by_regime" in case else None
    if results["regime_comparison"] is not None:
        workings.append({"step": "L-CMP-01", "rule_id": "R-LIAB-14", "text": "Comparison of the two rounded liabilities",
                         "values": {"cheaper": results["regime_comparison"]["cheaper"], "difference": results["regime_comparison"]["difference"]}})
    return _envelope("CALCULATED_UNAPPROVED", results, workings, warnings, None)
