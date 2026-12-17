"""TRADER_FY2526 F&O and intraday equity trader model (DRAFT_UNAPPROVED).

Computes FY2025-26 non-speculative F&O net (s.43(5)(d)), speculative intraday
equity net (s.43(5)), ICAI Guidance Note trading turnover, and informational
s.44AB tax audit applicability for INDIVIDUAL taxpayers. Pure stdlib Decimal
and Fraction arithmetic, zero floats.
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


PACK_ID = "TRADER_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_ITEMS_TRADES = 100000
FY_START_YEAR = int(PARAMS_PATH.stem[2:6])
NONNEG_MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
SIGNED_MONEY_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)\.[0-9]{2}$")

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
    "fno_trades",
    "intraday_equity_trades",
    "expenses",
    "cash_receipts_exceed_5pct",
    "prior_44ad_opt_out",
    "readings",
}
TAXPAYER_KEYS = {"taxpayer_type", "residency"}
FNO_TRADE_KEYS = {"id", "instrument", "pnl", "option_sale_premium"}
INTRADAY_TRADE_KEYS = {"id", "pnl"}
EXPENSE_KEYS = {"fno_direct", "intraday_direct", "common_overhead"}


class TraderError(Exception):
    """Domain validation error mapping deterministically to SCOPE_BLOCKED."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _load_default_params() -> dict[str, Any]:
    return json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal)


def _get_param(params_doc: dict[str, Any], param_id: str) -> Any:
    if not isinstance(params_doc, dict) or "parameters" not in params_doc:
        raise TraderError("INVALID_PARAMS", "Parameter file missing 'parameters'.")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or "value" not in entry:
        raise TraderError("INVALID_PARAMS", f"Missing required parameter: {param_id}")
    return entry["value"]


def _get_reading_meta(params_doc: dict[str, Any], reading_id: str) -> dict[str, Any]:
    parameters = params_doc.get("parameters")
    if not isinstance(parameters, dict) or reading_id not in parameters:
        raise TraderError("INVALID_PARAMS", f"Missing reading parameter: {reading_id}")
    entry = parameters[reading_id]
    if not isinstance(entry, dict) or "value" not in entry or "allowed_values" not in entry:
        raise TraderError("INVALID_PARAMS", f"Malformed reading parameter: {reading_id}")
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


def _parse_money(value: Any, field: str, max_abs: Decimal, max_digits: int, *, signed: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str):
        raise TraderError("INVALID_MONEY", f"{field} must be a 2-decimal string.")
    if len(value) > max_digits:
        raise TraderError("DIGIT_LIMIT_EXCEEDED", f"{field} exceeds {max_digits} chars.")
    if value == "-0.00":
        raise TraderError("NEGATIVE_ZERO_FORBIDDEN", f"{field} must not be '-0.00'.")
    pat = SIGNED_MONEY_RE if signed else NONNEG_MONEY_RE
    if not pat.fullmatch(value):
        raise TraderError("INVALID_MONEY_FORMAT", f"{field} must match strict money format.")
    dec = Decimal(value)
    if abs(dec) > max_abs:
        raise TraderError("AMOUNT_EXCEEDS_MAX", f"{field} exceeds max amount.")
    return dec


def _parse_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise TraderError("INVALID_BOOLEAN", f"{field} must be boolean.")
    return value


def _parse_int(value: Any, field: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TraderError("INVALID_INTEGER", f"{field} must be integer.")
    if value < lo or value > hi:
        raise TraderError("INTEGER_OUT_OF_RANGE", f"{field} must be in [{lo}, {hi}].")
    return value


def _check_depth(obj: Any, max_depth: int, cur: int = 1) -> None:
    if cur > max_depth:
        raise TraderError("JSON_DEPTH_EXCEEDED", f"Structure depth exceeds {max_depth}.")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, max_depth, cur + 1)
    elif isinstance(obj, list):
        for item in obj:
            _check_depth(item, max_depth, cur + 1)


def _fmt_signed(dec: Decimal) -> str:
    q = dec.quantize(Decimal("0.01"))
    if q == 0:
        return "0.00"
    return f"{q:.2f}"


def _round_half_up_frac(val: Fraction) -> Decimal:
    scaled = val * 100
    num, den = scaled.numerator, scaled.denominator
    paise = (2 * num + den) // (2 * den)
    return Decimal(paise) / Decimal(100)


