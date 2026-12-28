"""LOTMATCH_FY2526: Capital gains lot matching engine for shares and units (Python stdlib only).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
All legal constants, holding-period thresholds, grandfathering rules, and policy bounds live in
params/FY2025-26.json and are loaded by parameter ID (fail-closed on missing parameter).
Rounding policy: unit costs and allocation ratios are never rounded mid-way; only final rupee
amounts per matched pair are quantized to 2 decimals with ROUND_HALF_UP.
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

PACK_ID = "LOTMATCH_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"

ZERO = Decimal("0.00")
QTY_ZERO = Decimal("0.000")
CENT = Decimal("0.01")
QTY_QUANT = Decimal(1).scaleb(-3)

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_RATE_DEC = re.compile(r"^(0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")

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

TOP_REQUIRED = ("period", "act", "asset_class", "lots", "sales")
TOP_OPTIONAL = ("matching_method", "corporate_actions", "readings", "account_id", "missing_lot_details")
LOT_REQUIRED = ("id", "date", "quantity", "unit_cost", "expenses")
LOT_OPTIONAL = ("fmv_2018_01_31", "has_unadjusted_corporate_action", "is_stt_excluded")
SALE_REQUIRED = ("date", "quantity", "price", "expenses")
SALE_OPTIONAL = ("id", "lot_allocations", "has_unadjusted_corporate_action", "is_stt_excluded")
ALLOC_REQUIRED = ("lot_id", "quantity")


class PackBlockError(Exception):
    """Coded validation or scope failure converted to SCOPE_BLOCKED envelope."""

    def __init__(self, code: str, path: str, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message
        self.extra = extra or {}


def load_params(path: Path | str | None = None) -> dict[str, Any]:
    """Load FY2025-26 parameter table strictly without floats."""
    target = PARAMS_PATH if path is None else Path(path)
    raw = target.read_bytes()
    text = raw.decode("utf-8", errors="strict")

    def _reject_float(tok: str) -> Any:
        raise PackBlockError("MISSING_PARAMETER", "$", f"Unexpected float in params: {tok!r}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("MISSING_PARAMETER", "$", f"Duplicate key in params: {k!r}")
            out[k] = v
        return out

    return json.loads(text, parse_float=_reject_float, object_pairs_hook=_no_dup)


class ParamStore:
    """Typed fail-closed parameter accessor; never falls back to hidden defaults."""

    def __init__(self, raw_params: dict[str, Any], reading_overrides: dict[str, str] | None = None) -> None:
        if not isinstance(raw_params, dict):
            raise PackBlockError("MISSING_PARAMETER", "$", "Parameters root must be an object")
        for req_section in ("period", "legal", "asset_classes", "reading", "product_policy"):
            if req_section not in raw_params or not isinstance(raw_params[req_section], dict):
                raise PackBlockError("MISSING_PARAMETER", f"$.params.{req_section}", f"Missing parameter section {req_section!r}")
        self.raw = raw_params
        self.period = raw_params["period"]
        self.legal_tab = raw_params["legal"]
        self.asset_classes = raw_params["asset_classes"]
        self.reading_tab = raw_params["reading"]
        self.policy_tab = raw_params["product_policy"]
        self.reading_overrides = dict(reading_overrides or {})

    def _legal_entry(self, pid: str) -> dict[str, Any]:
        entry = self.legal_tab.get(pid)
        if not isinstance(entry, dict) or "value" not in entry:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Missing legal parameter {pid!r}")
        return entry

    def legal_str(self, pid: str) -> str:
        val = self._legal_entry(pid)["value"]
        if not isinstance(val, str) or not val:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected string parameter {pid!r}")
        return val

    def legal_int(self, pid: str) -> int:
        val = self._legal_entry(pid)["value"]
        if isinstance(val, bool):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected int string parameter {pid!r}")
        if isinstance(val, int):
            return val
        if isinstance(val, str) and re.fullmatch(r"[0-9]+", val):
            return int(val)
        raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid int parameter {pid!r}")

    def legal_bool(self, pid: str) -> bool:
        val = self._legal_entry(pid)["value"]
        if not isinstance(val, bool):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected boolean parameter {pid!r}")
        return val

    def legal_list(self, pid: str) -> list[str]:
        val = self._legal_entry(pid)["value"]
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected string list parameter {pid!r}")
        return list(val)

    def legal_map(self, pid: str) -> dict[str, Any]:
        val = self._legal_entry(pid)["value"]
        if not isinstance(val, dict):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected mapping parameter {pid!r}")
        return dict(val)

    def policy_str(self, pid: str) -> str:
        entry = self.policy_tab.get(pid)
        if not isinstance(entry, dict) or not isinstance(entry.get("value"), str):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.product_policy.{pid}", f"Missing policy parameter {pid!r}")
        return entry["value"]

    def policy_int(self, pid: str) -> int:
        entry = self.policy_tab.get(pid)
        val = entry.get("value") if isinstance(entry, dict) else None
        if type(val) is not int:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.product_policy.{pid}", f"Missing integer policy {pid!r}")
        return val

    def asset_spec(self, asset_class: str) -> dict[str, Any]:
        spec = self.asset_classes.get(asset_class)
        if not isinstance(spec, dict) or "holding_months_param" not in spec or "grandfathering_eligible" not in spec:
            raise PackBlockError(
                "ASSET_CLASS_UNSUPPORTED",
                "$.asset_class",
                f"Asset class {asset_class!r} is not supported in {PACK_ID}",
            )
        return spec

    def reading_entry(self, rid: str) -> dict[str, Any]:
        entry = self.reading_tab.get(rid)
        if not isinstance(entry, dict) or "default" not in entry or "alternative" not in entry or "values" not in entry:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.reading.{rid}", f"Missing reading parameter {rid!r}")
        return entry

    def reading_value(self, rid: str) -> str:
        entry = self.reading_entry(rid)
        val = self.reading_overrides.get(rid, entry["default"])
        if val not in entry["values"]:
            raise PackBlockError("INPUT_ENUM", f"$.readings.{rid}", f"Unsupported reading {val!r} for {rid}")
        return val


def _claims_false() -> dict[str, bool]:
    return {k: False for k in CLAIMS_KEYS}


def _envelope_blocked(errors: list[dict[str, Any]], workings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "workings": workings or [],
        "warnings": [],
        "scope_blocked": errors,
    }


def _check_depth_and_types(obj: Any, path: str, depth: int, max_depth: int, seen: set[int]) -> None:
    if depth > max_depth:
        raise PackBlockError("INPUT_TOO_DEEP", path, f"JSON nesting depth exceeds {max_depth}")
    if obj is None or isinstance(obj, (bool, int, str)):
        return
    if isinstance(obj, float):
        raise PackBlockError("INPUT_FLOAT_NOT_ALLOWED", path, "Float values are forbidden; use decimal strings")
    oid = id(obj)
    if oid in seen:
        raise PackBlockError("INPUT_TOO_DEEP", path, "Cyclic object structure is forbidden")
    seen.add(oid)
    try:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str):
                    raise PackBlockError("INPUT_TYPE", path, "Object keys must be strings")
                _check_depth_and_types(v, f"{path}.{k}", depth + 1, max_depth, seen)
            return
        if isinstance(obj, list):
            for idx, item in enumerate(obj):
                _check_depth_and_types(item, f"{path}[{idx}]", depth + 1, max_depth, seen)
            return
        raise PackBlockError("INPUT_TYPE", path, f"Unsupported value type {type(obj).__name__}")
    finally:
        seen.remove(oid)


def parse_strict_json(raw: str | bytes, store: ParamStore) -> Any:
    max_bytes = store.policy_int("PP_MAX_INPUT_BYTES")
    max_depth = store.policy_int("PP_MAX_JSON_DEPTH")
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes")
        if raw.startswith(b"\xef\xbb\xbf"):
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM is not allowed")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackBlockError("INPUT_BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > max_bytes:
            raise PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes")
        if raw.startswith("\ufeff"):
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM is not allowed")
        text = raw
    else:
        raise PackBlockError("INPUT_TYPE", "$", "Expected JSON str or bytes")

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("INPUT_FLOAT_NOT_ALLOWED", "$", f"Float literal not allowed: {tok!r}")

    def _bad_const(tok: str) -> Any:
        raise PackBlockError("INPUT_NONFINITE_NUMBER", "$", f"Non-finite constant not allowed: {tok!r}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("INPUT_DUPLICATE_KEY", f"$.{k}", f"Duplicate JSON key {k!r}")
            out[k] = v
        return out

    try:
        parsed = json.loads(text, parse_float=_bad_float, parse_constant=_bad_const, object_pairs_hook=_no_dup)
    except PackBlockError:
        raise
    except RecursionError as exc:
        raise PackBlockError("INPUT_TOO_DEEP", "$", "JSON nesting too deep") from exc
    except Exception as exc:
        raise PackBlockError("INPUT_BAD_JSON", "$", f"Malformed JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise PackBlockError("INPUT_NOT_OBJECT", "$", "Top-level JSON value must be an object")
    _check_depth_and_types(parsed, "$", 0, max_depth, set())
    return parsed


def _check_keys(obj: Any, required: tuple[str, ...], optional: tuple[str, ...], path: str) -> None:
    if not isinstance(obj, dict):
        raise PackBlockError("INPUT_NOT_OBJECT" if path == "$" else "INPUT_TYPE", path, "Expected JSON object")
    for req in required:
        if req not in obj:
            raise PackBlockError("INPUT_MISSING_FIELD", f"{path}.{req}", f"Missing required field {req!r}")
    allowed = set(required) | set(optional)
    for k in sorted(obj):
        if k not in allowed:
            raise PackBlockError("INPUT_UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")


def _parse_ascii_id(val: Any, path: str, max_len: int) -> str:
    if not isinstance(val, str):
        raise PackBlockError("INPUT_TYPE", path, "Expected string identifier")
    if not val or len(val) > max_len or not RE_ASCII_ID.fullmatch(val):
        raise PackBlockError("INPUT_STRING_INVALID", path, "Identifier must be 1..64 ASCII [A-Za-z0-9_.-] chars")
    return val


def _parse_date(val: Any, path: str) -> datetime.date:
    if not isinstance(val, str):
        raise PackBlockError("INPUT_TYPE", path, "Expected YYYY-MM-DD date string")
    m = RE_DATE.fullmatch(val)
    if not m:
        raise PackBlockError("INPUT_DATE_INVALID", path, "Date must strictly match YYYY-MM-DD")
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise PackBlockError("INPUT_DATE_INVALID", path, f"Invalid calendar date: {exc}") from exc


def _parse_decimal_string(
    val: Any,
    path: str,
    *,
    max_int_digits: int,
    min_decimals: int,
    max_decimals: int,
    allow_zero: bool,
    money_err_code: str = "INPUT_MONEY_FORMAT",
) -> Decimal:
    if isinstance(val, bool):
        raise PackBlockError("INPUT_MONEY_NOT_STRING", path, "Expected decimal string, got bool")
    if isinstance(val, (int, float)):
        raise PackBlockError("INPUT_MONEY_NOT_STRING", path, "Expected decimal string, got number")
    if not isinstance(val, str):
        raise PackBlockError("INPUT_MONEY_NOT_STRING", path, "Expected decimal string")
    if len(val) > max_int_digits + max_decimals + 4:
        raise PackBlockError("INPUT_MONEY_TOO_LARGE", path, "Numeric string too long")
    if val == "-0.00" or re.fullmatch(r"-0(?:\.0+)?", val):
        raise PackBlockError("INPUT_MONEY_NEGATIVE_ZERO", path, "Negative zero is not allowed")
    if val.startswith("-"):
        if re.fullmatch(r"-(0|[1-9][0-9]*)(?:\.[0-9]+)?", val):
            raise PackBlockError("INPUT_MONEY_NEGATIVE", path, "Negative values are not allowed here")
        raise PackBlockError(money_err_code, path, "Invalid negative string format")
    if not val.isascii() or not RE_RATE_DEC.fullmatch(val):
        raise PackBlockError(money_err_code, path, "Value must be canonical ASCII decimal without leading zeros, signs, commas, whitespace, or exponent")
    if "." in val:
        int_part, frac_part = val.split(".", 1)
    else:
        int_part, frac_part = val, ""
    if len(int_part) > max_int_digits:
        raise PackBlockError("INPUT_MONEY_TOO_LARGE", path, f"Integer part exceeds {max_int_digits} digits")
    if len(frac_part) < min_decimals or len(frac_part) > max_decimals:
        raise PackBlockError(money_err_code, path, f"Expected {min_decimals}..{max_decimals} decimal places")
    d = Decimal(val)
    if not allow_zero and d <= ZERO:
        raise PackBlockError(money_err_code, path, "Value must be strictly positive")
    return d


def _parse_money_2dp(val: Any, path: str, store: ParamStore) -> Decimal:
    places = store.policy_int("PP_MONEY_PLACES")
    max_int = store.policy_int("PP_MAX_MONEY_INT_DIGITS")
    return _parse_decimal_string(
        val,
        path,
        max_int_digits=max_int,
        min_decimals=places,
        max_decimals=places,
        allow_zero=True,
        money_err_code="INPUT_MONEY_FORMAT",
    )


def _parse_rate_dec(val: Any, path: str, store: ParamStore) -> Decimal:
    min_places = store.policy_int("PP_MONEY_PLACES")
    max_places = store.policy_int("PP_RATE_MAX_DECIMALS")
    max_int = store.policy_int("PP_MAX_MONEY_INT_DIGITS")
    return _parse_decimal_string(
        val,
        path,
        max_int_digits=max_int,
        min_decimals=min_places,
        max_decimals=max_places,
        allow_zero=True,
        money_err_code="INPUT_MONEY_FORMAT",
    )


def _parse_qty(val: Any, path: str, store: ParamStore) -> Decimal:
    max_places = store.policy_int("PP_QTY_MAX_DECIMALS")
    max_int = store.policy_int("PP_MAX_MONEY_INT_DIGITS")
    return _parse_decimal_string(
        val,
        path,
        max_int_digits=max_int,
        min_decimals=0,
        max_decimals=max_places,
        allow_zero=False,
        money_err_code="INPUT_QUANTITY_INVALID",
    )


def _quantize_money(val: Decimal, store: ParamStore) -> Decimal:
    rounding_name = store.policy_str("PP_ROUNDING_MODE")
    places = store.policy_int("PP_MONEY_PLACES")
    quantum = Decimal(1).scaleb(-places)
    rounding_const = getattr(decimal, rounding_name, None)
    if rounding_const is None:
        raise PackBlockError("MISSING_PARAMETER", "$.params.product_policy.PP_ROUNDING_MODE", f"Unknown rounding mode {rounding_name!r}")
    out = val.quantize(quantum, rounding=rounding_const)
    return ZERO if out == ZERO else out


def _fmt_money(val: Decimal, store: ParamStore) -> str:
    return format(_quantize_money(val, store), "f")


def _fmt_qty(val: Decimal, store: ParamStore) -> str:
    places = store.policy_int("PP_QTY_MAX_DECIMALS")
    quantum = Decimal(1).scaleb(-places)
    out = val.quantize(quantum)
    return format(QTY_ZERO if out == QTY_ZERO else out, "f")


def _add_calendar_months(dt: datetime.date, months: int, store: ParamStore) -> datetime.date:
    months_per_yr = store.policy_int("PP_MONTHS_PER_YEAR")
    month_start = store.policy_int("PP_MONTH_START_INDEX")
    total_m = dt.year * months_per_yr + (dt.month - month_start) + months
    ty, tm0 = divmod(total_m, months_per_yr)
    tm = tm0 + month_start
    last_day = calendar.monthrange(ty, tm)[1]
    return datetime.date(ty, tm, min(dt.day, last_day))


def _classify_term(
    buy_date: datetime.date,
    sell_date: datetime.date,
    holding_months: int,
    basis: str,
    days_alt_map: dict[str, Any],
    store: ParamStore,
) -> str:
    if basis == "CALENDAR_MONTHS":
        cutoff = _add_calendar_months(buy_date, holding_months, store)
        return "LONG" if sell_date > cutoff else "SHORT"
    if basis == "EXACT_DAYS_365_730":
        key = str(holding_months)
        if key not in days_alt_map:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.L_HOLDING_DAYS_THRESHOLD_ALT.{key}", f"Missing alt days threshold for {key} months")
        thresh = int(days_alt_map[key])
        return "LONG" if (sell_date - buy_date).days > thresh else "SHORT"
    raise PackBlockError("INPUT_ENUM", "$.readings.RD-LM-01", f"Unknown holding period basis {basis!r}")


def _validate_and_normalize(doc: Any, store: ParamStore) -> dict[str, Any]:
    _check_keys(doc, TOP_REQUIRED, TOP_OPTIONAL, "$")
    max_str = store.policy_int("PP_MAX_STRING_LENGTH")
    max_items = store.policy_int("PP_MAX_LIST_ITEMS")
    fy_end = _parse_date(store.policy_str("PP_FY_END_DATE"), "$.params.PP_FY_END_DATE")
    fy_start = _parse_date(store.policy_str("PP_FY_START_DATE"), "$.params.PP_FY_START_DATE")

    exp_period = f"FY{store.period['income_fy']}"
    if doc["period"] != exp_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Only {exp_period!r} is supported")
    if doc["act"] != store.period["act"]:
        raise PackBlockError("ACT_MISMATCH", "$.act", f"Only {store.period['act']!r} is supported")

    if not isinstance(doc["asset_class"], str):
        raise PackBlockError("INPUT_TYPE", "$.asset_class", "Expected string asset_class")
    asset_class = doc["asset_class"]
    asset_spec = store.asset_spec(asset_class)
    holding_months = store.legal_int(asset_spec["holding_months_param"])

    default_method = store.legal_str("L_DEFAULT_MATCHING_METHOD")
    allowed_methods = store.legal_list("L_ALLOWED_MATCHING_METHODS")
    avg_classes = store.legal_list("L_AVERAGE_COST_ALLOWED_CLASSES")
    method = doc.get("matching_method", default_method)
    if not isinstance(method, str):
        raise PackBlockError("INPUT_TYPE", "$.matching_method", "Expected string matching_method")
    if method == "AVERAGE_COST":
        if asset_class not in avg_classes:
            raise PackBlockError(
                "AVERAGE_COST_NOT_PERMITTED",
                "$.matching_method",
                "Average cost is not permitted for shares/units under s.45(2A) and Circular 768",
            )
    elif method not in allowed_methods:
        raise PackBlockError("MATCHING_METHOD_UNSUPPORTED", "$.matching_method", f"Unsupported matching method {method!r}")

    if "account_id" in doc and doc["account_id"] is not None:
        account_id = _parse_ascii_id(doc["account_id"], "$.account_id", max_str)
    else:
        account_id = None

    corp_actions = doc.get("corporate_actions", [])
    if not isinstance(corp_actions, list):
        raise PackBlockError("INPUT_TYPE", "$.corporate_actions", "Expected list for corporate_actions")
    if len(corp_actions) > 0:
        raise PackBlockError(
            "CORPORATE_ACTION_NOT_MODELLED",
            "$.corporate_actions",
            "Automatic bonus/split corporate action adjustment is not modelled; supply adjusted lots directly",
        )
    if "missing_lot_details" in doc:
        if not isinstance(doc["missing_lot_details"], bool):
            raise PackBlockError("INPUT_TYPE", "$.missing_lot_details", "Expected boolean")
        if doc["missing_lot_details"] is True:
            raise PackBlockError(
                "CAPITAL_GAINS_LOT_INPUT_MISSING",
                "$.missing_lot_details",
                "Capital gains screening is true but structured purchase/sale lot details were not supplied",
            )

    gf_cutoff = _parse_date(store.legal_str("L_GRANDFATHERING_CUTOFF_ACQ_DATE"), "$.params.L_GRANDFATHERING_CUTOFF_ACQ_DATE")
    gf_sale_min = _parse_date(store.legal_str("L_GRANDFATHERING_SALE_MIN_DATE"), "$.params.L_GRANDFATHERING_SALE_MIN_DATE")
    gf_eligible_classes = store.legal_list("L_GRANDFATHERING_ELIGIBLE_CLASSES")
    gf_rule = store.legal_str("L_GRANDFATHERING_RULE")
    gf_req_lt = store.legal_bool("L_GRANDFATHERING_REQUIRES_LONG_TERM")
    if gf_rule != "HIGHER_OF_ACTUAL_AND_LOWER_OF_FMV_AND_SALE":
        raise PackBlockError("MISSING_PARAMETER", "$.params.L_GRANDFATHERING_RULE", "Unsupported grandfathering rule")

    raw_lots = doc["lots"]
    if not isinstance(raw_lots, list):
        raise PackBlockError("INPUT_TYPE", "$.lots", "Expected list for lots")
    if len(raw_lots) > max_items:
        raise PackBlockError("INPUT_LIST_TOO_LONG", "$.lots", f"lots exceeds {max_items} items")

    lots: list[dict[str, Any]] = []
    seen_lot_ids: set[str] = set()
    for idx, raw_lot in enumerate(raw_lots):
        lp = f"$.lots[{idx}]"
        _check_keys(raw_lot, LOT_REQUIRED, LOT_OPTIONAL, lp)
        lid = _parse_ascii_id(raw_lot["id"], f"{lp}.id", max_str)
        if lid in seen_lot_ids:
            raise PackBlockError("DUPLICATE_ID", f"{lp}.id", f"Duplicate lot id {lid!r}")
        seen_lot_ids.add(lid)
        if raw_lot.get("has_unadjusted_corporate_action", False) is True:
            raise PackBlockError(
                "CORPORATE_ACTION_NOT_MODELLED",
                f"{lp}.has_unadjusted_corporate_action",
                "Unadjusted corporate action on lot is not modelled; supply adjusted quantity and cost",
            )
        if "has_unadjusted_corporate_action" in raw_lot and not isinstance(raw_lot["has_unadjusted_corporate_action"], bool):
            raise PackBlockError("INPUT_TYPE", f"{lp}.has_unadjusted_corporate_action", "Expected boolean")
        if "is_stt_excluded" in raw_lot:
            if not isinstance(raw_lot["is_stt_excluded"], bool):
                raise PackBlockError("INPUT_TYPE", f"{lp}.is_stt_excluded", "Expected boolean")
            if raw_lot["is_stt_excluded"] is False:
                raise PackBlockError("STT_INCLUDED_IN_EXPENSES", f"{lp}.is_stt_excluded", "STT is not deductible under s.48 7th proviso")
        bdate = _parse_date(raw_lot["date"], f"{lp}.date")
        if bdate > fy_end:
            raise PackBlockError("LOT_DATE_AFTER_PERIOD_END", f"{lp}.date", f"Purchase date {bdate.isoformat()} exceeds period end {fy_end.isoformat()}")
        qty = _parse_qty(raw_lot["quantity"], f"{lp}.quantity", store)
        ucost = _parse_rate_dec(raw_lot["unit_cost"], f"{lp}.unit_cost", store)
        exp = _parse_money_2dp(raw_lot["expenses"], f"{lp}.expenses", store)
        fmv = None
        if "fmv_2018_01_31" in raw_lot and raw_lot["fmv_2018_01_31"] is not None:
            if asset_class not in gf_eligible_classes or not bool(asset_spec["grandfathering_eligible"]):
                raise PackBlockError("FMV_2018_NOT_APPLICABLE", f"{lp}.fmv_2018_01_31", f"s.55(2)(ac) FMV is not applicable to {asset_class}")
            if bdate > gf_cutoff:
                raise PackBlockError("FMV_2018_NOT_APPLICABLE", f"{lp}.fmv_2018_01_31", f"s.55(2)(ac) FMV applies only to acquisitions on or before {gf_cutoff.isoformat()}")
            fmv = _parse_rate_dec(raw_lot["fmv_2018_01_31"], f"{lp}.fmv_2018_01_31", store)
        lots.append({
            "idx": idx,
            "id": lid,
            "date": bdate,
            "qty": qty,
            "unit_cost": ucost,
            "expenses": exp,
            "fmv_2018_01_31": fmv,
        })

    raw_sales = doc["sales"]
    if not isinstance(raw_sales, list):
        raise PackBlockError("INPUT_TYPE", "$.sales", "Expected list for sales")
    if len(raw_sales) > max_items:
        raise PackBlockError("INPUT_LIST_TOO_LONG", "$.sales", f"sales exceeds {max_items} items")

    sales: list[dict[str, Any]] = []
    seen_sale_ids: set[str] = set()
    for idx, raw_sale in enumerate(raw_sales):
        sp = f"$.sales[{idx}]"
        _check_keys(raw_sale, SALE_REQUIRED, SALE_OPTIONAL, sp)
        if "id" in raw_sale:
            sid = _parse_ascii_id(raw_sale["id"], f"{sp}.id", max_str)
        else:
            sid = f"S{idx + 1}"
        if sid in seen_sale_ids:
            raise PackBlockError("DUPLICATE_ID", f"{sp}.id", f"Duplicate sale id {sid!r}")
        seen_sale_ids.add(sid)
        if raw_sale.get("has_unadjusted_corporate_action", False) is True:
            raise PackBlockError(
                "CORPORATE_ACTION_NOT_MODELLED",
                f"{sp}.has_unadjusted_corporate_action",
                "Unadjusted corporate action on sale is not modelled",
            )
        if "has_unadjusted_corporate_action" in raw_sale and not isinstance(raw_sale["has_unadjusted_corporate_action"], bool):
            raise PackBlockError("INPUT_TYPE", f"{sp}.has_unadjusted_corporate_action", "Expected boolean")
        if "is_stt_excluded" in raw_sale:
            if not isinstance(raw_sale["is_stt_excluded"], bool):
                raise PackBlockError("INPUT_TYPE", f"{sp}.is_stt_excluded", "Expected boolean")
            if raw_sale["is_stt_excluded"] is False:
                raise PackBlockError("STT_INCLUDED_IN_EXPENSES", f"{sp}.is_stt_excluded", "STT is not deductible under s.48 7th proviso")
        sdate = _parse_date(raw_sale["date"], f"{sp}.date")
        if sdate > fy_end:
            raise PackBlockError("SALE_DATE_AFTER_PERIOD_END", f"{sp}.date", f"Sale date {sdate.isoformat()} exceeds period end {fy_end.isoformat()}")
        sqty = _parse_qty(raw_sale["quantity"], f"{sp}.quantity", store)
        sprice = _parse_rate_dec(raw_sale["price"], f"{sp}.price", store)
        sexp = _parse_money_2dp(raw_sale["expenses"], f"{sp}.expenses", store)

        allocs = None
        if method == "SPECIFIC_ID":
            if "lot_allocations" not in raw_sale or raw_sale["lot_allocations"] is None:
                raise PackBlockError("ALLOCATION_MISMATCH", f"{sp}.lot_allocations", "SPECIFIC_ID requires lot_allocations on every sale")
            raw_allocs = raw_sale["lot_allocations"]
            if not isinstance(raw_allocs, list) or len(raw_allocs) == 0:
                raise PackBlockError("ALLOCATION_MISMATCH", f"{sp}.lot_allocations", "lot_allocations must be a non-empty list")
            if len(raw_allocs) > max_items:
                raise PackBlockError("INPUT_LIST_TOO_LONG", f"{sp}.lot_allocations", f"lot_allocations exceeds {max_items} items")
            allocs = []
            seen_alloc_lots: set[str] = set()
            for aidx, ra in enumerate(raw_allocs):
                ap = f"{sp}.lot_allocations[{aidx}]"
                _check_keys(ra, ALLOC_REQUIRED, (), ap)
                alid = _parse_ascii_id(ra["lot_id"], f"{ap}.lot_id", max_str)
                if alid in seen_alloc_lots:
                    raise PackBlockError("ALLOCATION_MISMATCH", f"{ap}.lot_id", f"Duplicate lot_id {alid!r} in sale allocations")
                seen_alloc_lots.add(alid)
                aqty = _parse_qty(ra["quantity"], f"{ap}.quantity", store)
                allocs.append({"lot_id": alid, "qty": aqty, "path": ap})
        elif "lot_allocations" in raw_sale and raw_sale["lot_allocations"] is not None:
            raise PackBlockError("INPUT_CONFLICTING_FIELDS", f"{sp}.lot_allocations", f"lot_allocations is allowed only with SPECIFIC_ID, not {method}")

        sales.append({
            "idx": idx,
            "id": sid,
            "date": sdate,
            "in_current_fy": sdate >= fy_start,
            "qty": sqty,
            "price": sprice,
            "expenses": sexp,
            "lot_allocations": allocs,
        })

    return {
        "period": doc["period"],
        "act": doc["act"],
        "asset_class": asset_class,
        "holding_months": holding_months,
        "method": method,
        "account_id": account_id,
        "gf_cutoff": gf_cutoff,
        "gf_sale_min": gf_sale_min,
        "gf_eligible": asset_class in gf_eligible_classes and bool(asset_spec["grandfathering_eligible"]),
        "gf_req_lt": gf_req_lt,
        "lots": lots,
        "sales": sales,
    }


def _run_matching(
    norm: dict[str, Any],
    basis: str,
    days_alt_map: dict[str, Any],
    store: ParamStore,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Execute deterministic matching under a given holding-period basis."""
    lots_state = [dict(l, remaining=l["qty"]) for l in norm["lots"]]
    lots_by_id = {l["id"]: l for l in lots_state}
    fifo_lots = sorted(lots_state, key=lambda l: (l["date"], l["idx"]))
    ordered_sales = sorted(norm["sales"], key=lambda s: (s["date"], s["idx"]))

    matched_pairs: list[dict[str, Any]] = []
    block_errors: list[dict[str, Any]] = []
    warnings_seen: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_warn(code: str, severity: str, path: str, message: str) -> None:
        key = (code, severity, path)
        if key not in warnings_seen:
            warnings_seen[key] = {"code": code, "severity": severity, "path": path, "message": message}

    if norm["method"] == "SPECIFIC_ID":
        add_warn(
            "SPECIFIC_ID_DEMAT_CHECK",
            "WARN",
            "$.matching_method",
            "Specific identification is valid only for non-demat distinct certificates; demat holdings must use FIFO per s.45(2A) and Circular 768.",
        )

    for sale in ordered_sales:
        sp = f"$.sales[{sale['idx']}]"
        if not sale["in_current_fy"]:
            add_warn(
                "HISTORICAL_SALE_INCLUDED",
                "INFO",
                sp,
                f"Sale {sale['id']} dated {sale['date'].isoformat()} precedes FY2025-26 start; matched to keep lot inventory accurate.",
            )
        if sale["expenses"] > ZERO:
            add_warn(
                "EXPENSES_STT_EXCLUSION_ASSUMED",
                "INFO",
                f"{sp}.expenses",
                "Transfer expenses are assumed to exclude Securities Transaction Tax (STT disallowed under s.48 7th proviso).",
            )

        alloc_pairs: list[tuple[dict[str, Any], Decimal]] = []
        if norm["method"] == "FIFO":
            need = sale["qty"]
            for lot in fifo_lots:
                if need == QTY_ZERO:
                    break
                if lot["date"] > sale["date"] or lot["remaining"] == QTY_ZERO:
                    continue
                take = min(need, lot["remaining"])
                lot["remaining"] -= take
                need -= take
                alloc_pairs.append((lot, take))
            if need > QTY_ZERO:
                avail = sale["qty"] - need
                block_errors.append({
                    "code": "SELL_EXCEEDS_HOLDING",
                    "path": sp,
                    "message": f"Sale {sale['id']} on {sale['date'].isoformat()} needs {_fmt_qty(sale['qty'], store)}, only {_fmt_qty(avail, store)} available in lots bought on or before sale date (short by {_fmt_qty(need, store)}).",
                    "sale_id": sale["id"],
                    "unmatched_quantity": _fmt_qty(need, store),
                    "available_quantity": _fmt_qty(avail, store),
                })
                continue
        else:  # SPECIFIC_ID
            alloc_sum = sum((a["qty"] for a in sale["lot_allocations"]), QTY_ZERO)
            if alloc_sum != sale["qty"]:
                code = "SELL_EXCEEDS_HOLDING" if alloc_sum > sale["qty"] else "ALLOCATION_MISMATCH"
                block_errors.append({
                    "code": code,
                    "path": f"{sp}.lot_allocations",
                    "message": f"Sale {sale['id']} allocations sum {_fmt_qty(alloc_sum, store)} != sale quantity {_fmt_qty(sale['qty'], store)}.",
                    "sale_id": sale["id"],
                })
                continue
            bad_sale = False
            pending_takes: list[tuple[dict[str, Any], Decimal]] = []
            for alloc in sale["lot_allocations"]:
                lot = lots_by_id.get(alloc["lot_id"])
                if lot is None:
                    block_errors.append({
                        "code": "SELL_EXCEEDS_HOLDING",
                        "path": alloc["path"],
                        "message": f"Allocated lot {alloc['lot_id']!r} does not exist.",
                        "sale_id": sale["id"],
                    })
                    bad_sale = True
                    continue
                if lot["date"] > sale["date"]:
                    block_errors.append({
                        "code": "SELL_EXCEEDS_HOLDING",
                        "path": alloc["path"],
                        "message": f"Allocated lot {lot['id']!r} ({lot['date'].isoformat()}) is bought after sale date {sale['date'].isoformat()}.",
                        "sale_id": sale["id"],
                    })
                    bad_sale = True
                    continue
                if alloc["qty"] > lot["remaining"]:
                    block_errors.append({
                        "code": "SELL_EXCEEDS_HOLDING",
                        "path": alloc["path"],
                        "message": f"Sale {sale['id']} requests {_fmt_qty(alloc['qty'], store)} from lot {lot['id']!r}, remaining is {_fmt_qty(lot['remaining'], store)}.",
                        "sale_id": sale["id"],
                        "unmatched_quantity": _fmt_qty(alloc["qty"] - lot["remaining"], store),
                    })
                    bad_sale = True
                    continue
                pending_takes.append((lot, alloc["qty"]))
            if bad_sale:
                continue
            for lot, take in pending_takes:
                lot["remaining"] -= take
                alloc_pairs.append((lot, take))

        for lot, take in alloc_pairs:
            if lot["expenses"] > ZERO:
                add_warn(
                    "EXPENSES_STT_EXCLUSION_ASSUMED",
                    "INFO",
                    f"$.lots[{lot['idx']}].expenses",
                    "Purchase expenses are assumed to exclude Securities Transaction Tax (STT disallowed under s.48 7th proviso).",
                )
            hdays = (sale["date"] - lot["date"]).days
            if hdays == 0:
                add_warn(
                    "SAME_DAY_BUY_SELL_CHECK",
                    "WARN",
                    sp,
                    f"Same-day buy ({lot['id']}) and sell ({sale['id']}) on {sale['date'].isoformat()}: verify actual delivery; non-delivery intraday trades fall under s.43(5) speculative business, not capital gains.",
                )
            term = _classify_term(lot["date"], sale["date"], norm["holding_months"], basis, days_alt_map, store)

            gf_applied = False
            eff_ucost = lot["unit_cost"]
            if (
                norm["gf_eligible"]
                and lot["date"] <= norm["gf_cutoff"]
                and sale["date"] >= norm["gf_sale_min"]
                and (not norm["gf_req_lt"] or term == "LONG")
            ):
                if lot["fmv_2018_01_31"] is not None:
                    eff_ucost = max(lot["unit_cost"], min(lot["fmv_2018_01_31"], sale["price"]))
                    gf_applied = True
                else:
                    add_warn(
                        "GRANDFATHERING_FMV_MISSING",
                        "WARN",
                        f"$.lots[{lot['idx']}]",
                        f"Lot {lot['id']} acquired on or before {norm['gf_cutoff'].isoformat()} has no fmv_2018_01_31; actual cost used (may overstate LTCG if FMV on 31-Jan-2018 was higher).",
                    )

            # High-precision intermediate arithmetic; no mid-way rounding of cost per unit or ratios.
            acq_cost_raw = take * eff_ucost
            buy_exp_raw = (lot["expenses"] * take) / lot["qty"]
            total_cost_raw = acq_cost_raw + buy_exp_raw
            proceeds_raw = take * sale["price"]
            sell_exp_raw = (sale["expenses"] * take) / sale["qty"]

            cost_2dp = _quantize_money(total_cost_raw, store)
            acq_2dp = _quantize_money(acq_cost_raw, store)
            buy_exp_2dp = _quantize_money(buy_exp_raw, store)
            proceeds_2dp = _quantize_money(proceeds_raw, store)
            sell_exp_2dp = _quantize_money(sell_exp_raw, store)

            matched_pairs.append({
                "lot_id": lot["id"],
                "sale_id": sale["id"],
                "lot_date": lot["date"].isoformat(),
                "sale_date": sale["date"].isoformat(),
                "in_current_fy": sale["in_current_fy"],
                "quantity": _fmt_qty(take, store),
                "cost": format(cost_2dp, "f"),
                "cost_excluding_buy_expenses": format(acq_2dp, "f"),
                "buy_expenses": format(buy_exp_2dp, "f"),
                "proceeds": format(proceeds_2dp, "f"),
                "expenses": format(sell_exp_2dp, "f"),
                "holding_days": hdays,
                "term": term,
                "grandfathering_applied": gf_applied,
            })

    if block_errors:
        return [], [], {}, sorted(warnings_seen.values(), key=lambda w: (w["code"], w["path"])), block_errors

    remaining_lots = [
        {
            "lot_id": l["id"],
            "lot_date": l["date"].isoformat(),
            "remaining_quantity": _fmt_qty(l["remaining"], store),
            "unit_cost": format(l["unit_cost"], "f"),
        }
        for l in fifo_lots
        if l["remaining"] > QTY_ZERO
    ]

    def _agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "pair_count": len(rows),
            "quantity": _fmt_qty(sum((Decimal(r["quantity"]) for r in rows), QTY_ZERO), store),
            "cost": _fmt_money(sum((Decimal(r["cost"]) for r in rows), ZERO), store),
            "proceeds": _fmt_money(sum((Decimal(r["proceeds"]) for r in rows), ZERO), store),
            "expenses": _fmt_money(sum((Decimal(r["expenses"]) for r in rows), ZERO), store),
        }

    fy_pairs = [p for p in matched_pairs if p["in_current_fy"]]
    summary = {
        "matched_count": len(matched_pairs),
        "current_fy_matched_count": len(fy_pairs),
        "short_term": _agg([p for p in matched_pairs if p["term"] == "SHORT"]),
        "long_term": _agg([p for p in matched_pairs if p["term"] == "LONG"]),
        "total": _agg(matched_pairs),
    }
    return matched_pairs, remaining_lots, summary, sorted(warnings_seen.values(), key=lambda w: (w["code"], w["path"])), []


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Validate input, run lot matching, check ADR-011 holding-period reading, and return standard 7-key envelope."""
    try:
        raw_params = load_params() if params is None else params
        base_store = ParamStore(raw_params, readings)
        if isinstance(doc, (str, bytes)):
            parsed = parse_strict_json(doc, base_store)
        elif isinstance(doc, dict):
            _check_depth_and_types(doc, "$", 0, base_store.policy_int("PP_MAX_JSON_DEPTH"), set())
            parsed = doc
        else:
            raise PackBlockError("INPUT_NOT_OBJECT", "$", "Top-level input must be a JSON object or JSON string/bytes")

        doc_readings = dict(readings or {})
        if "readings" in parsed and parsed["readings"] is not None:
            if not isinstance(parsed["readings"], dict):
                raise PackBlockError("INPUT_TYPE", "$.readings", "readings must be an object")
            for rk, rv in parsed["readings"].items():
                if not isinstance(rv, str):
                    raise PackBlockError("INPUT_TYPE", f"$.readings.{rk}", "reading override must be string")
                base_store.reading_entry(rk)
                if rk not in doc_readings:
                    doc_readings[rk] = rv

        store = ParamStore(raw_params, doc_readings)
        with decimal.localcontext() as ctx:
            ctx.prec = store.policy_int("PP_DECIMAL_PRECISION")
            norm = _validate_and_normalize(parsed, store)

            primary_basis = store.reading_value("RD-LM-01")
            rd_entry = store.reading_entry("RD-LM-01")
            alt_basis = rd_entry["alternative"] if primary_basis == rd_entry["default"] else rd_entry["default"]
            days_alt_map = store.legal_map("L_HOLDING_DAYS_THRESHOLD_ALT")

            pairs, rem_lots, summary, warnings, errs = _run_matching(norm, primary_basis, days_alt_map, store)
            if errs:
                max_err = store.policy_int("PP_MAX_REPORTED_ERRORS")
                return _envelope_blocked(errs[:max_err])

            alt_pairs, _alt_rem, alt_summary, _alt_warn, alt_errs = _run_matching(norm, alt_basis, days_alt_map, store)
            order_dependent = False
            alt_total = None
            if not alt_errs and (
                [(p["term"], p["lot_id"], p["sale_id"]) for p in alt_pairs]
                != [(p["term"], p["lot_id"], p["sale_id"]) for p in pairs]
            ):
                order_dependent = True
                alt_total = {
                    "reading_id": "RD-LM-01",
                    "basis_used": primary_basis,
                    "alternative_basis": alt_basis,
                    "primary_long_term_proceeds": summary["long_term"]["proceeds"],
                    "alternative_long_term_proceeds": alt_summary["long_term"]["proceeds"],
                    "primary_short_term_proceeds": summary["short_term"]["proceeds"],
                    "alternative_short_term_proceeds": alt_summary["short_term"]["proceeds"],
                }
                warnings.append({
                    "code": rd_entry["warning_code"],
                    "severity": "WARN",
                    "path": "$.sales",
                    "message": (
                        f"Leap-year holding period boundary differs between {primary_basis} and {alt_basis}; "
                        "see workings.alternative_total and OPEN_QUESTIONS.md."
                    ),
                })

            workings = {
                "parameter_period": store.period["income_fy"],
                "holding_months_threshold": norm["holding_months"],
                "holding_period_basis": primary_basis,
                "order_dependent": order_dependent,
                "alternative_total": alt_total,
                "rounding_mode": store.policy_str("PP_ROUNDING_MODE"),
                "readings_used": {"RD-LM-01": primary_basis},
            }

            return {
                "pack_id": PACK_ID,
                "pack_version": PACK_VERSION,
                "status": "CALCULATED_UNAPPROVED",
                "results": {
                    "period": norm["period"],
                    "act": norm["act"],
                    "asset_class": norm["asset_class"],
                    "matching_method": norm["method"],
                    "account_id": norm["account_id"],
                    "holding_period_basis": primary_basis,
                    "matched_pairs": pairs,
                    "remaining_lots": rem_lots,
                    "summary": summary,
                    "claims": _claims_false(),
                },
                "workings": workings,
                "warnings": sorted(warnings, key=lambda w: (w["code"], w["path"])),
                "scope_blocked": [],
            }
    except PackBlockError as exc:
        err = {"code": exc.code, "path": exc.path, "message": exc.message}
        err.update(exc.extra)
        return _envelope_blocked([err])
    except Exception:
        return _envelope_blocked([{"code": "INTERNAL_ERROR", "path": "$", "message": "Unexpected internal error; no figures returned."}])


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Standard pack entrypoint; never raises on user input."""
    return compute(doc, params=params, readings=readings)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Strict JSON text entrypoint; never raises on malformed JSON."""
    return compute(raw, params=params, readings=readings)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Section 8 pure adapter: map RETURN_INPUT_V1 (+ optional lotmatch payload) into LOTMATCH input.

    RETURN_INPUT_V1 v1.0 does not carry purchase-lot/sale arrays directly; if an optional
    'capital_gains_lotmatch' dict is supplied, extract it cleanly. If screening.capital_gains
    is false and no payload is supplied, return an empty LISTED_EQUITY schedule. If
    screening.capital_gains is true without lot rows, return an invalid/incomplete marker so
    downstream/caller blocks fail closed rather than guessing zero gains.
    """
    if not isinstance(return_input, dict):
        raise PackBlockError("INPUT_NOT_OBJECT", "$", "return_input must be a dict")
    period_obj = return_input.get("period")
    if not isinstance(period_obj, dict) or period_obj.get("act") != "ITA_1961" or not isinstance(period_obj.get("income_fy"), str):
        raise PackBlockError("PERIOD_MISMATCH", "$.period", "Only ITA_1961 income_fy is supported")
    period_str = f"FY{period_obj['income_fy']}"
    ext = return_input.get("capital_gains_lotmatch")
    if ext is not None:
        if not isinstance(ext, dict):
            raise PackBlockError("INPUT_TYPE", "$.capital_gains_lotmatch", "Expected object")
        out = copy.deepcopy(ext)
        out.setdefault("period", period_str)
        out.setdefault("act", period_obj["act"])
        return out
    screening = return_input.get("screening") or {}
    if isinstance(screening, dict) and screening.get("capital_gains") is True:
        # Caller flagged capital gains in screening without lot data: pass an unmodelled marker
        # that triggers SCOPE_BLOCKED cleanly rather than silently computing zero gains.
        return {
            "period": period_str,
            "act": period_obj["act"],
            "asset_class": "LISTED_EQUITY",
            "lots": [],
            "sales": [],
            "missing_lot_details": True,
        }
    return {
        "period": period_str,
        "act": period_obj["act"],
        "asset_class": "LISTED_EQUITY",
        "lots": [],
        "sales": [],
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Section 8 pure adapter: emit ICI 0.1.0 heads.capital_gains placeholder fragment or full ICI doc.

    LOTMATCH computes matched cost/proceeds/term pairs; bucket classification (STCG_111A, LTCG_112A,
    LTCG_112_NO_INDEX) and intra-head loss set-off belong to CG_FY2526 (ADR-012). Therefore
    to_ici_part refuses non-zero matched proceeds without CG classification or emits zeroed
    capital_gains head when matched_count == 0, and validates cleanly against ICI_0_1 shape.
    """
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackBlockError("INPUT_TYPE", "$", "to_ici_part requires a CALCULATED_UNAPPROVED LOTMATCH result")
    res = result.get("results") or {}
    summary = res.get("summary") or {}
    matched_count = summary.get("matched_count", 0)
    if matched_count != 0:
        raise PackBlockError(
            "CG_CLASSIFICATION_REQUIRED",
            "$.results.matched_pairs",
            "Matched lots must be classified into tax buckets by CG_FY2526 before emitting ICI 0.1.0 gains",
        )
    cg_fragment = {
        "normal_rate": "0.00",
        "special": [],
    }
    if template_ici is None:
        return {"heads": {"capital_gains": cg_fragment}}
    doc = copy.deepcopy(template_ici)
    if "heads" in doc and isinstance(doc["heads"], dict):
        doc["heads"]["capital_gains"] = cg_fragment
    elif "by_regime" in doc and isinstance(doc["by_regime"], dict):
        for reg in ("NEW", "OLD"):
            if reg in doc["by_regime"] and isinstance(doc["by_regime"][reg], dict):
                doc["by_regime"][reg]["heads"]["capital_gains"] = copy.deepcopy(cg_fragment)
    return doc


if __name__ == "__main__":
    import sys
    raw_in = sys.stdin.read()
    print(json.dumps(run_json(raw_in), indent=2, sort_keys=True))
