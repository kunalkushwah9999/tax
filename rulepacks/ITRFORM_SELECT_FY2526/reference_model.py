"""ITRFORM_SELECT_FY2526 reference model (DRAFT_UNAPPROVED).

Determines legally eligible Indian Income Tax Return forms (ITR-1, ITR-2,
ITR-3, ITR-4) and recommends the minimum-complexity form for INDIVIDUAL
taxpayers in FY2025-26 (AY2026-27) under ITA_1961 + Rule 12.
Pure stdlib Decimal arithmetic, strict schema & JSON guards, zero floats.
"""

from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any


PACK_ID = "ITRFORM_SELECT_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
FORM_PRECEDENCE = ("ITR-1", "ITR-4", "ITR-2", "ITR-3")

CLAIMS_FALSE = {
    "approved": False,
    "ca_reviewed": False,
    "filing_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "production_ready": False,
    "public_release_authorized": False,
}

TOP_KEYS = {
    "period",
    "act",
    "regime",
    "total_income",
    "taxpayer",
    "income_profile",
    "disqualifiers",
    "readings",
}

TAXPAYER_KEYS = {"taxpayer_type", "residency"}

INCOME_PROFILE_REQUIRED_KEYS = {
    "has_salary_or_pension",
    "house_property_count",
    "has_capital_gains",
    "ltcg_112a_amount",
    "has_other_capital_gains",
    "has_other_sources",
    "has_lottery_or_horse_race",
    "has_vda_income",
    "has_business_or_profession",
    "business_mode",
    "agricultural_income",
}

INCOME_PROFILE_ALLOWED_KEYS = INCOME_PROFILE_REQUIRED_KEYS | {
    "vda_is_business",
    "business_turnover_or_receipts",
    "cash_receipts_within_5pct",
    "goods_carriages_count",
    "has_special_rate_115bbe",
}

DISQUALIFIER_REQUIRED_KEYS = {
    "is_company_director",
    "holds_unlisted_equity_shares",
    "has_foreign_assets",
    "has_foreign_income",
    "has_foreign_signing_authority",
    "has_brought_forward_loss",
    "has_carry_forward_loss",
    "has_deferred_esop_tax",
    "has_tds_194n",
}

DISQUALIFIER_ALLOWED_KEYS = DISQUALIFIER_REQUIRED_KEYS | {
    "loss_is_business_or_speculative",
    "has_tax_relief_u_s_90_90A_91",
}


