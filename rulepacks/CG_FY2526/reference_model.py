"""CG_FY2526: Capital gains classification, s.112A exemption, and s.70 intra-head loss set-off.

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All legal numbers, rates, thresholds, holding periods, and
loss-ordering readings live in params/FY2025-26.json (loaded by ID, fail-closed on missing).
Resident-individual basic-exemption shortfall interplay belongs to LIABILITY_FY2526 (SPEC.md).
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

PACK_ID = "CG_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

BUCKETS_ORDER = (
    "STCG_NORMAL",
    "STCG_111A",
    "LTCG_112_INDEXED_OPTION",
    "LTCG_112_NO_INDEX",
    "LTCG_112A",
)
STCG_BUCKETS = ("STCG_NORMAL", "STCG_111A")
LTCG_BUCKETS = ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")
ICI_SPECIAL_BUCKETS = ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION")

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")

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

TOP_REQUIRED = ("period", "act", "rows")
TOP_OPTIONAL = ("brought_forward_losses", "readings", "missing_cg_details")
ROW_REQUIRED = ("asset_class", "proceeds", "cost", "expenses")
ROW_OPTIONAL = (
    "id",
    "lot_id",
    "sale_id",
    "lot_date",
    "sale_date",
    "in_current_fy",
    "term",
    "stt_paid",
    "stt_paid_on_acquisition",
    "stt_exempt_notification_60_2018",
    "indexed_cost",
    "eligible_for_indexation_option",
    "is_stt_excluded",
    "quantity",
    "holding_days",
    "grandfathering_applied",
    "cost_excluding_buy_expenses",
    "buy_expenses",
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

    return json.loads(text, parse_float=_bad_float, object_pairs_hook=_no_dup)


class ParamStore:
    def __init__(self, raw_params: dict[str, Any], reading_overrides: dict[str, str] | None = None) -> None:
        if not isinstance(raw_params, dict):
            raise PackBlockError("MISSING_PARAMETER", "$", "Parameters root must be object")
        for sec in ("period", "legal", "asset_classes", "reading", "product_policy"):
            if sec not in raw_params or not isinstance(raw_params[sec], dict):
                raise PackBlockError("MISSING_PARAMETER", f"$.params.{sec}", f"Missing param section {sec!r}")
        self.period = raw_params["period"]
        self.legal_tab = raw_params["legal"]
        self.asset_classes = raw_params["asset_classes"]
        self.reading_tab = raw_params["reading"]
        self.policy_tab = raw_params["product_policy"]
        self.reading_overrides = dict(reading_overrides or {})

    def _legal(self, pid: str) -> dict[str, Any]:
        e = self.legal_tab.get(pid)
        if not isinstance(e, dict) or "value" not in e:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Missing parameter {pid!r}")
        return e

    def legal_str(self, pid: str) -> str:
        v = self._legal(pid)["value"]
        if not isinstance(v, str) or not v:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected string {pid!r}")
        return v

    def legal_money(self, pid: str) -> Decimal:
        v = self.legal_str(pid)
        if not RE_MONEY_2DP.fullmatch(v):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid money param {pid!r}")
        return Decimal(v)

    def legal_int(self, pid: str) -> int:
        v = self._legal(pid)["value"]
        if isinstance(v, bool):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid int param {pid!r}")
        if isinstance(v, int):
            return v
        if isinstance(v, str) and re.fullmatch(r"[0-9]+", v):
            return int(v)
        raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid int param {pid!r}")

    def legal_list(self, pid: str) -> list[str]:
        v = self._legal(pid)["value"]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected list {pid!r}")
        return list(v)

    def legal_map(self, pid: str) -> dict[str, Any]:
        v = self._legal(pid)["value"]
        if not isinstance(v, dict):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Expected map {pid!r}")
        return dict(v)

    def policy_str(self, pid: str) -> str:
        e = self.policy_tab.get(pid)
        if not isinstance(e, dict) or not isinstance(e.get("value"), str):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.product_policy.{pid}", f"Missing policy {pid!r}")
        return e["value"]

    def policy_int(self, pid: str) -> int:
        e = self.policy_tab.get(pid)
        v = e.get("value") if isinstance(e, dict) else None
        if type(v) is not int:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.product_policy.{pid}", f"Missing int policy {pid!r}")
        return v

    def asset_spec(self, asset_class: str) -> dict[str, Any]:
        spec = self.asset_classes.get(asset_class)
        if not isinstance(spec, dict) or "holding_months_param" not in spec or "stt_applicable" not in spec:
            raise PackBlockError("ASSET_CLASS_UNSUPPORTED", "$.asset_class", f"Unsupported asset_class {asset_class!r}")
        return spec

    def reading_entry(self, rid: str) -> dict[str, Any]:
        e = self.reading_tab.get(rid)
        if not isinstance(e, dict) or "default" not in e or "alternative" not in e or "values" not in e:
            raise PackBlockError("MISSING_PARAMETER", f"$.params.reading.{rid}", f"Missing reading {rid!r}")
        return e

    def reading_value(self, rid: str) -> str:
        e = self.reading_entry(rid)
        v = self.reading_overrides.get(rid, e["default"])
        if v not in e["values"]:
            raise PackBlockError("INPUT_ENUM", f"$.readings.{rid}", f"Invalid reading {v!r} for {rid}")
        return v


def _claims_false() -> dict[str, bool]:
    return {k: False for k in CLAIMS_KEYS}


def _blocked(errors: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "workings": [],
        "warnings": [],
        "scope_blocked": errors,
    }


def _check_depth_types(obj: Any, path: str, depth: int, max_depth: int, seen: set[int]) -> None:
    if depth > max_depth:
        raise PackBlockError("INPUT_TOO_DEEP", path, f"Depth exceeds {max_depth}")
    if obj is None or isinstance(obj, (bool, int, str)):
        return
    if isinstance(obj, float):
        raise PackBlockError("INPUT_FLOAT_NOT_ALLOWED", path, "Floats are forbidden; use decimal strings")
    oid = id(obj)
    if oid in seen:
        raise PackBlockError("INPUT_TOO_DEEP", path, "Cyclic object structure forbidden")
    seen.add(oid)
    try:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str):
                    raise PackBlockError("INPUT_TYPE", path, "Object keys must be strings")
                _check_depth_types(v, f"{path}.{k}", depth + 1, max_depth, seen)
            return
        if isinstance(obj, list):
            for idx, item in enumerate(obj):
                _check_depth_types(item, f"{path}[{idx}]", depth + 1, max_depth, seen)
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
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM is forbidden")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackBlockError("INPUT_BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > max_bytes:
            raise PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes")
        if raw.startswith("\ufeff"):
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM is forbidden")
        text = raw
    else:
        raise PackBlockError("INPUT_TYPE", "$", "Expected JSON str or bytes")

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("INPUT_FLOAT_NOT_ALLOWED", "$", f"Float literal forbidden: {tok!r}")

    def _bad_const(tok: str) -> Any:
        raise PackBlockError("INPUT_NONFINITE_NUMBER", "$", f"Non-finite constant forbidden: {tok!r}")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise PackBlockError("INPUT_DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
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
    _check_depth_types(parsed, "$", 0, max_depth, set())
    return parsed


def _check_keys(obj: Any, req: tuple[str, ...], opt: tuple[str, ...], path: str) -> None:
    if not isinstance(obj, dict):
        raise PackBlockError("INPUT_NOT_OBJECT" if path == "$" else "INPUT_TYPE", path, "Expected JSON object")
    for k in req:
        if k not in obj:
            raise PackBlockError("INPUT_MISSING_FIELD", f"{path}.{k}", f"Missing required field {k!r}")
    allowed = set(req) | set(opt)
    for k in sorted(obj):
        if k not in allowed:
            raise PackBlockError("INPUT_UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")


def _parse_id(val: Any, path: str, max_len: int) -> str:
    if not isinstance(val, str):
        raise PackBlockError("INPUT_TYPE", path, "Expected ASCII ID string")
    if not val or len(val) > max_len or not RE_ASCII_ID.fullmatch(val):
        raise PackBlockError("INPUT_STRING_INVALID", path, "Invalid identifier string")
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


def _parse_money(val: Any, path: str, store: ParamStore) -> Decimal:
    places = store.policy_int("PP_MONEY_PLACES")
    max_int = store.policy_int("PP_MAX_MONEY_INT_DIGITS")
    if isinstance(val, bool) or isinstance(val, (int, float)) or not isinstance(val, str):
        raise PackBlockError("INPUT_MONEY_NOT_STRING", path, "Money must be a 2-decimal string")
    if len(val) > max_int + places + 4:
        raise PackBlockError("INPUT_MONEY_TOO_LARGE", path, "Money string too long")
    if val == "-0.00" or re.fullmatch(r"-0(?:\.0+)?", val):
        raise PackBlockError("INPUT_MONEY_NEGATIVE_ZERO", path, "Negative zero is forbidden")
    if val.startswith("-"):
        if re.fullmatch(r"-(0|[1-9][0-9]*)(?:\.[0-9]+)?", val):
            raise PackBlockError("INPUT_MONEY_NEGATIVE", path, "Negative money is not allowed in this field")
        raise PackBlockError("INPUT_MONEY_FORMAT", path, "Malformed negative money string")
    if not val.isascii() or not RE_MONEY_2DP.fullmatch(val):
        raise PackBlockError("INPUT_MONEY_FORMAT", path, "Money must match ^(0|[1-9][0-9]*)\\.[0-9]{2}$")
    int_part = val.split(".", 1)[0]
    if len(int_part) > max_int:
        raise PackBlockError("INPUT_MONEY_TOO_LARGE", path, f"Integer part exceeds {max_int} digits")
    return Decimal(val)


def _quantize(val: Decimal, store: ParamStore) -> Decimal:
    rmode = store.policy_str("PP_ROUNDING_MODE")
    places = store.policy_int("PP_MONEY_PLACES")
    rconst = getattr(decimal, rmode, None)
    if rconst is None:
        raise PackBlockError("MISSING_PARAMETER", "$.params.product_policy.PP_ROUNDING_MODE", f"Unknown rounding {rmode!r}")
    q = val.quantize(Decimal(1).scaleb(-places), rounding=rconst)
    return ZERO if q == ZERO else q


def _fmt_money(val: Decimal, store: ParamStore) -> str:
    return format(_quantize(val, store), "f")


def _fmt_signed(val: Decimal, store: ParamStore) -> str:
    q = _quantize(val, store)
    return "0.00" if q == ZERO else format(q, "f")


def _add_months(dt: datetime.date, months: int, store: ParamStore) -> datetime.date:
    mpy = store.policy_int("PP_MONTHS_PER_YEAR")
    ms = store.policy_int("PP_MONTH_START_INDEX")
    tot = dt.year * mpy + (dt.month - ms) + months
    ty, tm0 = divmod(tot, mpy)
    tm = tm0 + ms
    return datetime.date(ty, tm, min(dt.day, calendar.monthrange(ty, tm)[1]))


def _validate_and_normalize(doc: Any, store: ParamStore) -> dict[str, Any]:
    _check_keys(doc, TOP_REQUIRED, TOP_OPTIONAL, "$")
    max_str = store.policy_int("PP_MAX_STRING_LENGTH")
    max_items = store.policy_int("PP_MAX_LIST_ITEMS")
    fy_start = _parse_date(store.policy_str("PP_FY_START_DATE"), "$.params.PP_FY_START_DATE")
    fy_end = _parse_date(store.policy_str("PP_FY_END_DATE"), "$.params.PP_FY_END_DATE")

    exp_period = f"FY{store.period['income_fy']}"
    if doc["period"] != exp_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Only {exp_period!r} is supported")
    if doc["act"] != store.period["act"]:
        raise PackBlockError("ACT_MISMATCH", "$.act", f"Only {store.period['act']!r} is supported")

    if doc.get("missing_cg_details") is True:
        raise PackBlockError("CAPITAL_GAINS_INPUT_MISSING", "$.missing_cg_details", "Capital gains screening is true without capital gains rows")
    if "missing_cg_details" in doc and not isinstance(doc["missing_cg_details"], bool):
        raise PackBlockError("INPUT_TYPE", "$.missing_cg_details", "Expected boolean")

    bf = doc.get("brought_forward_losses")
    if bf is not None:
        if not isinstance(bf, (list, dict)):
            raise PackBlockError("INPUT_TYPE", "$.brought_forward_losses", "Expected list or object")
        if (isinstance(bf, list) and len(bf) > 0) or (isinstance(bf, dict) and any(bf.values())):
            raise PackBlockError(
                "BROUGHT_FORWARD_UNSUPPORTED",
                "$.brought_forward_losses",
                "Brought-forward capital losses are handled in BFCL_FY2526 (ADR-012)",
            )

    raw_rows = doc["rows"]
    if not isinstance(raw_rows, list):
        raise PackBlockError("INPUT_TYPE", "$.rows", "Expected list of capital gain rows")
    if len(raw_rows) > max_items:
        raise PackBlockError("INPUT_LIST_TOO_LONG", "$.rows", f"rows exceeds {max_items} items")

    deemed_short_classes = set(store.legal_list("L_DEEMED_SHORT_50AA_CLASSES"))
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, rr in enumerate(raw_rows):
        rp = f"$.rows[{idx}]"
        _check_keys(rr, ROW_REQUIRED, ROW_OPTIONAL, rp)
        rid = _parse_id(rr["id"], f"{rp}.id", max_str) if "id" in rr else f"R{idx + 1}"
        if rid in seen_ids:
            raise PackBlockError("DUPLICATE_ID", f"{rp}.id", f"Duplicate row id {rid!r}")
        seen_ids.add(rid)

        if not isinstance(rr["asset_class"], str):
            raise PackBlockError("INPUT_TYPE", f"{rp}.asset_class", "Expected string asset_class")
        ac = rr["asset_class"]
        ac_spec = store.asset_spec(ac)
        holding_months = store.legal_int(ac_spec["holding_months_param"])

        if "is_stt_excluded" in rr:
            if not isinstance(rr["is_stt_excluded"], bool):
                raise PackBlockError("INPUT_TYPE", f"{rp}.is_stt_excluded", "Expected boolean")
            if rr["is_stt_excluded"] is False:
                raise PackBlockError("STT_INCLUDED_IN_EXPENSES", f"{rp}.is_stt_excluded", "STT is not deductible under s.48 7th proviso")

        in_fy = rr.get("in_current_fy", True)
        if not isinstance(in_fy, bool):
            raise PackBlockError("INPUT_TYPE", f"{rp}.in_current_fy", "Expected boolean")

        lot_dt = _parse_date(rr["lot_date"], f"{rp}.lot_date") if rr.get("lot_date") is not None else None
        sale_dt = _parse_date(rr["sale_date"], f"{rp}.sale_date") if rr.get("sale_date") is not None else None
        if (lot_dt is None) != (sale_dt is None):
            raise PackBlockError("INPUT_CONFLICTING_FIELDS", rp, "lot_date and sale_date must either both be given or both omitted")
        if lot_dt is not None and sale_dt is not None:
            if lot_dt > sale_dt:
                raise PackBlockError("TERM_DATE_MISMATCH", f"{rp}.lot_date", "lot_date cannot exceed sale_date")
            if sale_dt > fy_end or (in_fy and sale_dt < fy_start):
                raise PackBlockError("SALE_DATE_OUTSIDE_FY", f"{rp}.sale_date", f"Sale date {sale_dt.isoformat()} is outside {exp_period}")

        explicit_term = rr.get("term")
        if explicit_term is not None and explicit_term not in ("SHORT", "LONG"):
            raise PackBlockError("INPUT_ENUM", f"{rp}.term", "term must be SHORT or LONG")
        if lot_dt is None and explicit_term is None:
            raise PackBlockError("INPUT_MISSING_FIELD", f"{rp}.term", "Provide either (lot_date, sale_date) or term")

        if ac_spec["stt_applicable"]:
            if "stt_paid" not in rr or not isinstance(rr["stt_paid"], bool):
                raise PackBlockError("INPUT_MISSING_FIELD" if "stt_paid" not in rr else "INPUT_TYPE", f"{rp}.stt_paid", f"Boolean stt_paid is required for {ac}")
            stt_paid = rr["stt_paid"]
        else:
            stt_paid = rr.get("stt_paid", False)
            if not isinstance(stt_paid, bool):
                raise PackBlockError("INPUT_TYPE", f"{rp}.stt_paid", "Expected boolean stt_paid")

        stt_acq = rr.get("stt_paid_on_acquisition", None)
        if stt_acq is not None and not isinstance(stt_acq, bool):
            raise PackBlockError("INPUT_TYPE", f"{rp}.stt_paid_on_acquisition", "Expected boolean or null")
        stt_notif = rr.get("stt_exempt_notification_60_2018", False)
        if not isinstance(stt_notif, bool):
            raise PackBlockError("INPUT_TYPE", f"{rp}.stt_exempt_notification_60_2018", "Expected boolean")

        elig_idx = rr.get("eligible_for_indexation_option", False)
        if not isinstance(elig_idx, bool):
            raise PackBlockError("INPUT_TYPE", f"{rp}.eligible_for_indexation_option", "Expected boolean")

        proceeds = _parse_money(rr["proceeds"], f"{rp}.proceeds", store)
        cost = _parse_money(rr["cost"], f"{rp}.cost", store)
        expenses = _parse_money(rr["expenses"], f"{rp}.expenses", store)
        indexed_cost = _parse_money(rr["indexed_cost"], f"{rp}.indexed_cost", store) if rr.get("indexed_cost") is not None else None
        if indexed_cost is not None and not elig_idx:
            raise PackBlockError("INDEXATION_NOT_ALLOWED_FOR_BUCKET", f"{rp}.indexed_cost", "indexed_cost is allowed only when eligible_for_indexation_option is true")

        rows.append({
            "idx": idx,
            "id": rid,
            "path": rp,
            "asset_class": ac,
            "holding_months": holding_months,
            "deemed_short_50aa": ac in deemed_short_classes,
            "lot_date": lot_dt,
            "sale_date": sale_dt,
            "in_current_fy": in_fy,
            "explicit_term": explicit_term,
            "stt_paid": stt_paid,
            "stt_paid_on_acquisition": stt_acq,
            "stt_exempt_notification_60_2018": stt_notif,
            "eligible_for_indexation_option": elig_idx,
            "proceeds": proceeds,
            "cost": cost,
            "indexed_cost": indexed_cost,
            "expenses": expenses,
        })

    return {
        "period": doc["period"],
        "act": doc["act"],
        "rows": rows,
    }


def _evaluate_with_readings(
    norm: dict[str, Any],
    readings_used: dict[str, str],
    store: ParamStore,
) -> dict[str, Any]:
    """Compute full classification, s.70 set-off, s.112A exemption, and ICI projection."""
    c111a = set(store.legal_list("L_111A_ELIGIBLE_CLASSES"))
    c112a = set(store.legal_list("L_112A_ELIGIBLE_CLASSES"))
    c112a_acq_req = set(store.legal_list("L_112A_ACQ_STT_REQUIRED_CLASSES"))
    ex_112a_limit = store.legal_money("L_112A_EXEMPTION_LIMIT")
    stcl_targets = set(store.legal_list("L_STCL_ALLOWED_TARGET_BUCKETS"))
    ltcl_targets = set(store.legal_list("L_LTCL_ALLOWED_TARGET_BUCKETS"))
    days_alt_map = store.legal_map("L_HOLDING_DAYS_THRESHOLD_ALT")

    # Eagerly read tax rate parameters to ensure fail-closed parameter coverage
    _rates = {
        "STCG_111A": Decimal(store.legal_str("L_STCG_111A_RATE")),
        "LTCG_112A": Decimal(store.legal_str("L_LTCG_112A_RATE")),
        "LTCG_112_NO_INDEX": Decimal(store.legal_str("L_LTCG_112_NO_INDEX_RATE")),
        "LTCG_112_INDEXED_OPTION": Decimal(store.legal_str("L_LTCG_112_INDEXED_OPTION_RATE")),
    }
    _cutoff_2024 = _parse_date(store.legal_str("L_RATE_CUTOFF_DATE_2024"), "$.params.L_RATE_CUTOFF_DATE_2024")

    rd_order = readings_used["RD-CG-01"]
    rd_112a_timing = readings_used["RD-CG-02"]
    rd_acq_stt = readings_used["RD-CG-03"]
    rd_holding = readings_used["RD-CG-04"]

    warnings: dict[tuple[str, str, str], dict[str, Any]] = {}

    def warn(code: str, severity: str, path: str, msg: str) -> None:
        key = (code, severity, path)
        if key not in warnings:
            warnings[key] = {"code": code, "severity": severity, "path": path, "message": msg}

    classified_rows: list[dict[str, Any]] = []
    bucket_gross: dict[str, Decimal] = {b: ZERO for b in BUCKETS_ORDER}

    for r in norm["rows"]:
        if not r["in_current_fy"]:
            warn("HISTORICAL_ROW_EXCLUDED", "INFO", r["path"], f"Row {r['id']} marked in_current_fy=false; excluded from FY2025-26 gains.")
            continue

        # Determine holding term
        if r["deemed_short_50aa"]:
            term = "SHORT"
            if r["explicit_term"] == "LONG":
                warn("DEEMED_SHORT_50AA_APPLIED", "WARN", r["path"], f"Row {r['id']} under s.50AA deemed SHORT regardless of holding period.")
        elif r["lot_date"] is not None and r["sale_date"] is not None:
            if rd_holding == "CALENDAR_MONTHS":
                cutoff = _add_months(r["lot_date"], r["holding_months"], store)
                term = "LONG" if r["sale_date"] > cutoff else "SHORT"
            else:
                hdays = (r["sale_date"] - r["lot_date"]).days
                key = str(r["holding_months"])
                if key not in days_alt_map:
                    raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.L_HOLDING_DAYS_THRESHOLD_ALT.{key}", f"Missing alt days {key}")
                term = "LONG" if hdays > int(days_alt_map[key]) else "SHORT"
            if r["explicit_term"] is not None and r["explicit_term"] != term:
                # Permit explicit_term only if the two holding-period readings differ on this boundary
                other_basis = "EXACT_DAYS_365_730" if rd_holding == "CALENDAR_MONTHS" else "CALENDAR_MONTHS"
                if other_basis == "CALENDAR_MONTHS":
                    other_term = "LONG" if r["sale_date"] > _add_months(r["lot_date"], r["holding_months"], store) else "SHORT"
                else:
                    other_term = "LONG" if (r["sale_date"] - r["lot_date"]).days > int(days_alt_map[str(r["holding_months"])]) else "SHORT"
                if r["explicit_term"] != other_term:
                    raise PackBlockError("TERM_DATE_MISMATCH", f"{r['path']}.term", f"Explicit term {r['explicit_term']!r} conflicts with lot_date/sale_date")
        else:
            term = r["explicit_term"]

        if r["indexed_cost"] is not None and term != "LONG":
            raise PackBlockError("INDEXATION_NOT_ALLOWED_FOR_BUCKET", f"{r['path']}.indexed_cost", "Indexation is not allowed on SHORT term assets")

        # Determine bucket
        ac = r["asset_class"]
        if term == "SHORT":
            if ac in c111a and r["stt_paid"]:
                bucket = "STCG_111A"
            else:
                bucket = "STCG_NORMAL"
        else:
            if r["eligible_for_indexation_option"] and r["indexed_cost"] is not None:
                if r["sale_date"] is not None and r["sale_date"] < _cutoff_2024:
                    pass
                bucket = "LTCG_112_INDEXED_OPTION"
            elif ac in c112a and r["stt_paid"]:
                if ac in c112a_acq_req:
                    if r["stt_paid_on_acquisition"] is True or r["stt_exempt_notification_60_2018"]:
                        bucket = "LTCG_112A"
                    elif r["stt_paid_on_acquisition"] is False:
                        bucket = "LTCG_112_NO_INDEX"
                    else:
                        if rd_acq_stt == "ASSUME_ELIGIBLE_112A":
                            bucket = "LTCG_112A"
                        else:
                            bucket = "LTCG_112_NO_INDEX"
                else:
                    bucket = "LTCG_112A"
            else:
                bucket = "LTCG_112_NO_INDEX"

        eff_cost = r["indexed_cost"] if bucket == "LTCG_112_INDEXED_OPTION" else r["cost"]
        gain = r["proceeds"] - eff_cost - r["expenses"]
        bucket_gross[bucket] += gain
        classified_rows.append({
            "id": r["id"],
            "asset_class": ac,
            "term": term,
            "bucket": bucket,
            "proceeds": _fmt_money(r["proceeds"], store),
            "cost": _fmt_money(eff_cost, store),
            "expenses": _fmt_money(r["expenses"], store),
            "gain": _fmt_signed(gain, store),
        })

    # Intra-head loss aggregation per bucket
    gross_pos: dict[str, Decimal] = {}
    gross_loss: dict[str, Decimal] = {}
    for b in BUCKETS_ORDER:
        g = bucket_gross[b]
        gross_pos[b] = g if g > ZERO else ZERO
        gross_loss[b] = -g if g < ZERO else ZERO

    stcl_avail = sum((gross_loss[b] for b in STCG_BUCKETS), ZERO)
    ltcl_avail = sum((gross_loss[b] for b in LTCG_BUCKETS), ZERO)

    rem_gain = dict(gross_pos)
    stcl_used: dict[str, Decimal] = {b: ZERO for b in BUCKETS_ORDER}
    ltcl_used: dict[str, Decimal] = {b: ZERO for b in BUCKETS_ORDER}
    ex_112a_used = ZERO

    if rd_112a_timing == "EXEMPTION_112A_BEFORE_LOSS":
        ex_112a_used = min(rem_gain["LTCG_112A"], ex_112a_limit)
        rem_gain["LTCG_112A"] -= ex_112a_used

    if rd_order == "ASSESSEE_BENEFICIAL":
        st_seq = ("STCG_NORMAL", "STCG_111A")
        lt_seq = ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")
        # Step 1: STCL against STCG buckets first (preserving restricted LTCL for LTCG)
        for b in st_seq:
            if stcl_avail == ZERO:
                break
            if b not in stcl_targets or rem_gain[b] == ZERO:
                continue
            take = min(stcl_avail, rem_gain[b])
            rem_gain[b] -= take
            stcl_avail -= take
            stcl_used[b] += take

        # Step 2: LTCL against LTCG buckets only
        for b in lt_seq:
            if ltcl_avail == ZERO:
                break
            if b not in ltcl_targets or rem_gain[b] == ZERO:
                continue
            take = min(ltcl_avail, rem_gain[b])
            rem_gain[b] -= take
            ltcl_avail -= take
            ltcl_used[b] += take

        # Step 3: Remaining STCL against remaining LTCG buckets
        for b in lt_seq:
            if stcl_avail == ZERO:
                break
            if b not in stcl_targets or rem_gain[b] == ZERO:
                continue
            take = min(stcl_avail, rem_gain[b])
            rem_gain[b] -= take
            stcl_avail -= take
            stcl_used[b] += take
    else:
        # Alternative statutory-permissible reverse order: LTCL reverse on LTCG, then STCL LTCG-first reverse
        lt_rev = ("LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION")
        st_rev_all = ("LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "STCG_111A", "STCG_NORMAL")
        for b in lt_rev:
            if ltcl_avail == ZERO:
                break
            if b not in ltcl_targets or rem_gain[b] == ZERO:
                continue
            take = min(ltcl_avail, rem_gain[b])
            rem_gain[b] -= take
            ltcl_avail -= take
            ltcl_used[b] += take
        for b in st_rev_all:
            if stcl_avail == ZERO:
                break
            if b not in stcl_targets or rem_gain[b] == ZERO:
                continue
            take = min(stcl_avail, rem_gain[b])
            rem_gain[b] -= take
            stcl_avail -= take
            stcl_used[b] += take

    if rd_112a_timing == "LOSS_BEFORE_112A_EXEMPTION":
        ex_112a_used = min(rem_gain["LTCG_112A"], ex_112a_limit)
        rem_gain["LTCG_112A"] -= ex_112a_used

    buckets_out: dict[str, Any] = {}
    for b in BUCKETS_ORDER:
        buckets_out[b] = {
            "gross": _fmt_signed(bucket_gross[b], store),
            "gross_positive": _fmt_money(gross_pos[b], store),
            "gross_loss": _fmt_money(gross_loss[b], store),
            "stcl_used": _fmt_money(stcl_used[b], store),
            "ltcl_used": _fmt_money(ltcl_used[b], store),
            "exemption_112a_used": _fmt_money(ex_112a_used if b == "LTCG_112A" else ZERO, store),
            "net_taxable": _fmt_money(rem_gain[b], store),
        }

    net_total = sum(rem_gain.values(), ZERO)
    cf_total = stcl_avail + ltcl_avail
    if cf_total > ZERO:
        warn(
            "CARRY_FORWARD_NEEDS_TIMELY_RETURN",
            "WARN",
            "$.carried_forward_loss",
            "Unabsorbed capital loss carry-forward under s.74 requires filing on or before s.139(1) due date (see BFCL_FY2526).",
        )

    ici_cg = {
        "normal_rate": _fmt_money(rem_gain["STCG_NORMAL"], store),
        "special": [
            {"bucket": b, "amount": _fmt_money(rem_gain[b], store)}
            for b in ICI_SPECIAL_BUCKETS
            if rem_gain[b] > ZERO
        ],
    }

    return {
        "classified_rows": classified_rows,
        "buckets": buckets_out,
        "net_taxable_total": _fmt_money(net_total, store),
        "carried_forward_loss": {
            "STCL": _fmt_money(stcl_avail, store),
            "LTCL": _fmt_money(ltcl_avail, store),
            "total": _fmt_money(cf_total, store),
        },
        "ici_capital_gains": ici_cg,
        "warnings": list(warnings.values()),
        "rates_reference": {k: format(v, "f") for k, v in _rates.items()},
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Classify rows, apply intra-head s.70 set-off and s.112A threshold, evaluate ADR-011 readings."""
    try:
        raw_params = load_params() if params is None else params
        base_store = ParamStore(raw_params, readings)
        if isinstance(doc, (str, bytes)):
            parsed = parse_strict_json(doc, base_store)
        elif isinstance(doc, dict):
            _check_depth_types(doc, "$", 0, base_store.policy_int("PP_MAX_JSON_DEPTH"), set())
            parsed = doc
        else:
            raise PackBlockError("INPUT_NOT_OBJECT", "$", "Top-level input must be JSON object or JSON str/bytes")

        doc_readings = dict(readings or {})
        if "readings" in parsed and parsed["readings"] is not None:
            if not isinstance(parsed["readings"], dict):
                raise PackBlockError("INPUT_TYPE", "$.readings", "readings must be object")
            for rk, rv in parsed["readings"].items():
                if not isinstance(rv, str):
                    raise PackBlockError("INPUT_TYPE", f"$.readings.{rk}", "reading value must be string")
                base_store.reading_entry(rk)
                if rk not in doc_readings:
                    doc_readings[rk] = rv

        store = ParamStore(raw_params, doc_readings)
        # Validate policy & reading keys eagerly
        _max_err = store.policy_int("PP_MAX_REPORTED_ERRORS")
        reading_ids = ("RD-CG-01", "RD-CG-02", "RD-CG-03", "RD-CG-04")
        readings_used = {rid: store.reading_value(rid) for rid in reading_ids}

        with decimal.localcontext() as ctx:
            ctx.prec = store.policy_int("PP_DECIMAL_PRECISION")
            norm = _validate_and_normalize(parsed, store)
            primary = _evaluate_with_readings(norm, readings_used, store)
            warnings = list(primary["warnings"])

            # Check each ADR-011 reading alternative
            alternatives: list[dict[str, Any]] = []
            best_alt_diff = Decimal("-1")
            best_alt_summary: dict[str, Any] | None = None

            p_sig = (
                {b: primary["buckets"][b]["net_taxable"] for b in BUCKETS_ORDER},
                primary["carried_forward_loss"],
            )
            p_net = Decimal(primary["net_taxable_total"])
            p_cf = Decimal(primary["carried_forward_loss"]["total"])

            for rid in reading_ids:
                entry = store.reading_entry(rid)
                cur = readings_used[rid]
                other = entry["alternative"] if cur == entry["default"] else entry["default"]
                alt_map = dict(readings_used)
                alt_map[rid] = other
                try:
                    alt_res = _evaluate_with_readings(norm, alt_map, store)
                except PackBlockError:
                    continue
                a_sig = (
                    {b: alt_res["buckets"][b]["net_taxable"] for b in BUCKETS_ORDER},
                    alt_res["carried_forward_loss"],
                )
                if a_sig != p_sig:
                    diff = abs(Decimal(alt_res["net_taxable_total"]) - p_net) + abs(Decimal(alt_res["carried_forward_loss"]["total"]) - p_cf)
                    alt_rec = {
                        "reading_id": rid,
                        "reading_used": cur,
                        "alternative_reading": other,
                        "net_taxable_total": alt_res["net_taxable_total"],
                        "carried_forward_loss": alt_res["carried_forward_loss"],
                        "buckets_net": {b: alt_res["buckets"][b]["net_taxable"] for b in BUCKETS_ORDER},
                    }
                    alternatives.append(alt_rec)
                    if diff > best_alt_diff:
                        best_alt_diff = diff
                        best_alt_summary = alt_rec

            order_dependent = len(alternatives) > 0
            if order_dependent:
                warnings.append({
                    "code": "ORDER_DEPENDENT",
                    "severity": "WARN",
                    "path": "$.rows",
                    "message": "Capital gains bucket classification or intra-head loss set-off depends on an unsettled statutory reading; see workings.alternatives and OPEN_QUESTIONS.md.",
                })

            workings = {
                "parameter_period": store.period["income_fy"],
                "readings_used": readings_used,
                "order_dependent": order_dependent,
                "alternatives": alternatives,
                "alternative_total": best_alt_summary["net_taxable_total"] if best_alt_summary else None,
                "alternative_carried_forward": best_alt_summary["carried_forward_loss"] if best_alt_summary else None,
                "basic_exemption_interplay": "Resident-individual unused basic exemption absorption belongs to LIABILITY_FY2526.",
            }

            return {
                "pack_id": PACK_ID,
                "pack_version": PACK_VERSION,
                "status": "CALCULATED_UNAPPROVED",
                "results": {
                    "period": norm["period"],
                    "act": norm["act"],
                    "row_count": len(primary["classified_rows"]),
                    "classified_rows": primary["classified_rows"],
                    "buckets": primary["buckets"],
                    "net_taxable_total": primary["net_taxable_total"],
                    "carried_forward_loss": primary["carried_forward_loss"],
                    "ici_capital_gains": primary["ici_capital_gains"],
                    "claims": _claims_false(),
                },
                "workings": workings,
                "warnings": sorted(warnings, key=lambda w: (w["code"], w["path"])),
                "scope_blocked": [],
            }
    except PackBlockError as exc:
        err = {"code": exc.code, "path": exc.path, "message": exc.message}
        err.update(exc.extra)
        return _blocked([err])
    except Exception:
        return _blocked([{"code": "INTERNAL_ERROR", "path": "$", "message": "Unexpected internal error; no figures returned."}])


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Standard pack entrypoint; never raises on user input."""
    return compute(doc, params=params, readings=readings)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Strict JSON entrypoint; never raises."""
    return compute(raw, params=params, readings=readings)


