"""PRES_FY2526 presumptive business & profession income model (DRAFT_UNAPPROVED).

Computes deemed presumptive income under ss.44AD, 44ADA, and 44AE of the
Income-tax Act, 1961 for INDIVIDUAL taxpayers in FY2025-26 (AY2026-27).
Pure stdlib Decimal & Fraction arithmetic, strict schema & JSON guards,
zero floats.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import re
from typing import Any


PACK_ID = "PRES_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_ITEMS_VEHICLES = 1000
FY_START_YEAR = int(PARAMS_PATH.stem[2:6])
MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")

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
    "taxpayer",
    "scheme",
    "digital_receipts",
    "cash_receipts",
    "declared_profit",
    "vehicles",
    "max_vehicles_owned_during_year",
    "opt_out",
    "opted_out_prior_5y",
    "excluded_business_44ad_6",
    "readings",
}

TAXPAYER_KEYS = {"taxpayer_type", "residency"}
VEHICLE_KEYS = {"id", "vehicle_kind", "gross_vehicle_weight_tons", "months_owned", "declared_income"}


class PresumptiveError(Exception):
    """Domain validation error mapping deterministically to SCOPE_BLOCKED."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _load_default_params() -> dict[str, Any]:
    return json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal)


def _get_param(params_doc: dict[str, Any], param_id: str) -> Any:
    if not isinstance(params_doc, dict) or "parameters" not in params_doc:
        raise PresumptiveError("INVALID_PARAMS", "Parameter file missing 'parameters'.")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or "value" not in entry:
        raise PresumptiveError("INVALID_PARAMS", f"Missing required parameter: {param_id}")
    return entry["value"]


def _get_reading_meta(params_doc: dict[str, Any], reading_id: str) -> dict[str, Any]:
    parameters = params_doc.get("parameters")
    if not isinstance(parameters, dict) or reading_id not in parameters:
        raise PresumptiveError("INVALID_PARAMS", f"Missing reading parameter: {reading_id}")
    entry = parameters[reading_id]
    if not isinstance(entry, dict) or "value" not in entry or "allowed_values" not in entry:
        raise PresumptiveError("INVALID_PARAMS", f"Malformed reading parameter: {reading_id}")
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
        "workings": {"steps": [], "alternative_total": None},
        "warnings": [],
        "scope_blocked": [{"code": c, "message": message} for c in reason_codes],
        "reason_codes": reason_codes,
        "message": message,
    }


def _parse_money(value: Any, field: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str):
        raise PresumptiveError("INVALID_MONEY", f"{field} must be a 2-decimal string.")
    if len(value) > max_digits:
        raise PresumptiveError("DIGIT_LIMIT_EXCEEDED", f"{field} exceeds {max_digits} chars.")
    if not MONEY_RE.fullmatch(value):
        raise PresumptiveError("INVALID_MONEY_FORMAT", f"{field} must match strict 0.00 format.")
    dec = Decimal(value)
    if dec > max_abs:
        raise PresumptiveError("AMOUNT_EXCEEDS_MAX", f"{field} exceeds max amount.")
    return dec


def _parse_rate_frac(value: Any, name: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, str):
        raise PresumptiveError("INVALID_PARAMS", f"Rate {name} must be decimal string.")
    try:
        dec = Decimal(value)
    except Exception as exc:  # noqa: BLE001
        raise PresumptiveError("INVALID_PARAMS", f"Invalid decimal parameter {name}.") from exc
    if dec < 0:
        raise PresumptiveError("INVALID_PARAMS", f"Negative parameter {name}.")
    return Fraction(dec)


def _parse_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise PresumptiveError("INVALID_BOOLEAN", f"{field} must be boolean.")
    return value


def _parse_int(value: Any, field: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PresumptiveError("INVALID_INTEGER", f"{field} must be integer.")
    if value < lo or value > hi:
        raise PresumptiveError("INTEGER_OUT_OF_RANGE", f"{field} must be in [{lo}, {hi}].")
    return value


def _check_depth(obj: Any, max_depth: int, cur: int = 1) -> None:
    if cur > max_depth:
        raise PresumptiveError("JSON_DEPTH_EXCEEDED", f"Structure depth exceeds {max_depth}.")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, max_depth, cur + 1)
    elif isinstance(obj, list):
        for item in obj:
            _check_depth(item, max_depth, cur + 1)