def _compute_core(parsed: dict[str, Any], rd01: str, rd02: str) -> dict[str, Any]:
    fno_gross_pnl = Decimal("0.00")
    fno_turnover = Decimal("0.00")
    for tr in parsed["fno_trades"]:
        pnl = tr["pnl"]
        fno_gross_pnl += pnl
        fno_turnover += abs(pnl)
        if tr["instrument"] == "OPTIONS" and rd01 == "ABS_PNL_PLUS_SALE_PREMIUM":
            fno_turnover += tr["option_sale_premium"]

    intra_gross_pnl = Decimal("0.00")
    intra_turnover = Decimal("0.00")
    for tr in parsed["intraday_trades"]:
        pnl = tr["pnl"]
        intra_gross_pnl += pnl
        intra_turnover += abs(pnl)

    total_turnover = fno_turnover + intra_turnover
    common = parsed["common_overhead"]
    fno_active = fno_turnover > 0
    intra_active = intra_turnover > 0

    if common == 0:
        fno_common = Decimal("0.00")
        intra_common = Decimal("0.00")
    elif fno_active and intra_active:
        if rd02 == "EQUAL_SPLIT":
            fno_common = _round_half_up_frac(Fraction(common) / 2)
        else:
            ratio = Fraction(fno_turnover) / Fraction(total_turnover)
            fno_common = _round_half_up_frac(Fraction(common) * ratio)
        intra_common = common - fno_common
    elif intra_active and not fno_active:
        fno_common = Decimal("0.00")
        intra_common = common
    else:
        fno_common = common
        intra_common = Decimal("0.00")

    fno_exp = parsed["fno_direct"] + fno_common
    intra_exp = parsed["intraday_direct"] + intra_common
    fno_net = fno_gross_pnl - fno_exp
    spec_net = intra_gross_pnl - intra_exp

    if not parsed["speculative_separate"]:
        raise TraderError("INVALID_PARAMS", "L_SPECULATIVE_SEPARATE must remain true.")

    audit_limit = parsed["44ab_std"] if parsed["cash_exceeds_5pct"] else parsed["44ab_dig"]
    audit_req = total_turnover > audit_limit

    steps = [
        {
            "step_id": "W-TRAD-FNO",
            "gross_pnl": _fmt_signed(fno_gross_pnl),
            "direct_expense": _fmt_signed(parsed["fno_direct"]),
            "common_overhead_allocated": _fmt_signed(fno_common),
            "business_net": _fmt_signed(fno_net),
            "fno_turnover": _fmt_signed(fno_turnover),
        },
        {
            "step_id": "W-TRAD-SPECULATIVE",
            "gross_pnl": _fmt_signed(intra_gross_pnl),
            "direct_expense": _fmt_signed(parsed["intraday_direct"]),
            "common_overhead_allocated": _fmt_signed(intra_common),
            "speculative_net": _fmt_signed(spec_net),
            "intraday_turnover": _fmt_signed(intra_turnover),
        },
        {
            "step_id": "W-TRAD-44AB",
            "total_turnover": _fmt_signed(total_turnover),
            "applicable_44ab_limit": _fmt_signed(audit_limit),
            "tax_audit_44ab_required": audit_req,
        },
    ]

    return {
        "fno_gross_pnl": fno_gross_pnl,
        "intra_gross_pnl": intra_gross_pnl,
        "fno_common": fno_common,
        "intra_common": intra_common,
        "business_net": fno_net,
        "speculative_net": spec_net,
        "fno_turnover": fno_turnover,
        "intraday_turnover": intra_turnover,
        "total_turnover": total_turnover,
        "audit_limit": audit_limit,
        "audit_required": audit_req,
        "steps": steps,
    }


