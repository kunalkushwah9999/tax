"""ESOP_RSU_FY2526: ESOP/RSU/ESPP perquisite (s.17(2)(vi)) and capital gains (s.49(2AA)).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All holding months, caps, currency policy, and
ADR-011 readings live in params/FY2025-26.json and fail closed if missing.
"""
from __future__ import annotations

import calendar
import copy
import datetime
import decimal
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "ESOP_RSU_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_INPUT_STRING_CHARS = 4096

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

AWARD_TYPES = ("ESOP", "RSU", "ESPP", "SWEAT_EQUITY")
SHARE_TYPES = ("LISTED_INDIA", "UNLISTED_INDIA", "FOREIGN_SHARE")

STCG_ORDER = ("STCG_NORMAL", "STCG_111A")
LTCG_ORDER = ("LTCG_112_NO_INDEX", "LTCG_112A")
ALL_CG_BUCKETS = ("STCG_NORMAL", "STCG_111A", "LTCG_112_NO_INDEX", "LTCG_112A")

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_SHARES = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,4})?\Z")

TOP_REQUIRED = ("period", "act", "allotments", "sales")
TOP_OPTIONAL = ("taxpayer", "apply_112a_exemption", "readings", "missing_esop_details", "deferred_esop_tax_flagged")
TAXPAYER_OPTIONAL = ("type", "residency")

ALLOT_REQUIRED = (
    "id",
    "award_type",
    "share_type",
    "exercise_date",
    "shares",
    "exercise_price_per_share_inr",
    "fmv_at_exercise_per_share_inr",
)
ALLOT_OPTIONAL = ("currency", "valuation_source_note", "eligible_startup_deferral", "grant_date")

SALE_REQUIRED = ("id", "allotment_id", "sale_date", "shares_sold", "sale_price_per_share_inr")
SALE_OPTIONAL = ("currency", "sell_expenses_inr", "stt_paid")

CLAIMS_KEYS = (
    "approved",
    "filing_ready",
    "ca_reviewed",
    "production_ready",
    "independent_ca_approved",
    "measured_scale_claim",
    "official_utility_verified",
    "public_release_authorized",
)


class PackBlockError(Exception):
    """Coded validation or scope failure mapped to SCOPE_BLOCKED envelope."""

    def __init__(self, code: str, path: str, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message
        self.extra = extra or {}


def load_params(path: Path | str | None = None) -> dict[str, Any]:
    target = PARAMS_PATH if path is None else Path(path)
    text = target.read_bytes().decode("utf-8", errors="strict")

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("MISSING_PARAMETER", "$", f"Float in params: {tok!r}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("MISSING_PARAMETER", "$", f"Duplicate param key {k!r}")
            out[k] = v
        return out

    data = json.loads(text, parse_float=_bad_float, object_pairs_hook=_no_dup)
    if not isinstance(data, dict) or not isinstance(data.get("parameters"), dict):
        raise PackBlockError("MISSING_PARAMETER", "$", "Invalid parameters document")
    return data["parameters"]


def _get_param(params: dict[str, Any], param_id: str) -> Any:
    if param_id not in params or not isinstance(params[param_id], dict) or "value" not in params[param_id]:
        raise PackBlockError("MISSING_PARAMETER", f"$.params.{param_id}", f"Missing required parameter {param_id}")
    return params[param_id]["value"]


def _parse_money(val: Any, path: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str):
        raise PackBlockError("INVALID_MONEY", path, "Money must be a 2dp ASCII string, not number or bool")
    if len(val) > max_digits:
        raise PackBlockError("INVALID_MONEY", path, "Money string exceeds max digits")
    if val == "-0.00":
        raise PackBlockError("NEGATIVE_ZERO", path, "Negative zero is forbidden")
    if val.startswith("-"):
        raise PackBlockError("NEGATIVE_NOT_ALLOWED", path, "Negative amount is forbidden")
    if not RE_MONEY_2DP.match(val):
        raise PackBlockError("INVALID_MONEY", path, f"Expected exact 2dp ASCII money string, got {val!r}")
    dec = Decimal(val)
    if dec > max_abs:
        raise PackBlockError("AMOUNT_OUT_OF_RANGE", path, f"Amount {val} exceeds ceiling")
    return dec


def _parse_shares(val: Any, path: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str):
        raise PackBlockError("INVALID_SHARES", path, "Shares quantity must be decimal string (<=4dp)")
    if len(val) > max_digits or not RE_SHARES.match(val):
        raise PackBlockError("INVALID_SHARES", path, f"Invalid shares quantity {val!r}")
    dec = Decimal(val)
    if dec <= Decimal("0"):
        raise PackBlockError("NON_POSITIVE_SHARES", path, "Shares quantity must be strictly positive")
    if dec > max_abs:
        raise PackBlockError("AMOUNT_OUT_OF_RANGE", path, "Shares quantity exceeds ceiling")
    return dec


def _parse_date(val: Any, path: str) -> datetime.date:
    if not isinstance(val, str):
        raise PackBlockError("INVALID_TYPE", path, "Date must be YYYY-MM-DD string")
    m = RE_DATE.match(val)
    if not m:
        raise PackBlockError("INVALID_DATE", path, f"Invalid YYYY-MM-DD date {val!r}")
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise PackBlockError("INVALID_DATE", path, f"Calendar error in {val!r}: {exc}") from exc


def _add_calendar_months(dt: datetime.date, months: int) -> datetime.date:
    year = dt.year + (dt.month - 1 + months) // 12
    month = (dt.month - 1 + months) % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(dt.day, last_day))


def _check_depth_and_plain(obj: Any, max_depth: int, max_digits: int) -> None:
    seen: set[int] = set()

    def _walk(node: Any, depth: int, path: str) -> None:
        if depth > max_depth:
            raise PackBlockError("INPUT_TOO_DEEP", path, f"Depth exceeds {max_depth}")
        if isinstance(node, bool) or node is None:
            return
        if isinstance(node, int):
            if len(str(node)) > max_digits:
                raise PackBlockError("INPUT_TOO_LARGE", path, "Integer literal too large")
            return
        if isinstance(node, float):
            raise PackBlockError("INVALID_TYPE", path, "JSON floats forbidden; use decimal strings")
        if isinstance(node, str):
            if len(node) > MAX_INPUT_STRING_CHARS:
                raise PackBlockError("INPUT_TOO_LARGE", path, "String exceeds 4096 chars")
            return
        obj_id = id(node)
        if obj_id in seen:
            raise PackBlockError("CYCLIC_INPUT", path, "Cyclic container forbidden")
        seen.add(obj_id)
        if isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, depth + 1, f"{path}[{idx}]")
        elif isinstance(node, dict):
            for k, v in node.items():
                if not isinstance(k, str):
                    raise PackBlockError("INVALID_TYPE", path, "Object keys must be strings")
                _walk(v, depth + 1, f"{path}.{k}")
        else:
            raise PackBlockError("INVALID_TYPE", path, f"Unsupported Python type {type(node).__name__}")
        seen.remove(obj_id)

    _walk(obj, 0, "$")