def _fmt(dec: Decimal) -> str:
    return f"{dec.quantize(Decimal('0.01')):.2f}"


def _quantize_frac(val: Fraction, mode: str) -> Decimal:
    """Quantize exact non-negative Fraction to 2-decimal paise under ROUND_HALF_UP or CEILING_PAISE."""
    scaled = val * 100
    num, den = scaled.numerator, scaled.denominator
    if mode == "CEILING_PAISE":
        paise = (num + den - 1) // den
    else:
        paise = (2 * num + den) // (2 * den)
    return Decimal(paise) / Decimal(100)


def _ceil_fraction_unit(val: Fraction) -> Fraction:
    """Round a positive Fraction up to whole integer units cleanly."""
    num, den = val.numerator, val.denominator
    return Fraction((num + den - 1) // den)


def _compute_core(parsed: dict[str, Any], rd01: str, rd02: str) -> dict[str, Any]:
    scheme = parsed["scheme"]
    p = parsed["params"]
    declared_top = parsed["declared_profit"]
    steps: list[dict[str, Any]] = []

    if scheme in ("44AD", "44ADA"):
        digital = parsed["digital_receipts"]
        cash = parsed["cash_receipts"]
        total = digital + cash
        cash_share_frac = Fraction(cash) / Fraction(total) if total > 0 else Fraction(0)
        is_enhanced = total > 0 and cash_share_frac <= p["cash_share_limit"]

        if scheme == "44AD":
            ceiling = p["44ad_digital_max"] if is_enhanced else p["44ad_std_max"]
            if total > ceiling:
                raise PresumptiveError("TURNOVER_ABOVE_LIMIT", f"s.44AD turnover {total:.2f} exceeds {ceiling:.2f}.")
            floor_frac = Fraction(digital) * p["44ad_digital_rate"] + Fraction(cash) * p["44ad_cash_rate"]
        else:
            ceiling = p["44ada_digital_max"] if is_enhanced else p["44ada_std_max"]
            if total > ceiling:
                raise PresumptiveError("TURNOVER_ABOVE_LIMIT", f"s.44ADA receipts {total:.2f} exceeds {ceiling:.2f}.")
            floor_frac = Fraction(total) * p["44ada_rate"]

        floor_dec = _quantize_frac(floor_frac, rd01)
        if declared_top is not None and declared_top < floor_dec:
            raise PresumptiveError(
                "PRESUMPTIVE_EXIT_NOT_MODELLED",
                f"declared_profit {declared_top:.2f} below statutory {scheme} floor {floor_dec:.2f}.",
            )
        final_dec = declared_top if (declared_top is not None and declared_top > floor_dec) else floor_dec
        steps.append(
            {
                "step_id": f"W-PRES-{scheme}",
                "scheme": scheme,
                "digital_receipts": _fmt(digital),
                "cash_receipts": _fmt(cash),
                "gross_turnover": _fmt(total),
                "cash_share_within_5pct": is_enhanced,
                "applicable_ceiling": _fmt(ceiling),
                "deemed_floor": _fmt(floor_dec),
                "declared_profit": _fmt(declared_top) if declared_top is not None else None,
                "business_net": _fmt(final_dec),
            }
        )
        return {
            "net": final_dec,
            "deemed_floor": floor_dec,
            "gross_turnover": total,
            "ceiling": ceiling,
            "cash_within_5pct": is_enhanced,
            "steps": steps,
        }

    # Scheme 44AE (goods carriages)
    vehicles = parsed["vehicles"]
    max_owned = max(len(vehicles), parsed["max_vehicles_owned"])
    if max_owned > p["44ae_max_carriages"]:
        raise PresumptiveError("TURNOVER_ABOVE_LIMIT", f"Owned carriages {max_owned} exceed s.44AE max {p['44ae_max_carriages']}.")

    total_floor_frac = Fraction(0)
    total_vehicle_net = Decimal("0.00")
    for idx, veh in enumerate(vehicles, start=1):
        months = veh["months_owned"]
        if veh["vehicle_kind"] == "HEAVY":
            gvw = Fraction(veh["gvw_tons"])
            eff_tons = _ceil_fraction_unit(gvw) if rd02 == "CEIL_WHOLE_TON" else gvw
            v_floor_frac = eff_tons * p["44ae_heavy_rate"] * months
        else:
            v_floor_frac = p["44ae_light_rate"] * months
        v_floor_dec = _quantize_frac(v_floor_frac, rd01)
        total_floor_frac += v_floor_frac
        v_decl = veh["declared_income"]
        if v_decl is not None and v_decl < v_floor_dec:
            raise PresumptiveError(
                "PRESUMPTIVE_EXIT_NOT_MODELLED",
                f"Vehicle {veh['id']} declared_income below s.44AE floor {v_floor_dec:.2f}.",
            )
        v_used = v_decl if (v_decl is not None and v_decl > v_floor_dec) else v_floor_dec
        total_vehicle_net += v_used
        steps.append(
            {
                "step_id": f"W-PRES-44AE-{idx}",
                "vehicle_id": veh["id"],
                "vehicle_kind": veh["vehicle_kind"],
                "months_owned": months,
                "deemed_floor": _fmt(v_floor_dec),
                "income_counted": _fmt(v_used),
            }
        )

    agg_floor_dec = _quantize_frac(total_floor_frac, rd01)
    eff_net = max(total_vehicle_net, agg_floor_dec)
    if declared_top is not None:
        if declared_top < eff_net:
            raise PresumptiveError(
                "PRESUMPTIVE_EXIT_NOT_MODELLED",
                f"declared_profit {declared_top:.2f} below s.44AE floor {eff_net:.2f}.",
            )
        if declared_top > eff_net:
            eff_net = declared_top

    return {
        "net": eff_net,
        "deemed_floor": agg_floor_dec,
        "gross_turnover": Decimal("0.00"),
        "ceiling": Decimal(p["44ae_max_carriages"]),
        "cash_within_5pct": False,
        "steps": steps,
    }


def _validate_and_parse(doc: Any, params_doc: dict[str, Any], readings: dict[str, Any] | None) -> dict[str, Any]:
    expected_period = _get_param(params_doc, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params_doc, "P_EXPECTED_ACT")
    allowed_regimes = set(_get_param(params_doc, "P_ALLOWED_REGIMES"))
    allowed_types = set(_get_param(params_doc, "P_ALLOWED_TAXPAYER_TYPES"))
    allowed_res = set(_get_param(params_doc, "P_ALLOWED_RESIDENCIES"))
    pres_res_only = set(_get_param(params_doc, "L_44AD_44ADA_RESIDENT_ONLY"))
    itr4_res_only = set(_get_param(params_doc, "L_ITR4_RESIDENCIES"))

    max_bytes = _parse_int(_get_param(params_doc, "P_MAX_INPUT_BYTES"), "P_MAX_INPUT_BYTES", 1, 10485760)
    quantum = str(_get_param(params_doc, "P_MONEY_QUANTUM"))
    if quantum != "0.01":
        raise PresumptiveError("INVALID_PARAMS", "Unsupported money quantum.")
    max_depth = _parse_int(_get_param(params_doc, "P_MAX_JSON_DEPTH"), "P_MAX_JSON_DEPTH", 2, 64)
    max_digits = _parse_int(_get_param(params_doc, "P_MAX_DIGIT_CHARS"), "P_MAX_DIGIT_CHARS", 8, 256)
    max_abs = Decimal(str(_get_param(params_doc, "P_MAX_ABS_AMOUNT")))

    p_map = {
        "44ad_digital_rate": _parse_rate_frac(_get_param(params_doc, "L_44AD_DIGITAL_RATE"), "L_44AD_DIGITAL_RATE"),
        "44ad_cash_rate": _parse_rate_frac(_get_param(params_doc, "L_44AD_CASH_RATE"), "L_44AD_CASH_RATE"),
        "44ad_std_max": _parse_money(_get_param(params_doc, "L_44AD_MAX_TURNOVER_STD"), "L_44AD_MAX_TURNOVER_STD", max_abs, max_digits),
        "44ad_digital_max": _parse_money(_get_param(params_doc, "L_44AD_MAX_TURNOVER_DIGITAL"), "L_44AD_MAX_TURNOVER_DIGITAL", max_abs, max_digits),
        "44ada_rate": _parse_rate_frac(_get_param(params_doc, "L_44ADA_RATE"), "L_44ADA_RATE"),
        "44ada_std_max": _parse_money(_get_param(params_doc, "L_44ADA_MAX_RECEIPTS_STD"), "L_44ADA_MAX_RECEIPTS_STD", max_abs, max_digits),
        "44ada_digital_max": _parse_money(_get_param(params_doc, "L_44ADA_MAX_RECEIPTS_DIGITAL"), "L_44ADA_MAX_RECEIPTS_DIGITAL", max_abs, max_digits),
        "44ae_max_carriages": _parse_int(_get_param(params_doc, "L_44AE_MAX_CARRIAGES"), "L_44AE_MAX_CARRIAGES", 1, 100),
        "44ae_heavy_rate": Fraction(_parse_money(_get_param(params_doc, "L_44AE_HEAVY_RATE_PER_TON_MONTH"), "L_44AE_HEAVY_RATE_PER_TON_MONTH", max_abs, max_digits)),
        "44ae_light_rate": Fraction(_parse_money(_get_param(params_doc, "L_44AE_LIGHT_RATE_PER_MONTH"), "L_44AE_LIGHT_RATE_PER_MONTH", max_abs, max_digits)),
        "44ae_heavy_thresh": _parse_money(_get_param(params_doc, "L_44AE_HEAVY_WEIGHT_THRESHOLD_TONS"), "L_44AE_HEAVY_WEIGHT_THRESHOLD_TONS", max_abs, max_digits),
        "cash_share_limit": _parse_rate_frac(_get_param(params_doc, "L_CASH_SHARE_CEILING_RATE"), "L_CASH_SHARE_CEILING_RATE"),
    }
    del max_bytes

    rd01_meta = _get_reading_meta(params_doc, "RD-PRES-01")
    rd02_meta = _get_reading_meta(params_doc, "RD-PRES-02")

    if not isinstance(doc, dict):
        raise PresumptiveError("INVALID_INPUT", "Root input must be a JSON object.")
    _check_depth(doc, max_depth)

    unknown_top = sorted(set(doc.keys()) - TOP_KEYS)
    if unknown_top:
        raise PresumptiveError("UNKNOWN_FIELD", f"Unknown top-level field(s): {unknown_top}")

    for req in ("period", "act", "regime", "taxpayer", "scheme"):
        if req not in doc:
            raise PresumptiveError("MISSING_REQUIRED_FIELD", f"Missing required field: {req}")

    if doc["period"] != expected_period:
        raise PresumptiveError("UNSUPPORTED_PERIOD", f"Expected period {expected_period}.")
    if doc["act"] != expected_act:
        raise PresumptiveError("UNSUPPORTED_ACT", f"Expected act {expected_act}.")
    regime = doc["regime"]
    if not isinstance(regime, str) or regime not in allowed_regimes:
        raise PresumptiveError("INVALID_REGIME", f"Regime must be one of {sorted(allowed_regimes)}.")

    tp = doc["taxpayer"]
    if not isinstance(tp, dict):
        raise PresumptiveError("INVALID_TAXPAYER", "taxpayer must be an object.")
    unknown_tp = sorted(set(tp.keys()) - TAXPAYER_KEYS)
    if unknown_tp:
        raise PresumptiveError("UNKNOWN_FIELD", f"Unknown taxpayer field(s): {unknown_tp}")
    for req in TAXPAYER_KEYS:
        if req not in tp:
            raise PresumptiveError("MISSING_REQUIRED_FIELD", f"Missing taxpayer.{req}")
    if tp["taxpayer_type"] not in allowed_types:
        raise PresumptiveError("UNSUPPORTED_TAXPAYER_TYPE", "Only INDIVIDUAL taxpayer is supported in M1.")
    residency = tp["residency"]
    if not isinstance(residency, str) or residency not in allowed_res:
        raise PresumptiveError("INVALID_RESIDENCY", f"Invalid residency: {residency!r}")

    scheme = doc["scheme"]
    if scheme not in ("44AD", "44ADA", "44AE"):
        raise PresumptiveError("INVALID_SCHEME", "scheme must be '44AD', '44ADA', or '44AE'.")

    if _parse_bool(doc.get("opt_out", False), "opt_out") or _parse_bool(doc.get("opted_out_prior_5y", False), "opted_out_prior_5y"):
        raise PresumptiveError("PRESUMPTIVE_EXIT_NOT_MODELLED", "Presumptive opt-out / 5-year lock-out is not modelled.")

    if _parse_bool(doc.get("excluded_business_44ad_6", False), "excluded_business_44ad_6"):
        if scheme == "44AD":
            raise PresumptiveError("INELIGIBLE_44AD_BUSINESS", "Business excluded under s.44AD(6) cannot use 44AD.")
        raise PresumptiveError("INVALID_SCHEME_FLAG", "excluded_business_44ad_6 applies only to 44AD.")

    if residency not in pres_res_only:
        raise PresumptiveError("NON_RESIDENT_INELIGIBLE_PRESUMPTIVE", f"{residency} is ineligible for presumptive {scheme}.")

    declared_top = None
    if doc.get("declared_profit") is not None:
        declared_top = _parse_money(doc["declared_profit"], "declared_profit", max_abs, max_digits)

    digital = _parse_money(doc.get("digital_receipts", "0.00"), "digital_receipts", max_abs, max_digits)
    cash = _parse_money(doc.get("cash_receipts", "0.00"), "cash_receipts", max_abs, max_digits)

    parsed_vehicles: list[dict[str, Any]] = []
    max_owned_arg = 0
    if scheme in ("44AD", "44ADA"):
        if "digital_receipts" not in doc or "cash_receipts" not in doc:
            raise PresumptiveError("MISSING_REQUIRED_FIELD", f"{scheme} requires digital_receipts and cash_receipts.")
        if doc.get("vehicles"):
            raise PresumptiveError("INCONSISTENT_INPUT", f"{scheme} must not specify vehicles.")
    else:
        if "vehicles" not in doc or not isinstance(doc["vehicles"], list) or len(doc["vehicles"]) == 0:
            raise PresumptiveError("MISSING_REQUIRED_FIELD", "44AE requires a non-empty vehicles list.")
        if digital > 0 or cash > 0:
            raise PresumptiveError("INCONSISTENT_INPUT", "44AE must not receive 44AD/44ADA receipt fields.")
        max_owned_arg = _parse_int(doc.get("max_vehicles_owned_during_year", len(doc["vehicles"])), "max_vehicles_owned_during_year", 1, MAX_ITEMS_VEHICLES)
        seen_ids: set[str] = set()
        for idx, v in enumerate(doc["vehicles"]):
            if not isinstance(v, dict):
                raise PresumptiveError("INVALID_VEHICLE", f"vehicles[{idx}] must be an object.")
            unk_v = sorted(set(v.keys()) - VEHICLE_KEYS)
            if unk_v:
                raise PresumptiveError("UNKNOWN_FIELD", f"Unknown vehicle field(s): {unk_v}")
            for req_v in ("id", "vehicle_kind", "months_owned"):
                if req_v not in v:
                    raise PresumptiveError("MISSING_REQUIRED_FIELD", f"Missing vehicles[{idx}].{req_v}")
            vid = v["id"]
            if not isinstance(vid, str) or not vid.strip() or len(vid) > 64:
                raise PresumptiveError("INVALID_VEHICLE_ID", f"Invalid vehicles[{idx}].id.")
            if vid in seen_ids:
                raise PresumptiveError("DUPLICATE_VEHICLE_ID", f"Duplicate vehicle id: {vid}")
            seen_ids.add(vid)
            vkind = v["vehicle_kind"]
            if vkind not in ("HEAVY", "LIGHT"):
                raise PresumptiveError("INVALID_VEHICLE_KIND", "vehicle_kind must be 'HEAVY' or 'LIGHT'.")
            months = _parse_int(v["months_owned"], f"vehicles[{idx}].months_owned", 1, 12)
            gvw = None
            if vkind == "HEAVY":
                if "gross_vehicle_weight_tons" not in v:
                    raise PresumptiveError("MISSING_REQUIRED_FIELD", "HEAVY vehicle requires gross_vehicle_weight_tons.")
                gvw = _parse_money(v["gross_vehicle_weight_tons"], f"vehicles[{idx}].gross_vehicle_weight_tons", max_abs, max_digits)
                if gvw <= p_map["44ae_heavy_thresh"]:
                    raise PresumptiveError("INCONSISTENT_VEHICLE_WEIGHT", "HEAVY vehicle must exceed 12.00 MT.")
            elif "gross_vehicle_weight_tons" in v and v["gross_vehicle_weight_tons"] is not None:
                gvw = _parse_money(v["gross_vehicle_weight_tons"], f"vehicles[{idx}].gross_vehicle_weight_tons", max_abs, max_digits)
                if gvw > p_map["44ae_heavy_thresh"]:
                    raise PresumptiveError("INCONSISTENT_VEHICLE_WEIGHT", "LIGHT vehicle cannot exceed 12.00 MT.")
            v_decl = None
            if v.get("declared_income") is not None:
                v_decl = _parse_money(v["declared_income"], f"vehicles[{idx}].declared_income", max_abs, max_digits)
            parsed_vehicles.append({
                "id": vid, "vehicle_kind": vkind, "gvw_tons": gvw, "months_owned": months, "declared_income": v_decl,
            })

    doc_readings = doc.get("readings")
    if doc_readings is not None and not isinstance(doc_readings, dict):
        raise PresumptiveError("INVALID_READINGS", "readings must be an object.")
    merged_rds = dict(doc_readings or {})
    if readings is not None:
        if not isinstance(readings, dict):
            raise PresumptiveError("INVALID_READINGS", "readings argument must be dict.")
        merged_rds.update(readings)
    unknown_rds = sorted(set(merged_rds.keys()) - {"RD-PRES-01", "RD-PRES-02"})
    if unknown_rds:
        raise PresumptiveError("UNKNOWN_READING_ID", f"Unsupported reading ID(s): {unknown_rds}")

    rd_01 = merged_rds.get("RD-PRES-01", rd01_meta["value"])
    rd_02 = merged_rds.get("RD-PRES-02", rd02_meta["value"])
    if rd_01 not in rd01_meta["allowed_values"]:
        raise PresumptiveError("INVALID_READING_VALUE", f"Invalid RD-PRES-01: {rd_01!r}")
    if rd_02 not in rd02_meta["allowed_values"]:
        raise PresumptiveError("INVALID_READING_VALUE", f"Invalid RD-PRES-02: {rd_02!r}")

    return {
        "regime": regime,
        "residency": residency,
        "itr4_residencies": itr4_res_only,
        "scheme": scheme,
        "digital_receipts": digital,
        "cash_receipts": cash,
        "declared_profit": declared_top,
        "vehicles": parsed_vehicles,
        "max_vehicles_owned": max_owned_arg,
        "params": p_map,
        "rd_01": rd_01,
        "rd_02": rd_02,
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute FY2025-26 presumptive business head & informational ITR hint."""
    try:
        params_doc = params if params is not None else _load_default_params()
        parsed = _validate_and_parse(doc, params_doc, readings)
        primary = _compute_core(parsed, parsed["rd_01"], parsed["rd_02"])
    except PresumptiveError as exc:
        return _envelope_blocked([exc.code], exc.message)

    warnings: list[dict[str, Any]] = []
    alt_total: str | None = None

    alt_rd01 = "CEILING_PAISE" if parsed["rd_01"] == "ROUND_HALF_UP" else "ROUND_HALF_UP"
    try:
        out_01 = _compute_core(parsed, alt_rd01, parsed["rd_02"])
        if out_01["net"] != primary["net"]:
            alt_total = _fmt(out_01["net"])
            warnings.append({
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-PRES-01",
                "selected_reading": parsed["rd_01"],
                "alternative_reading": alt_rd01,
                "alternative_total": alt_total,
            })
    except PresumptiveError:
        pass

    alt_rd02 = "CEIL_WHOLE_TON" if parsed["rd_02"] == "EXACT_PROPORTIONAL_TONS" else "EXACT_PROPORTIONAL_TONS"
    try:
        out_02 = _compute_core(parsed, parsed["rd_01"], alt_rd02)
        if out_02["net"] != primary["net"]:
            if alt_total is None:
                alt_total = _fmt(out_02["net"])
            warnings.append({
                "code": "ORDER_DEPENDENT",
                "reading_id": "RD-PRES-02",
                "selected_reading": parsed["rd_02"],
                "alternative_reading": alt_rd02,
                "alternative_total": _fmt(out_02["net"]),
            })
    except PresumptiveError:
        pass

    if parsed["regime"] in ("OLD", "DUAL"):
        warnings.append({
            "code": "FORM_10IEA_REQUIRED_INFO",
            "note": "Opting OLD regime with business income requires timely Form 10-IEA under s.115BAC(6).",
        })

    itr_hint = "ITR-4" if parsed["residency"] in parsed["itr4_residencies"] else "ITR-3"
    if itr_hint == "ITR-3":
        warnings.append({
            "code": "RNOR_REQUIRES_ITR3",
            "note": "RNOR resident qualifies for presumptive scheme computation but cannot file ITR-4 (ITR-3 required).",
        })

    bp_head = {"net": _fmt(primary["net"]), "speculative_net": "0.00"}
    active_regs = ("NEW", "OLD") if parsed["regime"] == "DUAL" else (parsed["regime"],)
    by_regime = {reg: {"heads": {"business_profession": dict(bp_head)}} for reg in active_regs}

    order_dependent = any(w["code"] == "ORDER_DEPENDENT" for w in warnings)
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "claims": dict(CLAIMS_FALSE),
        "results": {
            "scheme": parsed["scheme"],
            "regime_mode": parsed["regime"],
            "business_net": _fmt(primary["net"]),
            "speculative_net": "0.00",
            "deemed_floor": _fmt(primary["deemed_floor"]),
            "gross_turnover": _fmt(primary["gross_turnover"]) if parsed["scheme"] != "44AE" else None,
            "cash_share_within_5pct": primary["cash_within_5pct"] if parsed["scheme"] != "44AE" else None,
            "ici_business_flag": f"PRESUMPTIVE_{parsed['scheme']}",
            "itr_form_hint": itr_hint,
            "itr_hint_label": "DRAFT_UNAPPROVED informational hint (subject to Rule 12 disqualifiers in ITRFORM_SELECT_FY2526)",
            "order_dependent": order_dependent,
            "alternative_total": alt_total,
            "by_regime": by_regime,
        },
        "workings": {
            "steps": primary["steps"],
            "alternative_total": alt_total,
        },
        "warnings": warnings,
        "scope_blocked": [],
    }


compute = run


def run_json(raw_json: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Strictly decode JSON (reject floats, NaN/Infinity, duplicate keys, huge inputs) and run."""
    try:
        params_doc = params if params is not None else _load_default_params()
        max_bytes = _parse_int(_get_param(params_doc, "P_MAX_INPUT_BYTES"), "P_MAX_INPUT_BYTES", 1, 10485760)
    except PresumptiveError as exc:
        return _envelope_blocked([exc.code], exc.message)

    if isinstance(raw_json, bytes):
        if len(raw_json) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        try:
            text = raw_json.decode("utf-8")
        except UnicodeDecodeError:
            return _envelope_blocked(["INVALID_UTF8"], "Invalid UTF-8.")
    elif isinstance(raw_json, str):
        if len(raw_json.encode("utf-8")) > max_bytes:
            return _envelope_blocked(["INPUT_TOO_LARGE"], f"Input exceeds {max_bytes} bytes.")
        text = raw_json
    else:
        return _envelope_blocked(["INVALID_INPUT"], "raw_json must be str or bytes.")

    def _reject_float(val: str) -> Any:
        raise PresumptiveError("FLOAT_NOT_ALLOWED", f"JSON float literal forbidden: {val}")

    def _reject_const(val: str) -> Any:
        raise PresumptiveError("NON_FINITE_JSON_CONSTANT", f"Invalid JSON constant: {val}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PresumptiveError("DUPLICATE_KEY", f"Duplicate JSON key rejected: {k}")
            out[k] = v
        return out

    try:
        doc = json.loads(text, parse_float=_reject_float, parse_constant=_reject_const, object_pairs_hook=_no_dup)
    except PresumptiveError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except (json.JSONDecodeError, RecursionError):
        return _envelope_blocked(["MALFORMED_JSON"], "Invalid strict JSON input.")
    return run(doc, params=params_doc, readings=readings)


def from_return_input(return_input: dict[str, Any], pres_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 + presumptive context into PRES_FY2526 input schema."""
    if not isinstance(return_input, dict):
        return _envelope_blocked(["INVALID_RETURN_INPUT"], "return_input must be a dict.")
    period = return_input.get("period")
    if not isinstance(period, dict) or period.get("income_fy") not in ("2025-26", "FY2025-26") or period.get("act") != "ITA_1961":
        return _envelope_blocked(["UNSUPPORTED_PERIOD"], "RETURN_INPUT_V1 period must be ITA_1961 2025-26.")
    tp = return_input.get("taxpayer")
    if not isinstance(tp, dict) or tp.get("type") != "INDIVIDUAL":
        return _envelope_blocked(["UNSUPPORTED_TAXPAYER_TYPE"], "Only INDIVIDUAL taxpayer is supported.")
    ctx = pres_context or {}
    if "scheme" not in ctx:
        return _envelope_blocked(
            ["UPSTREAM_PRESUMPTIVE_INPUT_MISSING"],
            "RETURN_INPUT_V1 omits scheme/turnover/vehicles; supply pres_context={'scheme': ...}.",
        )
    reg_raw = return_input.get("regime", "NEW")
    out_doc = {
        "period": "FY2025-26",
        "act": "ITA_1961",
        "regime": "DUAL" if reg_raw == "BOTH" else reg_raw,
        "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": tp.get("residency", "ROR")},
        "scheme": ctx["scheme"],
    }
    for opt in ("digital_receipts", "cash_receipts", "declared_profit", "vehicles", "max_vehicles_owned_during_year", "opt_out", "opted_out_prior_5y", "excluded_business_44ad_6"):
        if opt in ctx:
            out_doc[opt] = ctx[opt]
    return run(out_doc)


def _age_category(dob_str: str, fy_start: int = FY_START_YEAR) -> str:
    dob = date.fromisoformat(dob_str)
    ref = date(fy_start + 1, 3, 31) + timedelta(days=1)
    age = ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))
    if age >= 80:
        return "SUPER_SENIOR"
    if age >= 60:
        return "SENIOR"
    return "BELOW_60"


def to_ici_part(
    result: dict[str, Any],
    return_input: dict[str, Any] | None = None,
    version: str = "0.1",
) -> dict[str, Any]:
    """Build ICI 0.1 or ICI 0.1.1 business_profession fragment or full document."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PresumptiveError("RESULT_NOT_CALCULATED", "Cannot emit ICI from non-calculated PRES result.")
    res = result["results"]
    mode = res["regime_mode"]
    net_s = res["business_net"]
    spec_s = res["speculative_net"]
    bp_flag = res["ici_business_flag"]

    if return_input is None:
        bp_obj: dict[str, Any] = {"net": net_s, "speculative_net": spec_s}
        if version == "0.1.1":
            bp_obj["flags"] = [bp_flag]
        if mode == "DUAL":
            return {"by_regime": {r: {"heads": {"business_profession": copy.deepcopy(bp_obj)}} for r in ("NEW", "OLD")}}
        return {"regime": mode, "heads": {"business_profession": bp_obj}}

    tp = return_input["taxpayer"]
    cr = return_input["credits"]

    def _blk() -> dict[str, Any]:
        bp = {"net": net_s, "speculative_net": spec_s}
        if version == "0.1.1":
            bp["flags"] = [bp_flag]
        return {
            "heads": {
                "salary": {"net": "0.00"},
                "house_property": {"net": "0.00"},
                "business_profession": bp,
                "capital_gains": {"normal_rate": "0.00", "special": []},
                "other_sources": {"normal_rate": "0.00", "special": []},
            },
            "set_off": {"applied": {}, "carry_forward_out": {}},
            "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
            "exempt_income_for_rate": {"agricultural": "0.00"},
        }

    raw_p = return_input["period"]
    period_obj = {
        "act": raw_p["act"],
        "income_fy": raw_p.get("income_fy", "2025-26"),
        "assessment_year": raw_p.get("assessment_year", "2026-27"),
        "tax_year": raw_p.get("tax_year"),
    }
    ici_doc: dict[str, Any] = {
        "ici_version": version,
        "period": period_obj,
        "taxpayer": {
            "type": tp["type"],
            "residency": tp["residency"],
            "dob": tp["dob"],
            "age_category": _age_category(tp["dob"]),
        },
        "credits": {
            "tds": cr.get("tds") or "0.00",
            "tcs": cr.get("tcs") or "0.00",
            "advance_tax": cr.get("advance_tax") or "0.00",
            "self_assessment_tax": cr.get("self_assessment_tax") or "0.00",
        },
    }
    if mode == "DUAL":
        ici_doc["by_regime"] = {r: _blk() for r in ("NEW", "OLD")}
    else:
        ici_doc["regime"] = mode
        ici_doc.update(_blk())
    return ici_doc