def _validate_and_parse(doc: Any, params_doc: dict[str, Any], readings: dict[str, Any] | None) -> dict[str, Any]:
    expected_period = _get_param(params_doc, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params_doc, "P_EXPECTED_ACT")
    allowed_regimes = set(_get_param(params_doc, "P_ALLOWED_REGIMES"))
    allowed_types = set(_get_param(params_doc, "P_ALLOWED_TAXPAYER_TYPES"))
    allowed_res = set(_get_param(params_doc, "P_ALLOWED_RESIDENCIES"))

    max_bytes = _parse_int(_get_param(params_doc, "P_MAX_INPUT_BYTES"), "P_MAX_INPUT_BYTES", 1, 10485760)
    quantum = str(_get_param(params_doc, "P_MONEY_QUANTUM"))
    if quantum != "0.01":
        raise TraderError("INVALID_PARAMS", "Unsupported money quantum.")
    max_depth = _parse_int(_get_param(params_doc, "P_MAX_JSON_DEPTH"), "P_MAX_JSON_DEPTH", 2, 64)
    max_digits = _parse_int(_get_param(params_doc, "P_MAX_DIGIT_CHARS"), "P_MAX_DIGIT_CHARS", 8, 256)
    max_abs = Decimal(str(_get_param(params_doc, "P_MAX_ABS_AMOUNT")))
    max_trades = _parse_int(_get_param(params_doc, "P_MAX_TRADES_PER_BUCKET"), "P_MAX_TRADES_PER_BUCKET", 1, MAX_ITEMS_TRADES)

    limit_std = _parse_money(_get_param(params_doc, "L_44AB_TURNOVER_STD"), "L_44AB_TURNOVER_STD", max_abs, max_digits)
    limit_dig = _parse_money(_get_param(params_doc, "L_44AB_TURNOVER_DIGITAL"), "L_44AB_TURNOVER_DIGITAL", max_abs, max_digits)
    spec_sep = _parse_bool(_get_param(params_doc, "L_SPECULATIVE_SEPARATE"), "L_SPECULATIVE_SEPARATE")
    del max_bytes

    rd01_meta = _get_reading_meta(params_doc, "RD-TRAD-01")
    rd02_meta = _get_reading_meta(params_doc, "RD-TRAD-02")

    if not isinstance(doc, dict):
        raise TraderError("INVALID_INPUT", "Root input must be a JSON object.")
    _check_depth(doc, max_depth)

    unknown_top = sorted(set(doc.keys()) - TOP_KEYS)
    if unknown_top:
        raise TraderError("UNKNOWN_FIELD", f"Unknown top-level field(s): {unknown_top}")

    for req in ("period", "act", "regime", "taxpayer"):
        if req not in doc:
            raise TraderError("MISSING_REQUIRED_FIELD", f"Missing required field: {req}")

    if "fno_trades" not in doc and "intraday_equity_trades" not in doc:
        raise TraderError("MISSING_REQUIRED_FIELD", "Provide fno_trades and/or intraday_equity_trades.")

    if doc["period"] != expected_period:
        raise TraderError("UNSUPPORTED_PERIOD", f"Expected period {expected_period}.")
    if doc["act"] != expected_act:
        raise TraderError("UNSUPPORTED_ACT", f"Expected act {expected_act}.")
    regime = doc["regime"]
    if not isinstance(regime, str) or regime not in allowed_regimes:
        raise TraderError("INVALID_REGIME", f"Regime must be one of {sorted(allowed_regimes)}.")

    tp = doc["taxpayer"]
    if not isinstance(tp, dict):
        raise TraderError("INVALID_TAXPAYER", "taxpayer must be an object.")
    unknown_tp = sorted(set(tp.keys()) - TAXPAYER_KEYS)
    if unknown_tp:
        raise TraderError("UNKNOWN_FIELD", f"Unknown taxpayer field(s): {unknown_tp}")
    for req in TAXPAYER_KEYS:
        if req not in tp:
            raise TraderError("MISSING_REQUIRED_FIELD", f"Missing taxpayer.{req}")
    if tp["taxpayer_type"] not in allowed_types:
        raise TraderError("UNSUPPORTED_TAXPAYER_TYPE", "Only INDIVIDUAL taxpayer is supported in M1.")
    residency = tp["residency"]
    if not isinstance(residency, str) or residency not in allowed_res:
        raise TraderError("INVALID_RESIDENCY", f"Invalid residency: {residency!r}")

    fno_raw = doc.get("fno_trades", [])
    intra_raw = doc.get("intraday_equity_trades", [])
    if not isinstance(fno_raw, list) or not isinstance(intra_raw, list):
        raise TraderError("INVALID_TRADES", "Trade lists must be arrays.")
    if len(fno_raw) > max_trades or len(intra_raw) > max_trades:
        raise TraderError("TOO_MANY_TRADES", f"Trade count exceeds {max_trades}.")

    parsed_fno: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, tr in enumerate(fno_raw):
        if not isinstance(tr, dict):
            raise TraderError("INVALID_TRADE", f"fno_trades[{idx}] must be an object.")
        unk = sorted(set(tr.keys()) - FNO_TRADE_KEYS)
        if unk:
            raise TraderError("UNKNOWN_FIELD", f"Unknown fno_trades field(s): {unk}")
        for r in ("id", "instrument", "pnl"):
            if r not in tr:
                raise TraderError("MISSING_REQUIRED_FIELD", f"Missing fno_trades[{idx}].{r}")
        tid = tr["id"]
        if not isinstance(tid, str) or not tid.strip() or len(tid) > 64 or tid in seen_ids:
            raise TraderError("INVALID_TRADE_ID", f"Invalid or duplicate fno_trades[{idx}].id.")
        seen_ids.add(tid)
        inst = tr["instrument"]
        if inst not in ("FUTURES", "OPTIONS"):
            raise TraderError("INVALID_INSTRUMENT", "F&O instrument must be 'FUTURES' or 'OPTIONS'.")
        pnl = _parse_money(tr["pnl"], f"fno_trades[{idx}].pnl", max_abs, max_digits, signed=True)
        prem = Decimal("0.00")
        if "option_sale_premium" in tr and tr["option_sale_premium"] is not None:
            if inst != "OPTIONS":
                raise TraderError("INCONSISTENT_TRADE_FIELD", "option_sale_premium only valid on OPTIONS.")
            prem = _parse_money(tr["option_sale_premium"], f"fno_trades[{idx}].option_sale_premium", max_abs, max_digits)
        parsed_fno.append({"id": tid, "instrument": inst, "pnl": pnl, "option_sale_premium": prem})

    parsed_intra: list[dict[str, Any]] = []
    for idx, tr in enumerate(intra_raw):
        if not isinstance(tr, dict):
            raise TraderError("INVALID_TRADE", f"intraday_equity_trades[{idx}] must be an object.")
        unk = sorted(set(tr.keys()) - INTRADAY_TRADE_KEYS)
        if unk:
            raise TraderError("UNKNOWN_FIELD", f"Unknown intraday_equity_trades field(s): {unk}")
        for r in ("id", "pnl"):
            if r not in tr:
                raise TraderError("MISSING_REQUIRED_FIELD", f"Missing intraday_equity_trades[{idx}].{r}")
        tid = tr["id"]
        if not isinstance(tid, str) or not tid.strip() or len(tid) > 64 or tid in seen_ids:
            raise TraderError("INVALID_TRADE_ID", f"Invalid or duplicate intraday_equity_trades[{idx}].id.")
        seen_ids.add(tid)
        pnl = _parse_money(tr["pnl"], f"intraday_equity_trades[{idx}].pnl", max_abs, max_digits, signed=True)
        parsed_intra.append({"id": tid, "pnl": pnl})

    exp_obj = doc.get("expenses")
    if exp_obj is None:
        exp_obj = {}
    if not isinstance(exp_obj, dict):
        raise TraderError("INVALID_EXPENSES", "expenses must be an object.")
    unk_exp = sorted(set(exp_obj.keys()) - EXPENSE_KEYS)
    if unk_exp:
        raise TraderError("UNKNOWN_FIELD", f"Unknown expenses field(s): {unk_exp}")
    fno_dir = _parse_money(exp_obj.get("fno_direct", "0.00"), "expenses.fno_direct", max_abs, max_digits)
    intra_dir = _parse_money(exp_obj.get("intraday_direct", "0.00"), "expenses.intraday_direct", max_abs, max_digits)
    common_oh = _parse_money(exp_obj.get("common_overhead", "0.00"), "expenses.common_overhead", max_abs, max_digits)

    cash_gt_5 = _parse_bool(doc.get("cash_receipts_exceed_5pct", False), "cash_receipts_exceed_5pct")
    prior_opt_out = _parse_bool(doc.get("prior_44ad_opt_out", False), "prior_44ad_opt_out")

    doc_rds = doc.get("readings")
    if doc_rds is not None and not isinstance(doc_rds, dict):
        raise TraderError("INVALID_READINGS", "readings must be an object.")
    merged_rds = dict(doc_rds or {})
    if readings is not None:
        if not isinstance(readings, dict):
            raise TraderError("INVALID_READINGS", "readings argument must be dict.")
        merged_rds.update(readings)
    unknown_rds = sorted(set(merged_rds.keys()) - {"RD-TRAD-01", "RD-TRAD-02"})
    if unknown_rds:
        raise TraderError("UNKNOWN_READING_ID", f"Unsupported reading ID(s): {unknown_rds}")
    rd01 = merged_rds.get("RD-TRAD-01", rd01_meta["value"])
    rd02 = merged_rds.get("RD-TRAD-02", rd02_meta["value"])
    if rd01 not in rd01_meta["allowed_values"]:
        raise TraderError("INVALID_READING_VALUE", f"Invalid RD-TRAD-01: {rd01!r}")
    if rd02 not in rd02_meta["allowed_values"]:
        raise TraderError("INVALID_READING_VALUE", f"Invalid RD-TRAD-02: {rd02!r}")

    return {
        "regime": regime,
        "residency": residency,
        "fno_trades": parsed_fno,
        "intraday_trades": parsed_intra,
        "fno_direct": fno_dir,
        "intraday_direct": intra_dir,
        "common_overhead": common_oh,
        "cash_exceeds_5pct": cash_gt_5,
        "prior_44ad_opt_out": prior_opt_out,
        "44ab_std": limit_std,
        "44ab_dig": limit_dig,
        "speculative_separate": spec_sep,
        "rd01": rd01,
        "rd02": rd02,
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute FY2025-26 trader P&L (s.43(5)(d) vs s.43(5)), ICAI turnover, and s.44AB flag."""
    try:
        params_doc = params if params is not None else _load_default_params()
        parsed = _validate_and_parse(doc, params_doc, readings)
        primary = _compute_core(parsed, parsed["rd01"], parsed["rd02"])
    except TraderError as exc:
        return _envelope_blocked([exc.code], exc.message)

    warnings: list[dict[str, Any]] = []
    alt_total: str | None = None
    alt_turnover: str | None = None
    alt_audit_req: bool | None = None

    alt_rd01 = "ABS_PNL_PLUS_SALE_PREMIUM" if parsed["rd01"] == "ABS_PNL_ONLY" else "ABS_PNL_ONLY"
    out_01 = _compute_core(parsed, alt_rd01, parsed["rd02"])
    if out_01["total_turnover"] != primary["total_turnover"] or out_01["audit_required"] != primary["audit_required"]:
        alt_turnover = _fmt_signed(out_01["total_turnover"])
        alt_audit_req = out_01["audit_required"]
        warnings.append({
            "code": "ORDER_DEPENDENT",
            "reading_id": "RD-TRAD-01",
            "selected_reading": parsed["rd01"],
            "alternative_reading": alt_rd01,
            "alternative_turnover": alt_turnover,
            "alternative_audit_required": alt_audit_req,
        })

    alt_rd02 = "EQUAL_SPLIT" if parsed["rd02"] == "TURNOVER_RATIO" else "TURNOVER_RATIO"
    out_02 = _compute_core(parsed, parsed["rd01"], alt_rd02)
    if out_02["business_net"] != primary["business_net"] or out_02["speculative_net"] != primary["speculative_net"]:
        alt_total = _fmt_signed(out_02["business_net"])
        warnings.append({
            "code": "ORDER_DEPENDENT",
            "reading_id": "RD-TRAD-02",
            "selected_reading": parsed["rd02"],
            "alternative_reading": alt_rd02,
            "alternative_business_net": _fmt_signed(out_02["business_net"]),
            "alternative_speculative_net": _fmt_signed(out_02["speculative_net"]),
        })

    if parsed["prior_44ad_opt_out"]:
        warnings.append({
            "code": "POTENTIAL_44AB_E_TRIGGER",
            "note": "Prior s.44AD(4) opt-out declared; check s.44AB(e) audit requirement if total income exceeds basic exemption.",
        })

    if parsed["regime"] in ("OLD", "DUAL"):
        warnings.append({
            "code": "FORM_10IEA_REQUIRED_INFO",
            "note": "Opting OLD regime with business/trading income requires timely Form 10-IEA under s.115BAC(6).",
        })

    if primary["business_net"] < 0 or primary["speculative_net"] < 0:
        warnings.append({
            "code": "SETOFF_FORWARD_REQUIRED",
            "note": "Trading losses remain unaggregated in business_profession.net / speculative_net; route through SETOFF_FY2526.",
        })

    bp_head = {
        "net": _fmt_signed(primary["business_net"]),
        "speculative_net": _fmt_signed(primary["speculative_net"]),
    }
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
            "regime_mode": parsed["regime"],
            "business_net": bp_head["net"],
            "speculative_net": bp_head["speculative_net"],
            "fno_turnover": _fmt_signed(primary["fno_turnover"]),
            "intraday_turnover": _fmt_signed(primary["intraday_turnover"]),
            "total_turnover": _fmt_signed(primary["total_turnover"]),
            "applicable_44ab_limit": _fmt_signed(primary["audit_limit"]),
            "tax_audit_44ab_required": primary["audit_required"],
            "itr_form_hint": "ITR-3",
            "itr_hint_label": "DRAFT_UNAPPROVED informational hint (business/trading books -> ITR-3, subject to ITRFORM_SELECT_FY2526)",
            "order_dependent": order_dependent,
            "alternative_total": alt_total,
            "alternative_turnover": alt_turnover,
            "alternative_audit_required": alt_audit_req,
            "by_regime": by_regime,
        },
        "workings": {
            "steps": primary["steps"],
            "alternative_total": alt_total,
            "alternative_turnover": alt_turnover,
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
    except TraderError as exc:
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
        raise TraderError("FLOAT_NOT_ALLOWED", f"JSON float literal forbidden: {val}")

    def _reject_const(val: str) -> Any:
        raise TraderError("NON_FINITE_JSON_CONSTANT", f"Invalid JSON constant: {val}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise TraderError("DUPLICATE_KEY", f"Duplicate JSON key rejected: {k}")
            out[k] = v
        return out

    try:
        doc = json.loads(text, parse_float=_reject_float, parse_constant=_reject_const, object_pairs_hook=_no_dup)
    except TraderError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except (json.JSONDecodeError, RecursionError):
        return _envelope_blocked(["MALFORMED_JSON"], "Invalid strict JSON input.")
    return run(doc, params=params_doc, readings=readings)


def from_return_input(return_input: dict[str, Any], trader_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 + trader ledger context into TRADER_FY2526 input schema."""
    if not isinstance(return_input, dict):
        return _envelope_blocked(["INVALID_RETURN_INPUT"], "return_input must be a dict.")
    period = return_input.get("period")
    if not isinstance(period, dict) or period.get("income_fy") not in ("2025-26", "FY2025-26") or period.get("act") != "ITA_1961":
        return _envelope_blocked(["UNSUPPORTED_PERIOD"], "RETURN_INPUT_V1 period must be ITA_1961 2025-26.")
    tp = return_input.get("taxpayer")
    if not isinstance(tp, dict) or tp.get("type") != "INDIVIDUAL":
        return _envelope_blocked(["UNSUPPORTED_TAXPAYER_TYPE"], "Only INDIVIDUAL taxpayer is supported.")
    ctx = trader_context or {}
    if "fno_trades" not in ctx and "intraday_equity_trades" not in ctx:
        return _envelope_blocked(
            ["UPSTREAM_TRADER_INPUT_MISSING"],
            "RETURN_INPUT_V1 omits trade ledger; supply trader_context with fno_trades/intraday_equity_trades.",
        )
    reg_raw = return_input.get("regime", "NEW")
    out_doc: dict[str, Any] = {
        "period": "FY2025-26",
        "act": "ITA_1961",
        "regime": "DUAL" if reg_raw == "BOTH" else reg_raw,
        "taxpayer": {"taxpayer_type": "INDIVIDUAL", "residency": tp.get("residency", "ROR")},
    }
    for key in ("fno_trades", "intraday_equity_trades", "expenses", "cash_receipts_exceed_5pct", "prior_44ad_opt_out", "readings"):
        if key in ctx:
            out_doc[key] = ctx[key]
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
        raise TraderError("RESULT_NOT_CALCULATED", "Cannot emit ICI from non-calculated TRADER result.")
    res = result["results"]
    mode = res["regime_mode"]
    net_s = res["business_net"]
    spec_s = res["speculative_net"]

    if return_input is None:
        bp_obj: dict[str, Any] = {"net": net_s, "speculative_net": spec_s}
        if version == "0.1.1":
            bp_obj["flags"] = []
        if mode == "DUAL":
            return {"by_regime": {r: {"heads": {"business_profession": copy.deepcopy(bp_obj)}} for r in ("NEW", "OLD")}}
        return {"regime": mode, "heads": {"business_profession": bp_obj}}

    tp = return_input["taxpayer"]
    cr = return_input["credits"]
    raw_p = return_input["period"]
    period_obj = {
        "act": raw_p["act"],
        "income_fy": raw_p.get("income_fy", "2025-26"),
        "assessment_year": raw_p.get("assessment_year", "2026-27"),
        "tax_year": raw_p.get("tax_year"),
    }

    def _blk() -> dict[str, Any]:
        bp: dict[str, Any] = {"net": net_s, "speculative_net": spec_s}
        if version == "0.1.1":
            bp["flags"] = []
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