def _build_claims() -> dict[str, bool]:
    return {k: False for k in CLAIMS_KEYS}


def _scope_blocked_envelope(err: PackBlockError, loaded_readings: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "claims": _build_claims(),
        "results": None,
        "workings": {
            "steps": [],
            "alternative_total": None,
        },
        "warnings": [],
        "scope_blocked": [
            {
                "code": err.code,
                "path": err.path,
                "message": err.message,
                **err.extra,
            }
        ],
        "readings": loaded_readings or {},
    }


def _parse_reading_override(
    params: dict[str, Any],
    doc_readings: dict[str, Any] | None,
    arg_readings: dict[str, Any] | None,
    reading_id: str,
) -> str:
    meta = params.get(reading_id)
    if not isinstance(meta, dict) or "value" not in meta or "allowed_values" not in meta:
        raise PackBlockError("MISSING_PARAMETER", f"$.params.{reading_id}", f"Missing reading parameter {reading_id}")
    val = meta["value"]
    if doc_readings is not None and reading_id in doc_readings:
        val = doc_readings[reading_id]
    if arg_readings is not None and reading_id in arg_readings:
        val = arg_readings[reading_id]
    if val not in meta["allowed_values"]:
        raise PackBlockError("INVALID_READING", f"$.readings.{reading_id}", f"Invalid value {val!r}")
    return str(val)