class ItrSelectError(Exception):
    """Domain validation error mapping deterministically to SCOPE_BLOCKED."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _load_default_params() -> dict[str, Any]:
    raw = PARAMS_PATH.read_text(encoding="utf-8")
    return json.loads(raw, parse_float=Decimal)


def _get_param(params_doc: dict[str, Any], param_id: str) -> Any:
    if not isinstance(params_doc, dict) or "parameters" not in params_doc:
        raise ItrSelectError("INVALID_PARAMS", "Parameter file missing 'parameters'.")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or "value" not in entry:
        raise ItrSelectError("INVALID_PARAMS", f"Missing required parameter: {param_id}")
    return entry["value"]


def _get_reading_meta(params_doc: dict[str, Any], reading_id: str) -> dict[str, Any]:
    parameters = params_doc.get("parameters")
    if not isinstance(parameters, dict) or reading_id not in parameters:
        raise ItrSelectError("INVALID_PARAMS", f"Missing reading parameter: {reading_id}")
    entry = parameters[reading_id]
    if not isinstance(entry, dict) or "value" not in entry or "allowed_values" not in entry:
        raise ItrSelectError("INVALID_PARAMS", f"Malformed reading parameter: {reading_id}")
    return entry


def _envelope_blocked(reason_codes: list[str], message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "claims": dict(CLAIMS_FALSE),
        "results": None,
        "warnings": [],
        "reason_codes": reason_codes,
        "message": message,
    }


def _parse_money(value: Any, field: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str):
        raise ItrSelectError("INVALID_MONEY", f"{field} must be a 2-decimal string.")
    if len(value) > max_digits:
        raise ItrSelectError("DIGIT_LIMIT_EXCEEDED", f"{field} exceeds {max_digits} chars.")
    if not MONEY_RE.fullmatch(value):
        raise ItrSelectError("INVALID_MONEY_FORMAT", f"{field} must match strict 0.00 format.")
    dec = Decimal(value)
    if dec > max_abs:
        raise ItrSelectError("AMOUNT_EXCEEDS_MAX", f"{field} exceeds maximum supported amount.")
    return dec


def _parse_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ItrSelectError("INVALID_BOOLEAN", f"{field} must be boolean.")
    return value


MAX_INPUT_COUNT = 10000
MAX_INPUT_CARRIAGES = 1000


def _parse_nonneg_int(value: Any, field: str, max_val: int = MAX_INPUT_COUNT) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ItrSelectError("INVALID_INTEGER", f"{field} must be a strict non-negative integer.")
    if value < 0 or value > max_val:
        raise ItrSelectError("INTEGER_OUT_OF_RANGE", f"{field} out of supported range [0, {max_val}].")
    return value


def _check_depth(obj: Any, max_depth: int, cur: int = 1) -> None:
    if cur > max_depth:
        raise ItrSelectError("JSON_DEPTH_EXCEEDED", f"Structure depth exceeds {max_depth}.")
    if isinstance(obj, dict):
        for val in obj.values():
            _check_depth(val, max_depth, cur + 1)
    elif isinstance(obj, list):
        for item in obj:
            _check_depth(item, max_depth, cur + 1)


def _evaluate_forms(
    *,
    residency: str,
    total_income: Decimal,
    profile: dict[str, Any],
    disqualifiers: dict[str, Any],
    limits: dict[str, Any],
    rd_01_value: str,
    rd_02_value: str,
) -> dict[str, Any]:
    """Compute eligible/excluded ITR forms and recommended form cleanly."""
    hp_limit = 2 if rd_01_value == "TWO_HOUSE_PROPERTIES" else 1

    itr1_reasons: list[str] = []
    itr4_reasons: list[str] = []
    itr2_reasons: list[str] = []

    if residency not in limits["simplified_residencies"]:
        itr1_reasons.append("NOT_ORDINARILY_RESIDENT_OR_NR")
        itr4_reasons.append("NOT_ORDINARILY_RESIDENT_OR_NR")

    if total_income > limits["max_total_income"]:
        itr1_reasons.append("TOTAL_INCOME_ABOVE_50L")
        itr4_reasons.append("TOTAL_INCOME_ABOVE_50L")

    if profile["house_property_count"] > hp_limit:
        itr1_reasons.append("HOUSE_PROPERTIES_ABOVE_LIMIT")
        itr4_reasons.append("HOUSE_PROPERTIES_ABOVE_LIMIT")

    if profile["agricultural_income"] > limits["max_agro_income"]:
        itr1_reasons.append("AGRO_INCOME_ABOVE_5000")
        itr4_reasons.append("AGRO_INCOME_ABOVE_5000")

    if profile["has_other_capital_gains"]:
        itr1_reasons.append("OTHER_CAPITAL_GAINS_PRESENT")
        itr4_reasons.append("OTHER_CAPITAL_GAINS_PRESENT")
    elif profile["ltcg_112a_amount"] > limits["max_112a"]:
        itr1_reasons.append("LTCG_112A_ABOVE_125K")
        itr4_reasons.append("LTCG_112A_ABOVE_125K")

    if profile["has_lottery_or_horse_race"]:
        itr1_reasons.append("LOTTERY_OR_HORSE_RACE_115BB")
        itr4_reasons.append("LOTTERY_OR_HORSE_RACE_115BB")

    if profile["has_vda_income"]:
        itr1_reasons.append("VDA_INCOME_115BBH")
        itr4_reasons.append("VDA_INCOME_115BBH")
        if profile["vda_is_business"]:
            itr2_reasons.append("VDA_BUSINESS_REQUIRES_ITR3")

    if profile["has_special_rate_115bbe"]:
        itr1_reasons.append("SPECIAL_RATE_115BBE")
        itr4_reasons.append("SPECIAL_RATE_115BBE")

    for dq_field, reason in (
        ("is_company_director", "COMPANY_DIRECTOR"),
        ("holds_unlisted_equity_shares", "UNLISTED_EQUITY_SHARES"),
        ("has_foreign_assets", "FOREIGN_ASSETS"),
        ("has_foreign_income", "FOREIGN_INCOME"),
        ("has_foreign_signing_authority", "FOREIGN_SIGNING_AUTHORITY"),
        ("has_brought_forward_loss", "BROUGHT_FORWARD_LOSS"),
        ("has_carry_forward_loss", "CARRY_FORWARD_LOSS"),
        ("has_deferred_esop_tax", "DEFERRED_ESOP_TAX"),
        ("has_tax_relief_u_s_90_90A_91", "TAX_RELIEF_90_90A_91"),
    ):
        if disqualifiers[dq_field]:
            itr1_reasons.append(reason)
            itr4_reasons.append(reason)

    if disqualifiers["loss_is_business_or_speculative"]:
        itr2_reasons.append("BUSINESS_OR_SPECULATIVE_LOSS_REQUIRES_ITR3")

    if disqualifiers["has_tds_194n"]:
        itr1_reasons.append("TDS_194N_EXCLUDES_ITR1")
        if rd_02_value == "EXCLUDE_ITR4_FORCE_ITR3":
            itr4_reasons.append("TDS_194N_EXCLUDED_UNDER_READING")

    # Business / profession routing
    if profile["has_business_or_profession"]:
        itr1_reasons.append("BUSINESS_OR_PROFESSION_PRESENT")
        itr2_reasons.append("BUSINESS_OR_PROFESSION_PRESENT")
        bmode = profile["business_mode"]
        if bmode in limits["regular_only_modes"]:
            itr4_reasons.append(f"NON_PRESUMPTIVE_BUSINESS_MODE_{bmode}")
        elif bmode == "PRESUMPTIVE_44AD":
            cap = limits["44ad_digital"] if profile["cash_receipts_within_5pct"] else limits["44ad_std"]
            if profile["turnover"] > cap:
                itr4_reasons.append("TURNOVER_ABOVE_44AD_LIMIT")
        elif bmode == "PRESUMPTIVE_44ADA":
            cap = limits["44ada_digital"] if profile["cash_receipts_within_5pct"] else limits["44ada_std"]
            if profile["turnover"] > cap:
                itr4_reasons.append("RECEIPTS_ABOVE_44ADA_LIMIT")
        elif bmode == "PRESUMPTIVE_44AE":
            if profile["carriages"] > limits["44ae_max_carriages"]:
                itr4_reasons.append("CARRIAGES_ABOVE_44AE_LIMIT")
    else:
        itr4_reasons.append("NO_PRESUMPTIVE_BUSINESS_OR_PROFESSION")

    excluded_forms: dict[str, list[str]] = {}
    if itr1_reasons:
        excluded_forms["ITR-1"] = itr1_reasons
    if itr4_reasons:
        excluded_forms["ITR-4"] = itr4_reasons
    if itr2_reasons:
        excluded_forms["ITR-2"] = itr2_reasons

    eligible_forms = [form for form in FORM_PRECEDENCE if form not in excluded_forms]
    return {
        "recommended_form": eligible_forms[0],
        "eligible_forms": eligible_forms,
        "excluded_forms": excluded_forms,
    }


def _validate_and_parse(doc: Any, params_doc: dict[str, Any], readings: dict[str, Any] | None) -> dict[str, Any]:
    """Validate structure, types, parameter integrity, and domain invariants."""
    expected_period = _get_param(params_doc, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params_doc, "P_EXPECTED_ACT")
    allowed_regimes = set(_get_param(params_doc, "P_ALLOWED_REGIMES"))
    allowed_types = set(_get_param(params_doc, "P_ALLOWED_TAXPAYER_TYPES"))
    allowed_residencies = set(_get_param(params_doc, "P_ALLOWED_RESIDENCIES"))
    simplified_residencies = set(_get_param(params_doc, "L_SIMPLIFIED_ALLOWED_RESIDENCIES"))
    presumptive_modes = set(_get_param(params_doc, "L_PRESUMPTIVE_MODES"))
    regular_only_modes = set(_get_param(params_doc, "L_REGULAR_ONLY_BUSINESS_MODES"))
    all_business_modes = {"NONE"} | presumptive_modes | regular_only_modes

    max_bytes = int(_get_param(params_doc, "P_MAX_INPUT_BYTES"))
    if max_bytes <= 0:
        raise ItrSelectError("INVALID_PARAMS", "P_MAX_INPUT_BYTES must be positive.")
    quantum = str(_get_param(params_doc, "P_MONEY_QUANTUM"))
    if quantum != "0.01":
        raise ItrSelectError("INVALID_PARAMS", "Unsupported money quantum.")
    max_depth = int(_get_param(params_doc, "P_MAX_JSON_DEPTH"))
    max_digits = int(_get_param(params_doc, "P_MAX_DIGIT_CHARS"))
    max_abs_str = str(_get_param(params_doc, "P_MAX_ABS_AMOUNT"))
    max_abs = Decimal(max_abs_str)

    max_total_income = _parse_money(_get_param(params_doc, "L_ITR1_4_MAX_TOTAL_INCOME"), "L_ITR1_4_MAX_TOTAL_INCOME", max_abs, max_digits)
    max_agro_income = _parse_money(_get_param(params_doc, "L_ITR1_4_MAX_AGRO_INCOME"), "L_ITR1_4_MAX_AGRO_INCOME", max_abs, max_digits)
    max_112a = _parse_money(_get_param(params_doc, "L_ITR1_4_MAX_112A_LTCG"), "L_ITR1_4_MAX_112A_LTCG", max_abs, max_digits)
    lim_44ad_std = _parse_money(_get_param(params_doc, "L_44AD_MAX_TURNOVER_STD"), "L_44AD_MAX_TURNOVER_STD", max_abs, max_digits)
    lim_44ad_dig = _parse_money(_get_param(params_doc, "L_44AD_MAX_TURNOVER_DIGITAL"), "L_44AD_MAX_TURNOVER_DIGITAL", max_abs, max_digits)
    lim_44ada_std = _parse_money(_get_param(params_doc, "L_44ADA_MAX_RECEIPTS_STD"), "L_44ADA_MAX_RECEIPTS_STD", max_abs, max_digits)
    lim_44ada_dig = _parse_money(_get_param(params_doc, "L_44ADA_MAX_RECEIPTS_DIGITAL"), "L_44ADA_MAX_RECEIPTS_DIGITAL", max_abs, max_digits)
    lim_44ae = _parse_nonneg_int(_get_param(params_doc, "L_44AE_MAX_CARRIAGES"), "L_44AE_MAX_CARRIAGES", max_val=MAX_INPUT_CARRIAGES)

    rd01_meta = _get_reading_meta(params_doc, "RD-ITR-01")
    rd02_meta = _get_reading_meta(params_doc, "RD-ITR-02")

    if not isinstance(doc, dict):
        raise ItrSelectError("INVALID_INPUT", "Root input must be a JSON object.")
    _check_depth(doc, max_depth)

    unknown_top = sorted(set(doc.keys()) - TOP_KEYS)
    if unknown_top:
        raise ItrSelectError("UNKNOWN_FIELD", f"Unknown top-level field(s): {unknown_top}")

    for req in ("period", "act", "regime", "total_income", "taxpayer", "income_profile", "disqualifiers"):
        if req not in doc:
            raise ItrSelectError("MISSING_REQUIRED_FIELD", f"Missing required field: {req}")

    if doc["period"] != expected_period:
        raise ItrSelectError("UNSUPPORTED_PERIOD", f"Expected period {expected_period}.")
    if doc["act"] != expected_act:
        raise ItrSelectError("UNSUPPORTED_ACT", f"Expected act {expected_act}.")
    regime = doc["regime"]
    if not isinstance(regime, str) or regime not in allowed_regimes:
        raise ItrSelectError("INVALID_REGIME", f"Regime must be one of {sorted(allowed_regimes)}.")

    total_income = _parse_money(doc["total_income"], "total_income", max_abs, max_digits)

    tp = doc["taxpayer"]
    if not isinstance(tp, dict):
        raise ItrSelectError("INVALID_TAXPAYER", "taxpayer must be an object.")
    unknown_tp = sorted(set(tp.keys()) - TAXPAYER_KEYS)
    if unknown_tp:
        raise ItrSelectError("UNKNOWN_FIELD", f"Unknown taxpayer field(s): {unknown_tp}")
    for req in TAXPAYER_KEYS:
        if req not in tp:
            raise ItrSelectError("MISSING_REQUIRED_FIELD", f"Missing taxpayer.{req}")
    if tp["taxpayer_type"] not in allowed_types:
        raise ItrSelectError("UNSUPPORTED_TAXPAYER_TYPE", "Only INDIVIDUAL taxpayer is supported in M1.")
    residency = tp["residency"]
    if not isinstance(residency, str) or residency not in allowed_residencies:
        raise ItrSelectError("INVALID_RESIDENCY", f"residency must be one of {sorted(allowed_residencies)}.")

    ip = doc["income_profile"]
    if not isinstance(ip, dict):
        raise ItrSelectError("INVALID_INCOME_PROFILE", "income_profile must be an object.")
    unknown_ip = sorted(set(ip.keys()) - INCOME_PROFILE_ALLOWED_KEYS)
    if unknown_ip:
        raise ItrSelectError("UNKNOWN_FIELD", f"Unknown income_profile field(s): {unknown_ip}")
    for req in INCOME_PROFILE_REQUIRED_KEYS:
        if req not in ip:
            raise ItrSelectError("MISSING_REQUIRED_FIELD", f"Missing income_profile.{req}")

    dq = doc["disqualifiers"]
    if not isinstance(dq, dict):
        raise ItrSelectError("INVALID_DISQUALIFIERS", "disqualifiers must be an object.")
    unknown_dq = sorted(set(dq.keys()) - DISQUALIFIER_ALLOWED_KEYS)
    if unknown_dq:
        raise ItrSelectError("UNKNOWN_FIELD", f"Unknown disqualifiers field(s): {unknown_dq}")
    for req in DISQUALIFIER_REQUIRED_KEYS:
        if req not in dq:
            raise ItrSelectError("MISSING_REQUIRED_FIELD", f"Missing disqualifiers.{req}")

    has_salary = _parse_bool(ip["has_salary_or_pension"], "income_profile.has_salary_or_pension")
    hp_count = _parse_nonneg_int(ip["house_property_count"], "income_profile.house_property_count", max_val=100)
    has_cg = _parse_bool(ip["has_capital_gains"], "income_profile.has_capital_gains")
    ltcg_112a = _parse_money(ip["ltcg_112a_amount"], "income_profile.ltcg_112a_amount", max_abs, max_digits)
    has_other_cg = _parse_bool(ip["has_other_capital_gains"], "income_profile.has_other_capital_gains")
    has_other_sources = _parse_bool(ip["has_other_sources"], "income_profile.has_other_sources")
    has_lottery = _parse_bool(ip["has_lottery_or_horse_race"], "income_profile.has_lottery_or_horse_race")
    has_vda = _parse_bool(ip["has_vda_income"], "income_profile.has_vda_income")
    vda_is_biz = _parse_bool(ip.get("vda_is_business", False), "income_profile.vda_is_business")
    has_biz = _parse_bool(ip["has_business_or_profession"], "income_profile.has_business_or_profession")
    bmode = ip["business_mode"]
    if not isinstance(bmode, str) or bmode not in all_business_modes:
        raise ItrSelectError("INVALID_BUSINESS_MODE", f"Invalid business_mode: {bmode!r}")
    turnover = _parse_money(ip.get("business_turnover_or_receipts", "0.00"), "income_profile.business_turnover_or_receipts", max_abs, max_digits)
    cash_within_5pct = _parse_bool(ip.get("cash_receipts_within_5pct", False), "income_profile.cash_receipts_within_5pct")
    carriages = _parse_nonneg_int(ip.get("goods_carriages_count", 0), "income_profile.goods_carriages_count", max_val=MAX_INPUT_CARRIAGES)
    agro = _parse_money(ip["agricultural_income"], "income_profile.agricultural_income", max_abs, max_digits)
    has_115bbe = _parse_bool(ip.get("has_special_rate_115bbe", False), "income_profile.has_special_rate_115bbe")

    # Cross-field consistency invariants (D-ITR-02)
    if not has_cg and (ltcg_112a > Decimal("0.00") or has_other_cg):
        raise ItrSelectError("INCONSISTENT_CAPITAL_GAINS", "has_capital_gains=false conflicts with non-zero capital gain details.")
    if vda_is_biz and not has_vda:
        raise ItrSelectError("INCONSISTENT_VDA_PROFILE", "vda_is_business=true requires has_vda_income=true.")
    if has_biz and bmode == "NONE":
        raise ItrSelectError("INCONSISTENT_BUSINESS_PROFILE", "has_business_or_profession=true requires non-NONE business_mode.")
    if not has_biz and (bmode != "NONE" or turnover > Decimal("0.00") or carriages > 0):
        raise ItrSelectError("INCONSISTENT_BUSINESS_PROFILE", "has_business_or_profession=false conflicts with business mode/turnover/carriages.")
    if bmode == "PRESUMPTIVE_44AE" and carriages == 0:
        raise ItrSelectError("INCONSISTENT_BUSINESS_PROFILE", "PRESUMPTIVE_44AE requires goods_carriages_count >= 1.")

    parsed_dq = {
        "is_company_director": _parse_bool(dq["is_company_director"], "disqualifiers.is_company_director"),
        "holds_unlisted_equity_shares": _parse_bool(dq["holds_unlisted_equity_shares"], "disqualifiers.holds_unlisted_equity_shares"),
        "has_foreign_assets": _parse_bool(dq["has_foreign_assets"], "disqualifiers.has_foreign_assets"),
        "has_foreign_income": _parse_bool(dq["has_foreign_income"], "disqualifiers.has_foreign_income"),
        "has_foreign_signing_authority": _parse_bool(dq["has_foreign_signing_authority"], "disqualifiers.has_foreign_signing_authority"),
        "has_brought_forward_loss": _parse_bool(dq["has_brought_forward_loss"], "disqualifiers.has_brought_forward_loss"),
        "has_carry_forward_loss": _parse_bool(dq["has_carry_forward_loss"], "disqualifiers.has_carry_forward_loss"),
        "loss_is_business_or_speculative": _parse_bool(dq.get("loss_is_business_or_speculative", False), "disqualifiers.loss_is_business_or_speculative"),
        "has_deferred_esop_tax": _parse_bool(dq["has_deferred_esop_tax"], "disqualifiers.has_deferred_esop_tax"),
        "has_tds_194n": _parse_bool(dq["has_tds_194n"], "disqualifiers.has_tds_194n"),
        "has_tax_relief_u_s_90_90A_91": _parse_bool(dq.get("has_tax_relief_u_s_90_90A_91", False), "disqualifiers.has_tax_relief_u_s_90_90A_91"),
    }
    if parsed_dq["loss_is_business_or_speculative"] and not (parsed_dq["has_brought_forward_loss"] or parsed_dq["has_carry_forward_loss"]):
        raise ItrSelectError("INCONSISTENT_LOSS_PROFILE", "loss_is_business_or_speculative=true requires BF or CF loss flag.")

    # Resolve readings override hierarchy: arg -> doc['readings'] -> default param
    doc_readings = doc.get("readings")
    if doc_readings is not None and not isinstance(doc_readings, dict):
        raise ItrSelectError("INVALID_READINGS", "readings must be an object.")
    merged_readings = dict(doc_readings or {})
    if readings is not None:
        if not isinstance(readings, dict):
            raise ItrSelectError("INVALID_READINGS", "readings argument must be a dict.")
        merged_readings.update(readings)
    unknown_rds = sorted(set(merged_readings.keys()) - {"RD-ITR-01", "RD-ITR-02"})
    if unknown_rds:
        raise ItrSelectError("UNKNOWN_READING_ID", f"Unsupported reading ID(s): {unknown_rds}")

    rd_01 = merged_readings.get("RD-ITR-01", rd01_meta["value"])
    rd_02 = merged_readings.get("RD-ITR-02", rd02_meta["value"])
    if rd_01 not in rd01_meta["allowed_values"]:
        raise ItrSelectError("INVALID_READING_VALUE", f"Invalid RD-ITR-01 value: {rd_01!r}")
    if rd_02 not in rd02_meta["allowed_values"]:
        raise ItrSelectError("INVALID_READING_VALUE", f"Invalid RD-ITR-02 value: {rd_02!r}")

    return {
        "regime": regime,
        "residency": residency,
        "total_income": total_income,
        "has_salary": has_salary,
        "profile": {
            "house_property_count": hp_count,
            "has_capital_gains": has_cg,
            "ltcg_112a_amount": ltcg_112a,
            "has_other_capital_gains": has_other_cg,
            "has_other_sources": has_other_sources,
            "has_lottery_or_horse_race": has_lottery,
            "has_vda_income": has_vda,
            "vda_is_business": vda_is_biz,
            "has_business_or_profession": has_biz,
            "business_mode": bmode,
            "turnover": turnover,
            "cash_receipts_within_5pct": cash_within_5pct,
            "carriages": carriages,
            "agricultural_income": agro,
            "has_special_rate_115bbe": has_115bbe,
        },
        "disqualifiers": parsed_dq,
        "limits": {
            "simplified_residencies": simplified_residencies,
            "regular_only_modes": regular_only_modes,
            "presumptive_modes": presumptive_modes,
            "max_total_income": max_total_income,
            "max_agro_income": max_agro_income,
            "max_112a": max_112a,
            "44ad_std": lim_44ad_std,
            "44ad_digital": lim_44ad_dig,
            "44ada_std": lim_44ada_std,
            "44ada_digital": lim_44ada_dig,
            "44ae_max_carriages": lim_44ae,
        },
        "rd_01": rd_01,
        "rd_02": rd_02,
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Select eligible and recommended AY2026-27 ITR form(s) for an INDIVIDUAL."""
    try:
        params_doc = params if params is not None else _load_default_params()
        parsed = _validate_and_parse(doc, params_doc, readings)
    except ItrSelectError as exc:
        return _envelope_blocked([exc.code], exc.message)

    primary = _evaluate_forms(
        residency=parsed["residency"],
        total_income=parsed["total_income"],
        profile=parsed["profile"],
        disqualifiers=parsed["disqualifiers"],
        limits=parsed["limits"],
        rd_01_value=parsed["rd_01"],
        rd_02_value=parsed["rd_02"],
    )

    warnings: list[dict[str, Any]] = []
    reason_codes: list[str] = [f"RECOMMENDED_{primary['recommended_form'].replace('-', '')}"]

    # ADR-011 alternative reading checks (emit ORDER_DEPENDENT only when outcome differs)
    alt_rd01_val = "ONE_HOUSE_PROPERTY" if parsed["rd_01"] == "TWO_HOUSE_PROPERTIES" else "TWO_HOUSE_PROPERTIES"
    alt_rd01 = _evaluate_forms(
        residency=parsed["residency"],
        total_income=parsed["total_income"],
        profile=parsed["profile"],
        disqualifiers=parsed["disqualifiers"],
        limits=parsed["limits"],
        rd_01_value=alt_rd01_val,
        rd_02_value=parsed["rd_02"],
    )
    if alt_rd01["recommended_form"] != primary["recommended_form"]:
        warnings.append(
            {
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-ITR-01",
                "selected_reading": parsed["rd_01"],
                "alternative_reading": alt_rd01_val,
                "alternative_recommended_form": alt_rd01["recommended_form"],
                "note": "CBDT Notif 45/2026 two-house-property Rule 12 amendment sits at OFFICIAL_SUMMARY_READ / NEEDS_VERIFICATION.",
            }
        )
        reason_codes.append("ORDER_DEPENDENT_RD_ITR_01")

    alt_rd02_val = "EXCLUDE_ITR4_FORCE_ITR3" if parsed["rd_02"] == "ALLOW_ITR4_FOR_PRESUMPTIVE" else "ALLOW_ITR4_FOR_PRESUMPTIVE"
    alt_rd02 = _evaluate_forms(
        residency=parsed["residency"],
        total_income=parsed["total_income"],
        profile=parsed["profile"],
        disqualifiers=parsed["disqualifiers"],
        limits=parsed["limits"],
        rd_01_value=parsed["rd_01"],
        rd_02_value=alt_rd02_val,
    )
    if alt_rd02["recommended_form"] != primary["recommended_form"]:
        warnings.append(
            {
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-ITR-02",
                "selected_reading": parsed["rd_02"],
                "alternative_reading": alt_rd02_val,
                "alternative_recommended_form": alt_rd02["recommended_form"],
                "note": "Rule 12(1)(ca) treatment of s.194N TDS credit on presumptive ITR-4 sits at NEEDS_VERIFICATION.",
            }
        )
        reason_codes.append("ORDER_DEPENDENT_RD_ITR_02")

    has_biz = parsed["profile"]["has_business_or_profession"]
    form_10iea_relevant = bool(parsed["regime"] == "OLD" and has_biz)
    if form_10iea_relevant:
        warnings.append(
            {
                "code": "FORM_10IEA_CONTEXT_RELEVANT",
                "note": "OLD regime s.115BAC(6) opt-out with business/profession requires timely Form 10-IEA filing.",
            }
        )
        reason_codes.append("FORM_10IEA_CONTEXT_RELEVANT")

    order_dependent = any(w["code"] == "ORDER_DEPENDENT" for w in warnings)
    alt_forms = [
        w["alternative_recommended_form"]
        for w in warnings
        if w["code"] == "ORDER_DEPENDENT"
    ]

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "claims": dict(CLAIMS_FALSE),
        "results": {
            "recommended_form": primary["recommended_form"],
            "eligible_forms": primary["eligible_forms"],
            "excluded_forms": primary["excluded_forms"],
            "is_presumptive": primary["recommended_form"] == "ITR-4",
            "form_10iea_context_relevant": form_10iea_relevant,
            "order_dependent": order_dependent,
            "alternative_recommended_form": alt_forms[0] if alt_forms else None,
            "readings_applied": {
                "RD-ITR-01": parsed["rd_01"],
                "RD-ITR-02": parsed["rd_02"],
            },
        },
        "warnings": warnings,
        "reason_codes": reason_codes,
    }