def from_lotmatch_result(lotmatch_env: dict[str, Any], *, stt_paid: bool = True, stt_paid_on_acquisition: bool | None = None) -> dict[str, Any]:
    """Pure adapter converting a LOTMATCH_FY2526 envelope into CG_FY2526 input."""
    if not isinstance(lotmatch_env, dict) or lotmatch_env.get("status") != "CALCULATED_UNAPPROVED":
        raise PackBlockError("INPUT_TYPE", "$", "from_lotmatch_result requires a CALCULATED_UNAPPROVED LOTMATCH result")
    res = lotmatch_env["results"]
    ac = res["asset_class"]
    rows = []
    for idx, p in enumerate(res["matched_pairs"]):
        row = {
            "id": f"LM_{idx + 1}",
            "lot_id": p["lot_id"],
            "sale_id": p["sale_id"],
            "asset_class": ac,
            "lot_date": p["lot_date"],
            "sale_date": p["sale_date"],
            "in_current_fy": p["in_current_fy"],
            "term": p["term"],
            "quantity": p["quantity"],
            "proceeds": p["proceeds"],
            "cost": p["cost"],
            "expenses": p["expenses"],
            "holding_days": p["holding_days"],
            "grandfathering_applied": p["grandfathering_applied"],
            "cost_excluding_buy_expenses": p["cost_excluding_buy_expenses"],
            "buy_expenses": p["buy_expenses"],
        }
        if ac in ("LISTED_EQUITY", "EQUITY_MF_UNITS", "LISTED_UNITS"):
            row["stt_paid"] = stt_paid
            if stt_paid_on_acquisition is not None:
                row["stt_paid_on_acquisition"] = stt_paid_on_acquisition
        rows.append(row)
    return {
        "period": res["period"],
        "act": res["act"],
        "rows": rows,
    }


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Section 8 pure adapter: map RETURN_INPUT_V1 (+ optional capital_gains_rows) into CG_FY2526 input."""
    if not isinstance(return_input, dict):
        raise PackBlockError("INPUT_NOT_OBJECT", "$", "return_input must be a dict")
    period_obj = return_input.get("period")
    if not isinstance(period_obj, dict) or period_obj.get("act") != "ITA_1961" or not isinstance(period_obj.get("income_fy"), str):
        raise PackBlockError("PERIOD_MISMATCH", "$.period", "Only ITA_1961 income_fy is supported")
    period_str = f"FY{period_obj['income_fy']}"
    ext = return_input.get("capital_gains_rows")
    if ext is not None:
        if not isinstance(ext, dict):
            raise PackBlockError("INPUT_TYPE", "$.capital_gains_rows", "Expected object")
        out = copy.deepcopy(ext)
        out.setdefault("period", period_str)
        out.setdefault("act", period_obj["act"])
        return out
    scr = return_input.get("screening") or {}
    if isinstance(scr, dict) and scr.get("capital_gains") is True:
        return {
            "period": period_str,
            "act": period_obj["act"],
            "rows": [],
            "missing_cg_details": True,
        }
    return {
        "period": period_str,
        "act": period_obj["act"],
        "rows": [],
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Section 8 pure adapter: emit ICI 0.1.0 heads.capital_gains fragment or populate a template ICI doc."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackBlockError("INPUT_TYPE", "$", "to_ici_part requires a CALCULATED_UNAPPROVED CG_FY2526 result")
    cg = copy.deepcopy(result["results"]["ici_capital_gains"])
    if template_ici is None:
        return {"heads": {"capital_gains": cg}}
    doc = copy.deepcopy(template_ici)
    if "heads" in doc and isinstance(doc["heads"], dict):
        doc["heads"]["capital_gains"] = cg
        cf_out = result["results"]["carried_forward_loss"]
        if Decimal(cf_out["STCL"]) > ZERO:
            doc["set_off"]["carry_forward_out"]["STCL"] = cf_out["STCL"]
        if Decimal(cf_out["LTCL"]) > ZERO:
            doc["set_off"]["carry_forward_out"]["LTCL"] = cf_out["LTCL"]
    elif "by_regime" in doc and isinstance(doc["by_regime"], dict):
        for reg in ("NEW", "OLD"):
            if reg in doc["by_regime"] and isinstance(doc["by_regime"][reg], dict):
                doc["by_regime"][reg]["heads"]["capital_gains"] = copy.deepcopy(cg)
                cf_out = result["results"]["carried_forward_loss"]
                if Decimal(cf_out["STCL"]) > ZERO:
                    doc["by_regime"][reg]["set_off"]["carry_forward_out"]["STCL"] = cf_out["STCL"]
                if Decimal(cf_out["LTCL"]) > ZERO:
                    doc["by_regime"][reg]["set_off"]["carry_forward_out"]["LTCL"] = cf_out["LTCL"]
    return doc


if __name__ == "__main__":
    import sys
    print(json.dumps(run_json(sys.stdin.read()), indent=2, sort_keys=True))