def _validate_and_normalize(
    doc: Any,
    params: dict[str, Any],
    arg_readings: dict[str, Any] | None,
) -> dict[str, Any]:
    max_depth = int(_get_param(params, "P_MAX_JSON_DEPTH"))
    max_digits = int(_get_param(params, "P_MAX_DIGIT_CHARS"))
    max_rows = int(_get_param(params, "P_MAX_ROWS"))
    max_abs = Decimal(_get_param(params, "P_MAX_ABS_AMOUNT"))
    expected_period = _get_param(params, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params, "P_EXPECTED_ACT")
    fy_start = _parse_date(_get_param(params, "P_FY_START"), "$.params.P_FY_START")
    fy_end = _parse_date(_get_param(params, "P_FY_END"), "$.params.P_FY_END")
    allowed_taxpayers = _get_param(params, "P_ALLOWED_TAXPAYER_TYPES")
    allowed_residencies = _get_param(params, "P_ALLOWED_RESIDENCIES")
    required_currency = _get_param(params, "P_REQUIRED_CURRENCY")
    months_listed = int(_get_param(params, "L_HOLDING_MONTHS_LISTED_INDIA"))
    months_unlisted = int(_get_param(params, "L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN"))
    exempt_112a_cap = Decimal(_get_param(params, "L_112A_EXEMPT_THRESHOLD"))
    allow_intra_setoff = bool(_get_param(params, "L_ALLOW_INTRA_LOSS_SETOFF"))
    startup_deferral_supported = bool(_get_param(params, "L_STARTUP_DEFERRAL_SUPPORTED"))
    rounding_name = _get_param(params, "P_MONEY_ROUNDING")
    rounding_mode = getattr(decimal, rounding_name, None)
    if rounding_mode is None:
        raise PackBlockError("MISSING_PARAMETER", "$.params.P_MONEY_ROUNDING", f"Invalid rounding {rounding_name!r}")
    _ = _get_param(params, "P_MONEY_QUANTUM")
    _ = _get_param(params, "P_MAX_INPUT_BYTES")

    _check_depth_and_plain(doc, max_depth, max_digits)
    if not isinstance(doc, dict):
        raise PackBlockError("NOT_AN_OBJECT", "$", "Top-level input must be object")

    allowed_top = set(TOP_REQUIRED) | set(TOP_OPTIONAL)
    for k in sorted(doc.keys()):
        if k not in allowed_top:
            raise PackBlockError("UNKNOWN_FIELD", f"$.{k}", f"Unknown field {k!r}")
    for req in TOP_REQUIRED:
        if req not in doc:
            raise PackBlockError("MISSING_FIELD", f"$.{req}", f"Missing required field {req!r}")

    if doc.get("deferred_esop_tax_flagged") is True and not startup_deferral_supported:
        raise PackBlockError(
            "STARTUP_DEFERRAL_NOT_MODELLED",
            "$.deferred_esop_tax_flagged",
            "Eligible 80-IAC startup deferral u/s 192(1C) is outside scope (SCOPE_BLOCKED)",
        )
    if doc.get("deferred_esop_tax_flagged") not in (None, False):
        raise PackBlockError("INVALID_TYPE", "$.deferred_esop_tax_flagged", "Must be boolean")

    if doc.get("missing_esop_details") is True:
        raise PackBlockError(
            "ESOP_SCHEDULE_MISSING",
            "$.missing_esop_details",
            "RETURN_INPUT_V1 indicated capital gains / foreign equity without ESOP allotment and sale schedules",
        )
    if doc.get("missing_esop_details") not in (None, False):
        raise PackBlockError("INVALID_TYPE", "$.missing_esop_details", "Must be boolean")

    if doc["period"] != expected_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Expected {expected_period!r}, got {doc['period']!r}")
    if doc["act"] != expected_act:
        raise PackBlockError("ACT_UNSUPPORTED_FOR_FY2526", "$.act", f"Expected {expected_act!r}, got {doc['act']!r}")

    tp = doc.get("taxpayer")
    tp_type = "INDIVIDUAL"
    residency = "ROR"
    if tp is not None:
        if not isinstance(tp, dict):
            raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")
        for k in sorted(tp.keys()):
            if k not in TAXPAYER_OPTIONAL:
                raise PackBlockError("UNKNOWN_FIELD", f"$.taxpayer.{k}", f"Unknown field {k!r}")
        if "type" in tp:
            if not isinstance(tp["type"], str) or tp["type"] not in allowed_taxpayers:
                raise PackBlockError("NON_INDIVIDUAL_NOT_SUPPORTED", "$.taxpayer.type", f"Unsupported {tp['type']!r}")
            tp_type = tp["type"]
        if "residency" in tp:
            if not isinstance(tp["residency"], str) or tp["residency"] not in allowed_residencies:
                raise PackBlockError("UNSUPPORTED_RESIDENCY", "$.taxpayer.residency", f"Unsupported {tp['residency']!r}")
            residency = tp["residency"]

    apply_112a = doc.get("apply_112a_exemption", True)
    if not isinstance(apply_112a, bool):
        raise PackBlockError("INVALID_TYPE", "$.apply_112a_exemption", "Must be boolean")

    raw_allots = doc["allotments"]
    raw_sales = doc["sales"]
    if not isinstance(raw_allots, list) or not isinstance(raw_sales, list):
        raise PackBlockError("INVALID_TYPE", "$", "allotments and sales must be arrays")
    if len(raw_allots) > max_rows or len(raw_sales) > max_rows:
        raise PackBlockError("INPUT_TOO_LARGE", "$", f"Row count exceeds P_MAX_ROWS ({max_rows})")

    allots: dict[str, dict[str, Any]] = {}
    allowed_allot_keys = set(ALLOT_REQUIRED) | set(ALLOT_OPTIONAL)
    for idx, item in enumerate(raw_allots):
        p = f"$.allotments[{idx}]"
        if not isinstance(item, dict):
            raise PackBlockError("INVALID_TYPE", p, "Allotment entry must be object")
        for k in sorted(item.keys()):
            if k not in allowed_allot_keys:
                raise PackBlockError("UNKNOWN_FIELD", f"{p}.{k}", f"Unknown field {k!r}")
        for req in ALLOT_REQUIRED:
            if req not in item:
                raise PackBlockError("MISSING_FIELD", f"{p}.{req}", f"Missing field {req!r}")

        aid = item["id"]
        if not isinstance(aid, str) or not RE_ASCII_ID.match(aid) or len(aid) > 64:
            raise PackBlockError("INVALID_ID", f"{p}.id", f"Invalid allotment id {aid!r}")
        if aid in allots:
            raise PackBlockError("DUPLICATE_ALLOTMENT_ID", f"{p}.id", f"Duplicate allotment id {aid!r}")

        atype = item["award_type"]
        if not isinstance(atype, str) or atype not in AWARD_TYPES:
            raise PackBlockError("INVALID_ENUM", f"{p}.award_type", f"Must be one of {AWARD_TYPES}")

        stype = item["share_type"]
        if not isinstance(stype, str) or stype not in SHARE_TYPES:
            raise PackBlockError("INVALID_ENUM", f"{p}.share_type", f"Must be one of {SHARE_TYPES}")

        ex_date = _parse_date(item["exercise_date"], f"{p}.exercise_date")
        if ex_date > fy_end:
            raise PackBlockError(
                "EXERCISE_DATE_AFTER_FY",
                f"{p}.exercise_date",
                f"Exercise date {ex_date.isoformat()} falls after FY2025-26 end {fy_end.isoformat()}",
            )

        if "grant_date" in item:
            gdate = _parse_date(item["grant_date"], f"{p}.grant_date")
            if gdate > ex_date:
                raise PackBlockError("GRANT_AFTER_EXERCISE", f"{p}.grant_date", "grant_date cannot follow exercise_date")

        cur = item.get("currency", required_currency)
        if not isinstance(cur, str):
            raise PackBlockError("INVALID_TYPE", f"{p}.currency", "currency must be string")
        if cur != required_currency:
            raise PackBlockError(
                "FOREIGN_CURRENCY_NOT_MODELLED",
                f"{p}.currency",
                f"Only {required_currency} permitted; convert foreign RSU/ESOP figures upstream before calling pack.",
            )

        deferral = item.get("eligible_startup_deferral", False)
        if not isinstance(deferral, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.eligible_startup_deferral", "Must be boolean")
        if deferral and not startup_deferral_supported:
            raise PackBlockError(
                "STARTUP_DEFERRAL_NOT_MODELLED",
                f"{p}.eligible_startup_deferral",
                "Eligible startup perquisite tax deferral u/s 17(2)(vi) proviso & s.192(1C) is excluded (SCOPE_BLOCKED)",
            )

        fmv_raw = item["fmv_at_exercise_per_share_inr"]
        if fmv_raw is None:
            raise PackBlockError(
                "FMV_REQUIRED_USER_SUPPLIED",
                f"{p}.fmv_at_exercise_per_share_inr",
                "User must supply FMV at exercise; ESOP_RSU_FY2526 never computes Rule 3(8)/(9) FMV",
            )
        fmv = _parse_money(fmv_raw, f"{p}.fmv_at_exercise_per_share_inr", max_abs, max_digits)
        ex_price = _parse_money(item["exercise_price_per_share_inr"], f"{p}.exercise_price_per_share_inr", max_abs, max_digits)
        shares = _parse_shares(item["shares"], f"{p}.shares", max_abs, max_digits)

        vnote = item.get("valuation_source_note")
        if stype in ("UNLISTED_INDIA", "FOREIGN_SHARE"):
            if not isinstance(vnote, str) or not vnote.strip() or not vnote.isascii():
                raise PackBlockError(
                    "VALUATION_SOURCE_NOTE_REQUIRED",
                    f"{p}.valuation_source_note",
                    f"Non-empty ASCII valuation_source_note is required for {stype} (e.g., Rule 3(9) merchant banker / SBI TTBR reference)",
                )
        elif vnote is not None and (not isinstance(vnote, str) or not vnote.isascii()):
            raise PackBlockError("INVALID_TYPE", f"{p}.valuation_source_note", "valuation_source_note must be ASCII string")

        allots[aid] = {
            "id": aid,
            "award_type": atype,
            "share_type": stype,
            "exercise_date": ex_date,
            "in_fy_exercise": fy_start <= ex_date <= fy_end,
            "shares": shares,
            "exercise_price": ex_price,
            "fmv": fmv,
            "underwater": fmv < ex_price,
            "valuation_source_note": vnote or "",
            "sold_accum": Decimal("0"),
        }

    sales: list[dict[str, Any]] = []
    seen_sale_ids: set[str] = set()
    allowed_sale_keys = set(SALE_REQUIRED) | set(SALE_OPTIONAL)
    for idx, item in enumerate(raw_sales):
        p = f"$.sales[{idx}]"
        if not isinstance(item, dict):
            raise PackBlockError("INVALID_TYPE", p, "Sale entry must be object")
        for k in sorted(item.keys()):
            if k not in allowed_sale_keys:
                raise PackBlockError("UNKNOWN_FIELD", f"{p}.{k}", f"Unknown field {k!r}")
        for req in SALE_REQUIRED:
            if req not in item:
                raise PackBlockError("MISSING_FIELD", f"{p}.{req}", f"Missing field {req!r}")

        sid = item["id"]
        if not isinstance(sid, str) or not RE_ASCII_ID.match(sid) or len(sid) > 64:
            raise PackBlockError("INVALID_ID", f"{p}.id", f"Invalid sale id {sid!r}")
        if sid in seen_sale_ids:
            raise PackBlockError("DUPLICATE_SALE_ID", f"{p}.id", f"Duplicate sale id {sid!r}")
        seen_sale_ids.add(sid)

        aid = item["allotment_id"]
        if not isinstance(aid, str) or aid not in allots:
            raise PackBlockError("UNKNOWN_ALLOTMENT_ID", f"{p}.allotment_id", f"Referenced allotment {aid!r} not found")
        lot = allots[aid]

        sdate = _parse_date(item["sale_date"], f"{p}.sale_date")
        if sdate < fy_start or sdate > fy_end:
            raise PackBlockError("SALE_DATE_OUTSIDE_FY", f"{p}.sale_date", f"Sale date {sdate.isoformat()} outside FY2025-26")
        if sdate < lot["exercise_date"]:
            raise PackBlockError(
                "SALE_BEFORE_EXERCISE_DATE",
                f"{p}.sale_date",
                f"Sale date {sdate.isoformat()} precedes exercise date {lot['exercise_date'].isoformat()}",
            )

        cur = item.get("currency", required_currency)
        if cur != required_currency:
            raise PackBlockError("FOREIGN_CURRENCY_NOT_MODELLED", f"{p}.currency", f"Only {required_currency} allowed")

        shares_sold = _parse_shares(item["shares_sold"], f"{p}.shares_sold", max_abs, max_digits)
        if lot["sold_accum"] + shares_sold > lot["shares"]:
            raise PackBlockError(
                "SALE_EXCEEDS_ALLOTTED_SHARES",
                f"{p}.shares_sold",
                f"Cumulative shares sold ({lot['sold_accum'] + shares_sold}) exceed allotted shares ({lot['shares']}) on {aid}",
            )
        lot["sold_accum"] += shares_sold

        sale_price = _parse_money(item["sale_price_per_share_inr"], f"{p}.sale_price_per_share_inr", max_abs, max_digits)
        sell_exp = _parse_money(item["sell_expenses_inr"], f"{p}.sell_expenses_inr", max_abs, max_digits) if "sell_expenses_inr" in item else ZERO

        stt = item.get("stt_paid", lot["share_type"] == "LISTED_INDIA")
        if not isinstance(stt, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.stt_paid", "stt_paid must be boolean")

        sales.append(
            {
                "id": sid,
                "allotment_id": aid,
                "share_type": lot["share_type"],
                "exercise_date": lot["exercise_date"],
                "sale_date": sdate,
                "shares_sold": shares_sold,
                "sale_price": sale_price,
                "fmv": lot["fmv"],
                "exercise_price": lot["exercise_price"],
                "underwater": lot["underwater"],
                "sell_expenses": sell_exp,
                "stt_paid": stt,
            }
        )

    doc_readings = doc.get("readings")
    if doc_readings is not None:
        if not isinstance(doc_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.readings", "readings must be object")
        for rk in sorted(doc_readings.keys()):
            if rk not in ("RD-ESOP-01", "RD-ESOP-02"):
                raise PackBlockError("UNKNOWN_READING", f"$.readings.{rk}", f"Unknown reading {rk!r}")
    if arg_readings is not None:
        if not isinstance(arg_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.arg_readings", "readings argument must be object")
        for rk in sorted(arg_readings.keys()):
            if rk not in ("RD-ESOP-01", "RD-ESOP-02"):
                raise PackBlockError("UNKNOWN_READING", f"$.arg_readings.{rk}", f"Unknown reading {rk!r}")

    rd_holding = _parse_reading_override(params, doc_readings, arg_readings, "RD-ESOP-01")
    rd_underwater = _parse_reading_override(params, doc_readings, arg_readings, "RD-ESOP-02")

    return {
        "taxpayer": {"type": tp_type, "residency": residency},
        "apply_112a_exemption": apply_112a,
        "months_listed": months_listed,
        "months_unlisted": months_unlisted,
        "exempt_112a_cap": exempt_112a_cap,
        "allow_intra_setoff": allow_intra_setoff,
        "rounding_mode": rounding_mode,
        "allots": sorted(allots.values(), key=lambda x: (x["exercise_date"].isoformat(), x["id"])),
        "sales": sorted(sales, key=lambda x: (x["sale_date"].isoformat(), x["id"])),
        "readings": {"RD-ESOP-01": rd_holding, "RD-ESOP-02": rd_underwater},
    }


def _fmt(val: Decimal, mode: str) -> str:
    return f"{val.quantize(CENT, rounding=mode):.2f}"


def _evaluate(norm: dict[str, Any], rd_holding: str, rd_underwater: str) -> dict[str, Any]:
    mode = norm["rounding_mode"]

    # Stage 1: FY2025-26 Salary perquisite
    total_perquisite = ZERO
    allot_rows: list[dict[str, Any]] = []
    for lot in norm["allots"]:
        raw_perq = (lot["fmv"] - lot["exercise_price"]) * lot["shares"]
        taxable_perq = raw_perq.quantize(CENT, rounding=mode) if (lot["in_fy_exercise"] and raw_perq > ZERO) else ZERO
        total_perquisite += taxable_perq
        allot_rows.append(
            {
                "id": lot["id"],
                "award_type": lot["award_type"],
                "share_type": lot["share_type"],
                "exercise_date": lot["exercise_date"].isoformat(),
                "exercised_in_fy": lot["in_fy_exercise"],
                "shares": str(lot["shares"]),
                "exercise_price_per_share_inr": _fmt(lot["exercise_price"], mode),
                "fmv_at_exercise_per_share_inr": _fmt(lot["fmv"], mode),
                "perquisite_taxable_fy2526": _fmt(taxable_perq, mode),
                "underwater_exercise": lot["underwater"],
            }
        )

    # Stage 2: Sale Capital Gains
    gross_buckets: dict[str, Decimal] = {b: ZERO for b in ALL_CG_BUCKETS}
    sale_rows: list[dict[str, Any]] = []
    for s in norm["sales"]:
        days = (s["sale_date"] - s["exercise_date"]).days
        months_req = norm["months_listed"] if s["share_type"] == "LISTED_INDIA" else norm["months_unlisted"]
        if rd_holding == "CALENDAR_MONTHS":
            cutoff = _add_calendar_months(s["exercise_date"], months_req)
            is_long = s["sale_date"] > cutoff
        else:
            days_req = 365 if months_req == 12 else 730
            is_long = days > days_req

        term = "LONG" if is_long else "SHORT"
        if s["share_type"] == "LISTED_INDIA" and s["stt_paid"]:
            bucket = "LTCG_112A" if is_long else "STCG_111A"
        else:
            bucket = "LTCG_112_NO_INDEX" if is_long else "STCG_NORMAL"

        if rd_underwater == "HIGHER_OF_FMV_AND_PRICE_PAID":
            cost_unit = s["fmv"] if s["fmv"] >= s["exercise_price"] else s["exercise_price"]
        else:
            cost_unit = s["fmv"]

        proceeds_exact = s["sale_price"] * s["shares_sold"]
        cost_exact = cost_unit * s["shares_sold"]
        gain = (proceeds_exact - cost_exact - s["sell_expenses"]).quantize(CENT, rounding=mode)
        gross_buckets[bucket] += gain

        sale_rows.append(
            {
                "id": s["id"],
                "allotment_id": s["allotment_id"],
                "sale_date": s["sale_date"].isoformat(),
                "holding_days": days,
                "term": term,
                "bucket": bucket,
                "shares_sold": str(s["shares_sold"]),
                "proceeds": _fmt(proceeds_exact, mode),
                "cost_of_acquisition": _fmt(cost_exact, mode),
                "sell_expenses": _fmt(s["sell_expenses"], mode),
                "gain": f"-{_fmt(-gain, mode)}" if gain < ZERO else _fmt(gain, mode),
            }
        )

    # Intra-pack s.70 set-off across resulting buckets
    net_buckets = {b: (gross_buckets[b] if gross_buckets[b] > ZERO else ZERO) for b in ALL_CG_BUCKETS}
    loss_pools = {
        "STCL": sum((-gross_buckets[b] for b in STCG_ORDER if gross_buckets[b] < ZERO), ZERO),
        "LTCL": sum((-gross_buckets[b] for b in LTCG_ORDER if gross_buckets[b] < ZERO), ZERO),
    }

    if norm["allow_intra_setoff"]:
        rem_stcl = loss_pools["STCL"]
        rem_ltcl = loss_pools["LTCL"]
        for b in STCG_ORDER:
            used = min(rem_stcl, net_buckets[b])
            net_buckets[b] -= used
            rem_stcl -= used
        for b in LTCG_ORDER:
            used_l = min(rem_ltcl, net_buckets[b])
            net_buckets[b] -= used_l
            rem_ltcl -= used_l
        for b in LTCG_ORDER:
            used_s = min(rem_stcl, net_buckets[b])
            net_buckets[b] -= used_s
            rem_stcl -= used_s
    else:
        rem_stcl = loss_pools["STCL"]
        rem_ltcl = loss_pools["LTCL"]

    ltcg_112a_before = net_buckets["LTCG_112A"]
    exempt_112a_used = ZERO
    if norm["apply_112a_exemption"] and ltcg_112a_before > ZERO:
        exempt_112a_used = min(ltcg_112a_before, norm["exempt_112a_cap"])
        net_buckets["LTCG_112A"] = ltcg_112a_before - exempt_112a_used

    cg_total = sum(net_buckets.values(), ZERO)
    return {
        "perquisite_taxable": _fmt(total_perquisite, mode),
        "net_buckets": {b: _fmt(net_buckets[b], mode) for b in ALL_CG_BUCKETS},
        "ltcg_112a_before_exemption": _fmt(ltcg_112a_before, mode),
        "s112a_exemption_applied": _fmt(exempt_112a_used, mode),
        "capital_gains_taxable_total": _fmt(cg_total, mode),
        "loss_remaining": {
            "STCL": _fmt(rem_stcl, mode),
            "LTCL": _fmt(rem_ltcl, mode),
        },
        "allotments": allot_rows,
        "sales": sale_rows,
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    return run(doc, params=params, readings=readings)


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    loaded_readings: dict[str, Any] = {}
    try:
        loaded_params = load_params() if params is None else params
        norm = _validate_and_normalize(doc, loaded_params, readings)
        loaded_readings = copy.deepcopy(norm["readings"])
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc, loaded_readings=loaded_readings)

    rd_hold = norm["readings"]["RD-ESOP-01"]
    rd_uw = norm["readings"]["RD-ESOP-02"]
    primary = _evaluate(norm, rd_hold, rd_uw)

    alt_total: dict[str, Any] = {}
    warnings: list[dict[str, Any]] = []

    other_hold = "EXACT_DAYS_365_730" if rd_hold == "CALENDAR_MONTHS" else "CALENDAR_MONTHS"
    alt_h = _evaluate(norm, other_hold, rd_uw)
    if alt_h["net_buckets"] != primary["net_buckets"] or alt_h["loss_remaining"] != primary["loss_remaining"]:
        alt_total["ESOP:RD-ESOP-01"] = {
            "reading_id": "RD-ESOP-01",
            "alternative_reading": other_hold,
            "net_buckets": alt_h["net_buckets"],
            "capital_gains_taxable_total": alt_h["capital_gains_taxable_total"],
            "loss_remaining": alt_h["loss_remaining"],
        }

    other_uw = "HIGHER_OF_FMV_AND_PRICE_PAID" if rd_uw == "FMV_ONLY_S49_2AA" else "FMV_ONLY_S49_2AA"
    alt_u = _evaluate(norm, rd_hold, other_uw)
    if alt_u["net_buckets"] != primary["net_buckets"] or alt_u["loss_remaining"] != primary["loss_remaining"]:
        alt_total["ESOP:RD-ESOP-02"] = {
            "reading_id": "RD-ESOP-02",
            "alternative_reading": other_uw,
            "net_buckets": alt_u["net_buckets"],
            "capital_gains_taxable_total": alt_u["capital_gains_taxable_total"],
            "loss_remaining": alt_u["loss_remaining"],
        }

    if any(lot["underwater"] for lot in norm["allots"]):
        warnings.append(
            {
                "code": "UNDERWATER_ESOP_EXERCISE_ZERO_PERQUISITE",
                "severity": "INFO",
                "message_key": "esop.info.UNDERWATER_EXERCISE",
                "step_id": "W-ESOP-1",
                "message": "One or more exercises had FMV < exercise price; taxable perquisite floored at 0.00.",
            }
        )

    if Decimal(primary["s112a_exemption_applied"]) > ZERO:
        warnings.append(
            {
                "code": "S112A_EXEMPTION_AGGREGATE_NOTE",
                "severity": "INFO",
                "message_key": "esop.info.S112A_AGGREGATE_CAP",
                "step_id": "W-ESOP-2",
                "message": "Applied annual s.112A Rs 1,25,000 threshold locally; disable apply_112a_exemption when aggregating with CG_FY2526.",
            }
        )

    if alt_total:
        warnings.append(
            {
                "code": "ORDER_DEPENDENT",
                "severity": "WARN",
                "message_key": "esop.warn.ORDER_DEPENDENT",
                "step_id": "W-ESOP-ALT",
                "message": f"Outcome depends on reading(s) {', '.join(sorted(alt_total.keys()))}; see workings.alternative_total.",
            }
        )

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "claims": _build_claims(),
        "results": {
            "period": _get_param(loaded_params, "P_EXPECTED_PERIOD"),
            "act": _get_param(loaded_params, "P_EXPECTED_ACT"),
            "taxpayer": norm["taxpayer"],
            "perquisite_taxable": primary["perquisite_taxable"],
            "capital_gains": {
                "buckets": primary["net_buckets"],
                "ltcg_112a_before_exemption": primary["ltcg_112a_before_exemption"],
                "s112a_exemption_applied": primary["s112a_exemption_applied"],
                "taxable_total": primary["capital_gains_taxable_total"],
                "loss_remaining": primary["loss_remaining"],
            },
            "allotments": primary["allotments"],
            "sales": primary["sales"],
        },
        "workings": {
            "steps": [
                {
                    "step_id": "W-ESOP-1",
                    "description": f"Evaluated {len(norm['allots'])} allotment(s) u/s 17(2)(vi); FY2025-26 perquisite_taxable = {primary['perquisite_taxable']}.",
                },
                {
                    "step_id": "W-ESOP-2",
                    "description": f"Evaluated {len(norm['sales'])} sale(s) with s.49(2AA) cost basis and s.2(42A) holding test; net CG = {primary['capital_gains_taxable_total']}.",
                },
            ],
            "alternative_total": alt_total if alt_total else None,
        },
        "warnings": warnings,
        "scope_blocked": [],
        "readings": loaded_readings,
    }


def run_json(text_or_bytes: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        loaded_params = load_params() if params is None else params
        max_bytes = int(_get_param(loaded_params, "P_MAX_INPUT_BYTES"))
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)

    if isinstance(text_or_bytes, bytes):
        if len(text_or_bytes) > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Exceeds {max_bytes} bytes"))
        try:
            text = text_or_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return _scope_blocked_envelope(PackBlockError("INVALID_ENCODING", "$", "Invalid UTF-8"))
    elif isinstance(text_or_bytes, str):
        if len(text_or_bytes.encode("utf-8", errors="replace")) > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Exceeds {max_bytes} bytes"))
        text = text_or_bytes
    else:
        return _scope_blocked_envelope(PackBlockError("INVALID_TYPE", "$", "Input must be str or bytes"))

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("INVALID_TYPE", "$", f"JSON float {tok!r} forbidden")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("DUPLICATE_KEY", "$", f"Duplicate JSON key {k!r}")
            out[k] = v
        return out

    try:
        doc = json.loads(text, parse_float=_bad_float, object_pairs_hook=_no_dup)
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)
    except json.JSONDecodeError as exc:
        return _scope_blocked_envelope(PackBlockError("INVALID_JSON", "$", f"Invalid JSON: {exc.msg}"))
    return run(doc, params=loaded_params, readings=readings)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Extract ESOP_RSU_FY2526 skeleton from RETURN_INPUT_V1.

    Blocks cleanly via deferred_esop_tax_flagged when screening.deferred_esop_tax=true
    (STARTUP_DEFERRAL_NOT_MODELLED) and via missing_esop_details when capital_gains/unlisted
    screening requires itemized ESOP schedules not yet in RETURN_INPUT_V1 v1.0.
    """
    if not isinstance(return_input, dict):
        raise PackBlockError("INVALID_TYPE", "$", "return_input must be dict")
    taxpayer_in = return_input.get("taxpayer", {})
    if not isinstance(taxpayer_in, dict):
        raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")

    screening = return_input.get("screening", {})
    if not isinstance(screening, dict):
        screening = {}

    period_in = return_input.get("period", {})
    if isinstance(period_in, dict):
        act_str = period_in.get("act", "ITA_1961")
        fy_raw = period_in.get("income_fy")
        period_str = f"FY{fy_raw}" if isinstance(fy_raw, str) and not fy_raw.startswith("FY") else (fy_raw or "UNSPECIFIED")
    else:
        act_str = return_input.get("act", "ITA_1961")
        period_str = period_in if isinstance(period_in, str) else "FY2025-26"

    out: dict[str, Any] = {
        "period": period_str,
        "act": act_str,
        "taxpayer": {
            "type": taxpayer_in.get("type", "INDIVIDUAL"),
            "residency": taxpayer_in.get("residency", "ROR"),
        },
        "allotments": [],
        "sales": [],
    }
    if screening.get("deferred_esop_tax"):
        out["deferred_esop_tax_flagged"] = True
    elif screening.get("capital_gains") or screening.get("unlisted_equity"):
        out["missing_esop_details"] = True
    return out


def to_ici_part(
    result: dict[str, Any],
    template_ici: dict[str, Any] | None = None,
    add_perquisite_to_salary: bool = True,
) -> dict[str, Any]:
    """Emit ICI 0.1.0 fragment with perquisite_taxable (salary) and ESOP capital gains."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED" or not isinstance(result.get("results"), dict):
        raise PackBlockError("NOT_CALCULATED", "$", "Cannot export ICI fragment from non-calculated result")

    res = result["results"]
    perq = Decimal(res["perquisite_taxable"])
    buckets = res["capital_gains"]["buckets"]
    loss_rem = res["capital_gains"]["loss_remaining"]

    special_list = []
    for b in ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX"):
        val = buckets[b]
        if Decimal(val) > ZERO:
            special_list.append({"bucket": b, "amount": val})

    cf_out: dict[str, str] = {}
    if Decimal(loss_rem["STCL"]) > ZERO:
        cf_out["STCL"] = loss_rem["STCL"]
    if Decimal(loss_rem["LTCL"]) > ZERO:
        cf_out["LTCL"] = loss_rem["LTCL"]

    if template_ici is None:
        return {
            "salary": {"perquisite_taxable": res["perquisite_taxable"]},
            "capital_gains": {
                "normal_rate": buckets["STCG_NORMAL"],
                "special": special_list,
            },
            "set_off": {"applied": {}, "carry_forward_out": cf_out},
        }

    ici_doc = copy.deepcopy(template_ici)

    def _patch_block(block: dict[str, Any]) -> None:
        if add_perquisite_to_salary and perq > ZERO:
            cur_sal = Decimal(block["heads"]["salary"]["net"])
            block["heads"]["salary"]["net"] = f"{(cur_sal + perq).quantize(CENT):.2f}"
        block["heads"]["capital_gains"] = {
            "normal_rate": buckets["STCG_NORMAL"],
            "special": copy.deepcopy(special_list),
        }
        merged_cf = dict(block["set_off"].get("carry_forward_out", {}))
        for k, v in cf_out.items():
            merged_cf[k] = v
        block["set_off"]["carry_forward_out"] = merged_cf

    if "by_regime" in ici_doc:
        for reg in ("NEW", "OLD"):
            if reg in ici_doc["by_regime"]:
                _patch_block(ici_doc["by_regime"][reg])
    else:
        _patch_block(ici_doc)
    return ici_doc