compute = run


def run_json(
    raw_json: str | bytes,
    params: dict[str, Any] | None = None,
    readings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly decode raw JSON (no floats, NaN/Infinity, duplicate keys) and run."""
    try:
        params_doc = params if params is not None else _load_default_params()
        max_bytes = int(_get_param(params_doc, "P_MAX_INPUT_BYTES"))
    except ItrSelectError as exc:
        return _envelope_blocked([exc.code], exc.message)

    if isinstance(raw_json, bytes):
        if len(raw_json) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        try:
            text = raw_json.decode("utf-8")
        except UnicodeDecodeError:
            return _envelope_blocked(["INVALID_UTF8"], "Input bytes are not valid UTF-8.")
    elif isinstance(raw_json, str):
        encoded = raw_json.encode("utf-8")
        if len(encoded) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        text = raw_json
    else:
        return _envelope_blocked(["INVALID_INPUT"], "raw_json must be str or bytes.")

    def _reject_float(val: str) -> Any:
        raise ItrSelectError("FLOAT_NOT_ALLOWED", f"Float literal forbidden in strict JSON: {val}")

    def _reject_constant(val: str) -> Any:
        raise ItrSelectError("NON_FINITE_JSON_CONSTANT", f"Invalid JSON constant: {val}")

    def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ItrSelectError("DUPLICATE_KEY", f"Duplicate JSON object key rejected: {k}")
            out[k] = v
        return out

    try:
        doc = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
            object_pairs_hook=_no_duplicate_pairs,
        )
    except ItrSelectError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except (json.JSONDecodeError, RecursionError):
        return _envelope_blocked(["MALFORMED_JSON"], "Input is not valid strict JSON.")

    return run(doc, params=params_doc, readings=readings)


def from_return_input(return_input: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 + upstream context (total_income / business / CG detail) and evaluate."""
    if not isinstance(return_input, dict):
        return _envelope_blocked(["INVALID_RETURN_INPUT"], "return_input must be a dict.")

    period_obj = return_input.get("period")
    if not isinstance(period_obj, dict) or period_obj.get("income_fy") not in ("2025-26", "FY2025-26") or period_obj.get("act") != "ITA_1961":
        return _envelope_blocked(["UNSUPPORTED_PERIOD"], "RETURN_INPUT_V1 period must be ITA_1961 FY 2025-26.")

    tp = return_input.get("taxpayer")
    if not isinstance(tp, dict) or tp.get("type") != "INDIVIDUAL":
        return _envelope_blocked(["UNSUPPORTED_TAXPAYER_TYPE"], "Only INDIVIDUAL taxpayer is supported.")

    scr = return_input.get("screening")
    if not isinstance(scr, dict):
        return _envelope_blocked(["INVALID_RETURN_INPUT"], "Missing RETURN_INPUT_V1 screening object.")

    ctx = context or {}
    if "total_income" not in ctx:
        return _envelope_blocked(
            ["UPSTREAM_TOTAL_INCOME_REQUIRED"],
            "RETURN_INPUT_V1 omits computed total_income; pass context={'total_income': '...'}.",
        )

    has_biz = bool(scr.get("business_income"))
    has_cg = bool(scr.get("capital_gains"))
    if has_biz and "business_mode" not in ctx:
        return _envelope_blocked(
            ["INFORMATION_REQUIRED_FOR_FORM_SELECTION"],
            "business_income screening flag set without business_mode in context.",
        )
    if has_cg and "has_other_capital_gains" not in ctx and "ltcg_112a_amount" not in ctx:
        return _envelope_blocked(
            ["INFORMATION_REQUIRED_FOR_FORM_SELECTION"],
            "capital_gains screening flag set without ltcg_112a_amount / has_other_capital_gains in context.",
        )

    sal = return_input.get("salary", {})
    sal_amt = Decimal(sal.get("gross_salary", "0.00")) if isinstance(sal, dict) and isinstance(sal.get("gross_salary"), str) and MONEY_RE.fullmatch(sal.get("gross_salary")) else Decimal("0.00")
    os_obj = return_input.get("other_sources", {})
    os_fam = Decimal(os_obj.get("family_pension", "0.00")) if isinstance(os_obj, dict) and isinstance(os_obj.get("family_pension"), str) and MONEY_RE.fullmatch(os_obj.get("family_pension")) else Decimal("0.00")
    hp_list = return_input.get("house_properties", [])
    hp_cnt = len(hp_list) if isinstance(hp_list, list) else 0
    if scr.get("house_property_income") and hp_cnt == 0:
        hp_cnt = int(ctx.get("house_property_count", 1))

    norm_doc = {
        "period": "FY2025-26",
        "act": "ITA_1961",
        "regime": return_input.get("regime", "NEW"),
        "total_income": ctx["total_income"],
        "taxpayer": {
            "taxpayer_type": tp.get("type"),
            "residency": tp.get("residency", "ROR"),
        },
        "income_profile": {
            "has_salary_or_pension": bool(ctx.get("has_salary_or_pension", sal_amt > Decimal("0.00"))),
            "house_property_count": int(ctx.get("house_property_count", hp_cnt)),
            "has_capital_gains": has_cg,
            "ltcg_112a_amount": ctx.get("ltcg_112a_amount", "0.00"),
            "has_other_capital_gains": bool(ctx.get("has_other_capital_gains", False)),
            "has_other_sources": bool(ctx.get("has_other_sources", os_fam > Decimal("0.00") or bool(scr.get("family_pension")))),
            "has_lottery_or_horse_race": bool(scr.get("lottery_or_special_rate_income", False)),
            "has_vda_income": bool(scr.get("vda_income", False)),
            "vda_is_business": bool(ctx.get("vda_is_business", False)),
            "has_business_or_profession": has_biz,
            "business_mode": ctx.get("business_mode", "NONE"),
            "business_turnover_or_receipts": ctx.get("business_turnover_or_receipts", "0.00"),
            "cash_receipts_within_5pct": bool(ctx.get("cash_receipts_within_5pct", False)),
            "goods_carriages_count": int(ctx.get("goods_carriages_count", 0)),
            "agricultural_income": ctx.get("agricultural_income", "5001.00" if scr.get("agricultural_income") else "0.00"),
            "has_special_rate_115bbe": bool(ctx.get("has_special_rate_115bbe", False)),
        },
        "disqualifiers": {
            "is_company_director": bool(scr.get("company_director", False)),
            "holds_unlisted_equity_shares": bool(scr.get("unlisted_equity", False)),
            "has_foreign_assets": bool(scr.get("foreign_assets", False)),
            "has_foreign_income": bool(scr.get("foreign_income", False)),
            "has_foreign_signing_authority": bool(scr.get("foreign_signing_authority", False)),
            "has_brought_forward_loss": bool(scr.get("brought_forward_losses", False)),
            "has_carry_forward_loss": bool(scr.get("carry_forward_losses", False)),
            "loss_is_business_or_speculative": bool(ctx.get("loss_is_business_or_speculative", False)),
            "has_deferred_esop_tax": bool(scr.get("deferred_esop_tax", False)),
            "has_tds_194n": bool(scr.get("tds_194N", False)),
            "has_tax_relief_u_s_90_90A_91": bool(ctx.get("has_tax_relief_u_s_90_90A_91", scr.get("foreign_income", False))),
        },
    }
    return run(norm_doc)


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach ITR form metadata cleanly without mutating template ICI heads."""
    if template_ici is not None:
        return copy.deepcopy(template_ici)
    res = result.get("results") or {}
    return {
        "pack_id": PACK_ID,
        "recommended_form": res.get("recommended_form"),
        "eligible_forms": res.get("eligible_forms", []),
        "claims": dict(CLAIMS_FALSE),
    }
