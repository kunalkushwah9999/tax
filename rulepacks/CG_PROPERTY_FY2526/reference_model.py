"""CG_PROPERTY_FY2526: Land/building & other long-term asset capital gains (CII, s.50C, 2001 FMV, s.112 option).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All legal tables (CII 2001-02..2025-26), thresholds, dates,
rates, and ADR-011 option readings live in params/FY2025-26.json (fail-closed on missing).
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

PACK_ID = "CG_PROPERTY_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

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

TOP_REQUIRED = ("period", "act", "properties")
TOP_OPTIONAL = ("residency", "taxpayer_type", "readings", "missing_property_details")
PROP_REQUIRED = (
    "asset_class",
    "acquisition_date",
    "sale_date",
    "sale_consideration",
    "cost_of_acquisition",
    "transfer_expenses",
)
PROP_OPTIONAL = (
    "id",
    "stamp_duty_value",
    "fmv_2001_04_01",
    "sdv_2001_04_01",
    "improvements",
)
IMP_REQUIRED = ("date", "amount")
IMP_OPTIONAL = ("description",)


class PackBlockError(Exception):
    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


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
        for sec in ("period", "legal", "reading", "product_policy"):
            if sec not in raw_params or not isinstance(raw_params[sec], dict):
                raise PackBlockError("MISSING_PARAMETER", f"$.params.{sec}", f"Missing param section {sec!r}")
        self.period = raw_params["period"]
        self.legal_tab = raw_params["legal"]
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

    def legal_int(self, pid: str) -> int:
        v = self._legal(pid)["value"]
        if isinstance(v, bool):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid int {pid!r}")
        if isinstance(v, int):
            return v
        if isinstance(v, str) and re.fullmatch(r"[0-9]+", v):
            return int(v)
        raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid int {pid!r}")

    def legal_decimal(self, pid: str) -> Decimal:
        v = self.legal_str(pid)
        if not re.fullmatch(r"(0|[1-9][0-9]*)(?:\.[0-9]+)?", v):
            raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.{pid}", f"Invalid decimal {pid!r}")
        return Decimal(v)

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
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM forbidden")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackBlockError("INPUT_BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > max_bytes:
            raise PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes")
        if raw.startswith("\ufeff"):
            raise PackBlockError("INPUT_BAD_JSON", "$", "UTF-8 BOM forbidden")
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
        raise PackBlockError("INPUT_NOT_OBJECT", "$", "Top-level JSON must be object")
    _check_depth_types(parsed, "$", 0, max_depth, set())
    return parsed


def _check_keys(obj: Any, req: tuple[str, ...], opt: tuple[str, ...], path: str) -> None:
    if not isinstance(obj, dict):
        raise PackBlockError("INPUT_NOT_OBJECT" if path == "$" else "INPUT_TYPE", path, "Expected JSON object")
    for k in req:
        if k not in obj:
            raise PackBlockError("INPUT_MISSING_FIELD", f"{path}.{k}", f"Missing field {k!r}")
    allowed = set(req) | set(opt)
    for k in sorted(obj):
        if k not in allowed:
            raise PackBlockError("INPUT_UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")


def _parse_id(val: Any, path: str, max_len: int) -> str:
    if not isinstance(val, str):
        raise PackBlockError("INPUT_TYPE", path, "Expected string identifier")
    if not val or len(val) > max_len or not RE_ASCII_ID.fullmatch(val):
        raise PackBlockError("INPUT_STRING_INVALID", path, "Invalid identifier string")
    return val


def _parse_date(val: Any, path: str) -> datetime.date:
    if not isinstance(val, str):
        raise PackBlockError("INPUT_TYPE", path, "Expected YYYY-MM-DD date string")
    m = RE_DATE.fullmatch(val)
    if not m:
        raise PackBlockError("INPUT_DATE_INVALID", path, "Date must match YYYY-MM-DD")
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
            raise PackBlockError("INPUT_MONEY_NEGATIVE", path, "Negative money is not allowed here")
        raise PackBlockError("INPUT_MONEY_FORMAT", path, "Malformed negative money string")
    if not val.isascii() or not RE_MONEY_2DP.fullmatch(val):
        raise PackBlockError("INPUT_MONEY_FORMAT", path, "Money must match ^(0|[1-9][0-9]*)\\.[0-9]{2}$")
    if len(val.split(".", 1)[0]) > max_int:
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


def _fy_of(dt: datetime.date, store: ParamStore) -> str:
    fy_start_month = store.policy_int("PP_FY_START_MONTH")
    start_year = dt.year if dt.month >= fy_start_month else dt.year - 1
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def _lookup_cii(fy: str, cii_table: dict[str, Any], path: str) -> Decimal:
    if fy not in cii_table:
        raise PackBlockError("CII_YEAR_MISSING", path, f"Cost Inflation Index for financial year {fy!r} is missing from parameter table")
    val = cii_table[fy]
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.L_CII_TABLE.{fy}", f"Invalid CII entry for {fy!r}")
    return Decimal(val)


def _validate_and_normalize(doc: Any, store: ParamStore) -> dict[str, Any]:
    _check_keys(doc, TOP_REQUIRED, TOP_OPTIONAL, "$")
    max_str = store.policy_int("PP_MAX_STRING_LENGTH")
    max_items = store.policy_int("PP_MAX_LIST_ITEMS")
    fy_start = _parse_date(store.policy_str("PP_FY_START_DATE"), "$.params.PP_FY_START_DATE")
    fy_end = _parse_date(store.policy_str("PP_FY_END_DATE"), "$.params.PP_FY_END_DATE")
    base_date = _parse_date(store.legal_str("L_BASE_DATE"), "$.params.L_BASE_DATE")

    exp_period = f"FY{store.period['income_fy']}"
    if doc["period"] != exp_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Only {exp_period!r} is supported")
    if doc["act"] != store.period["act"]:
        raise PackBlockError("ACT_MISMATCH", "$.act", f"Only {store.period['act']!r} is supported")

    if doc.get("missing_property_details") is True:
        raise PackBlockError("CAPITAL_GAINS_PROPERTY_INPUT_MISSING", "$.missing_property_details", "Property CG input missing")
    if "missing_property_details" in doc and not isinstance(doc["missing_property_details"], bool):
        raise PackBlockError("INPUT_TYPE", "$.missing_property_details", "Expected boolean")

    tp_type = doc.get("taxpayer_type", "INDIVIDUAL")
    if tp_type != "INDIVIDUAL":
        raise PackBlockError("NON_INDIVIDUAL_UNSUPPORTED", "$.taxpayer_type", f"Only INDIVIDUAL is supported, got {tp_type!r}")
    residency = doc.get("residency", "ROR")
    if residency not in ("ROR", "RNOR", "NON_RESIDENT"):
        raise PackBlockError("INPUT_ENUM", "$.residency", "residency must be ROR, RNOR, or NON_RESIDENT")

    raw_props = doc["properties"]
    if not isinstance(raw_props, list):
        raise PackBlockError("INPUT_TYPE", "$.properties", "Expected list of properties")
    if len(raw_props) > max_items:
        raise PackBlockError("INPUT_LIST_TOO_LONG", "$.properties", f"properties exceeds {max_items} items")

    props: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, rp in enumerate(raw_props):
        pp = f"$.properties[{idx}]"
        _check_keys(rp, PROP_REQUIRED, PROP_OPTIONAL, pp)
        pid = _parse_id(rp["id"], f"{pp}.id", max_str) if "id" in rp else f"P{idx + 1}"
        if pid in seen_ids:
            raise PackBlockError("DUPLICATE_ID", f"{pp}.id", f"Duplicate property id {pid!r}")
        seen_ids.add(pid)

        ac = rp["asset_class"]
        if ac not in ("LAND_BUILDING", "OTHER_LONG_TERM_ASSET"):
            if isinstance(ac, str):
                raise PackBlockError("ASSET_CLASS_UNSUPPORTED", f"{pp}.asset_class", f"Unsupported asset_class {ac!r}")
            raise PackBlockError("INPUT_TYPE", f"{pp}.asset_class", "Expected string asset_class")

        acq_dt = _parse_date(rp["acquisition_date"], f"{pp}.acquisition_date")
        sale_dt = _parse_date(rp["sale_date"], f"{pp}.sale_date")
        if acq_dt > sale_dt:
            raise PackBlockError("ACQ_AFTER_SALE_DATE", f"{pp}.acquisition_date", "acquisition_date cannot be after sale_date")
        if sale_dt < fy_start or sale_dt > fy_end:
            raise PackBlockError("SALE_DATE_OUTSIDE_FY", f"{pp}.sale_date", f"sale_date {sale_dt.isoformat()} outside {exp_period}")

        sale_cons = _parse_money(rp["sale_consideration"], f"{pp}.sale_consideration", store)
        cost_acq = _parse_money(rp["cost_of_acquisition"], f"{pp}.cost_of_acquisition", store)
        trf_exp = _parse_money(rp["transfer_expenses"], f"{pp}.transfer_expenses", store)

        sdv = None
        if "stamp_duty_value" in rp and rp["stamp_duty_value"] is not None:
            if ac != "LAND_BUILDING":
                raise PackBlockError("SDV_NOT_APPLICABLE_TO_ASSET", f"{pp}.stamp_duty_value", "Section 50C SDV applies only to LAND_BUILDING")
            sdv = _parse_money(rp["stamp_duty_value"], f"{pp}.stamp_duty_value", store)

        fmv_2001 = None
        if "fmv_2001_04_01" in rp and rp["fmv_2001_04_01"] is not None:
            if acq_dt >= base_date:
                raise PackBlockError("FMV_2001_NOT_APPLICABLE", f"{pp}.fmv_2001_04_01", "2001-04-01 FMV applies only when acquisition_date < 2001-04-01")
            fmv_2001 = _parse_money(rp["fmv_2001_04_01"], f"{pp}.fmv_2001_04_01", store)

        sdv_2001 = None
        if "sdv_2001_04_01" in rp and rp["sdv_2001_04_01"] is not None:
            if ac != "LAND_BUILDING":
                raise PackBlockError("SDV_NOT_APPLICABLE_TO_ASSET", f"{pp}.sdv_2001_04_01", "2001-04-01 SDV cap applies only to LAND_BUILDING")
            if acq_dt >= base_date:
                raise PackBlockError("FMV_2001_NOT_APPLICABLE", f"{pp}.sdv_2001_04_01", "2001-04-01 SDV applies only when acquisition_date < 2001-04-01")
            sdv_2001 = _parse_money(rp["sdv_2001_04_01"], f"{pp}.sdv_2001_04_01", store)

        raw_imps = rp.get("improvements", [])
        if not isinstance(raw_imps, list):
            raise PackBlockError("INPUT_TYPE", f"{pp}.improvements", "improvements must be list")
        if len(raw_imps) > max_items:
            raise PackBlockError("INPUT_LIST_TOO_LONG", f"{pp}.improvements", f"improvements exceeds {max_items}")
        imps: list[dict[str, Any]] = []
        for iidx, ri in enumerate(raw_imps):
            ip = f"{pp}.improvements[{iidx}]"
            _check_keys(ri, IMP_REQUIRED, IMP_OPTIONAL, ip)
            idt = _parse_date(ri["date"], f"{ip}.date")
            if idt < acq_dt:
                raise PackBlockError("IMPROVEMENT_BEFORE_ACQUISITION", f"{ip}.date", f"Improvement date {idt.isoformat()} precedes acquisition_date {acq_dt.isoformat()}")
            if idt > sale_dt:
                raise PackBlockError("IMPROVEMENT_AFTER_SALE", f"{ip}.date", f"Improvement date {idt.isoformat()} exceeds sale_date {sale_dt.isoformat()}")
            iamt = _parse_money(ri["amount"], f"{ip}.amount", store)
            if "description" in ri:
                if not isinstance(ri["description"], str) or len(ri["description"]) > max_str:
                    raise PackBlockError("INPUT_STRING_INVALID", f"{ip}.description", "Invalid improvement description")
            imps.append({"idx": iidx, "path": ip, "date": idt, "amount": iamt})

        props.append({
            "idx": idx,
            "id": pid,
            "path": pp,
            "asset_class": ac,
            "acquisition_date": acq_dt,
            "sale_date": sale_dt,
            "sale_consideration": sale_cons,
            "stamp_duty_value": sdv,
            "cost_of_acquisition": cost_acq,
            "fmv_2001_04_01": fmv_2001,
            "sdv_2001_04_01": sdv_2001,
            "improvements": imps,
            "transfer_expenses": trf_exp,
        })

    return {
        "period": doc["period"],
        "act": doc["act"],
        "residency": residency,
        "properties": props,
    }


def _evaluate(norm: dict[str, Any], readings_used: dict[str, str], store: ParamStore) -> dict[str, Any]:
    h_months = store.legal_int("L_HOLDING_MONTHS_PROPERTY")
    base_date = _parse_date(store.legal_str("L_BASE_DATE"), "$.params.L_BASE_DATE")
    base_fy = store.legal_str("L_BASE_FY")
    tol_pct = Decimal(store.legal_int("L_50C_TOLERANCE_PERCENT"))
    opt_cutoff = _parse_date(store.legal_str("L_PROPERTY_OPTION_CUTOFF_ACQ_DATE"), "$.params.L_PROPERTY_OPTION_CUTOFF_ACQ_DATE")
    rate_no_idx = store.legal_decimal("L_RATE_112_NO_INDEX")
    rate_idx = store.legal_decimal("L_RATE_112_INDEXED")
    cii_table = store.legal_map("L_CII_TABLE")
    days_alt = store.legal_map("L_HOLDING_DAYS_THRESHOLD_ALT")

    rd_option = readings_used["RD-CGP-01"]
    rd_loss_floor = readings_used["RD-CGP-02"]
    rd_holding = readings_used["RD-CGP-03"]

    warnings: dict[tuple[str, str, str], dict[str, Any]] = {}

    def warn(code: str, sev: str, path: str, msg: str) -> None:
        key = (code, sev, path)
        if key not in warnings:
            warnings[key] = {"code": code, "severity": sev, "path": path, "message": msg}

    if norm["residency"] == "NON_RESIDENT":
        warn("NON_RESIDENT_NO_INDEXATION_OPTION", "INFO", "$.residency", "Non-residents are ineligible for the s.112(1)(a) second proviso 20% indexation option.")

    buckets_gross = {"STCG_NORMAL": ZERO, "LTCG_112_NO_INDEX": ZERO, "LTCG_112_INDEXED_OPTION": ZERO}
    prop_results: list[dict[str, Any]] = []
    any_dual_eligible = False

    for p in norm["properties"]:
        pp = p["path"]
        # 1. Section 50C Full Value of Consideration
        if p["asset_class"] == "LAND_BUILDING":
            if p["stamp_duty_value"] is not None:
                thresh_100 = p["sale_consideration"] * (Decimal(100) + tol_pct)
                sdv_100 = p["stamp_duty_value"] * Decimal(100)
                if sdv_100 <= thresh_100:
                    fvc = p["sale_consideration"]
                    s50c_applied = False
                else:
                    fvc = p["stamp_duty_value"]
                    s50c_applied = True
            else:
                fvc = p["sale_consideration"]
                s50c_applied = False
                warn("STAMP_DUTY_VALUE_NOT_SUPPLIED", "INFO", pp, f"Property {p['id']}: stamp_duty_value omitted; actual sale_consideration used.")
        else:
            fvc = p["sale_consideration"]
            s50c_applied = False

        # 2. Holding term
        if rd_holding == "CALENDAR_MONTHS":
            cutoff = _add_months(p["acquisition_date"], h_months, store)
            term = "LONG" if p["sale_date"] > cutoff else "SHORT"
        else:
            key = str(h_months)
            if key not in days_alt:
                raise PackBlockError("MISSING_PARAMETER", f"$.params.legal.L_HOLDING_DAYS_THRESHOLD_ALT.{key}", "Missing days alt")
            term = "LONG" if (p["sale_date"] - p["acquisition_date"]).days > int(days_alt[key]) else "SHORT"

        # 3. 2001 Base Date Cost & Post-2001 Improvements
        if p["acquisition_date"] < base_date:
            base_fy_eff = base_fy
            if p["fmv_2001_04_01"] is not None:
                if p["asset_class"] == "LAND_BUILDING":
                    if p["sdv_2001_04_01"] is not None:
                        capped_fmv = min(p["fmv_2001_04_01"], p["sdv_2001_04_01"])
                    else:
                        capped_fmv = p["fmv_2001_04_01"]
                        warn("SDV_2001_MISSING_CHECK", "INFO", pp, f"Property {p['id']}: sdv_2001_04_01 omitted; ensure FMV does not exceed stamp duty value on 2001-04-01 per s.55(2)(b).")
                else:
                    capped_fmv = p["fmv_2001_04_01"]
                base_cost = max(p["cost_of_acquisition"], capped_fmv)
            else:
                base_cost = p["cost_of_acquisition"]
                warn("FMV_2001_NOT_SUPPLIED_ACTUAL_COST_USED", "INFO", pp, f"Property {p['id']}: acquired before 2001-04-01 without fmv_2001_04_01; actual cost used.")
        else:
            base_fy_eff = _fy_of(p["acquisition_date"], store)
            base_cost = p["cost_of_acquisition"]

        elig_imps: list[dict[str, Any]] = []
        for imp in p["improvements"]:
            if imp["date"] < base_date:
                warn("PRE_2001_IMPROVEMENT_IGNORED", "WARN", imp["path"], "Improvement incurred before 2001-04-01 is disallowed under s.55(1)(b).")
                continue
            elig_imps.append({
                "date": imp["date"].isoformat(),
                "fy": _fy_of(imp["date"], store),
                "amount": imp["amount"],
                "path": imp["path"],
            })
        imp_total = sum((i["amount"] for i in elig_imps), ZERO)

        # 4. Gain calculation
        if term == "SHORT":
            gain = fvc - base_cost - imp_total - p["transfer_expenses"]
            buckets_gross["STCG_NORMAL"] += gain
            prop_results.append({
                "id": p["id"],
                "asset_class": p["asset_class"],
                "term": "SHORT",
                "chosen_bucket": "STCG_NORMAL",
                "full_value_of_consideration": _fmt_money(fvc, store),
                "section_50c_applied": s50c_applied,
                "base_cost_of_acquisition": _fmt_money(base_cost, store),
                "eligible_improvements_total": _fmt_money(imp_total, store),
                "indexed_cost_total": None,
                "gain": _fmt_signed(gain, store),
                "dual_option_eligible": False,
                "option_no_index_12_5": None,
                "option_indexed_20": None,
            })
            continue

        # LONG term
        sale_fy = _fy_of(p["sale_date"], store)
        dual_elig = (
            p["asset_class"] == "LAND_BUILDING"
            and norm["residency"] in ("ROR", "RNOR")
            and p["acquisition_date"] < opt_cutoff
        )
        gain_no_idx = fvc - base_cost - imp_total - p["transfer_expenses"]
        tax_no_idx = _quantize(max(ZERO, gain_no_idx) * rate_no_idx, store)

        if dual_elig:
            any_dual_eligible = True
            cii_sale = _lookup_cii(sale_fy, cii_table, f"{pp}.sale_date")
            cii_acq = _lookup_cii(base_fy_eff, cii_table, f"{pp}.acquisition_date")
            idx_exact = (base_cost * cii_sale) / cii_acq
            for imp in elig_imps:
                cii_imp = _lookup_cii(imp["fy"], cii_table, imp["path"])
                idx_exact += (imp["amount"] * cii_sale) / cii_imp
            idx_cost_rounded = _quantize(idx_exact, store)
            raw_gain_idx = fvc - idx_cost_rounded - p["transfer_expenses"]
            tax_idx = _quantize(max(ZERO, raw_gain_idx) * rate_idx, store)

            if gain_no_idx > ZERO and raw_gain_idx < ZERO and rd_loss_floor == "FLOORED_ZERO_TAX_CAP":
                eff_gain_idx = ZERO
            else:
                eff_gain_idx = raw_gain_idx

            if rd_option == "LOWER_TAX_AUTO":
                if tax_idx < tax_no_idx:
                    chosen_bucket = "LTCG_112_INDEXED_OPTION"
                    chosen_gain = eff_gain_idx
                else:
                    chosen_bucket = "LTCG_112_NO_INDEX"
                    chosen_gain = gain_no_idx
            elif rd_option == "NO_INDEX_12_5":
                chosen_bucket = "LTCG_112_NO_INDEX"
                chosen_gain = gain_no_idx
            else:
                chosen_bucket = "LTCG_112_INDEXED_OPTION"
                chosen_gain = eff_gain_idx

            buckets_gross[chosen_bucket] += chosen_gain
            prop_results.append({
                "id": p["id"],
                "asset_class": p["asset_class"],
                "term": "LONG",
                "chosen_bucket": chosen_bucket,
                "full_value_of_consideration": _fmt_money(fvc, store),
                "section_50c_applied": s50c_applied,
                "base_cost_of_acquisition": _fmt_money(base_cost, store),
                "eligible_improvements_total": _fmt_money(imp_total, store),
                "indexed_cost_total": format(idx_cost_rounded, "f"),
                "gain": _fmt_signed(chosen_gain, store),
                "dual_option_eligible": True,
                "option_no_index_12_5": {
                    "bucket": "LTCG_112_NO_INDEX",
                    "gain": _fmt_signed(gain_no_idx, store),
                    "standalone_tax_preview": format(tax_no_idx, "f"),
                },
                "option_indexed_20": {
                    "bucket": "LTCG_112_INDEXED_OPTION",
                    "gain": _fmt_signed(eff_gain_idx, store),
                    "raw_indexed_gain": _fmt_signed(raw_gain_idx, store),
                    "standalone_tax_preview": format(tax_idx, "f"),
                },
            })
        else:
            # Verify CII years are not missing even if post-cutoff when CII table check is invoked
            _ = _lookup_cii(sale_fy, cii_table, f"{pp}.sale_date")
            _ = _lookup_cii(base_fy_eff, cii_table, f"{pp}.acquisition_date")
            buckets_gross["LTCG_112_NO_INDEX"] += gain_no_idx
            prop_results.append({
                "id": p["id"],
                "asset_class": p["asset_class"],
                "term": "LONG",
                "chosen_bucket": "LTCG_112_NO_INDEX",
                "full_value_of_consideration": _fmt_money(fvc, store),
                "section_50c_applied": s50c_applied,
                "base_cost_of_acquisition": _fmt_money(base_cost, store),
                "eligible_improvements_total": _fmt_money(imp_total, store),
                "indexed_cost_total": None,
                "gain": _fmt_signed(gain_no_idx, store),
                "dual_option_eligible": False,
                "option_no_index_12_5": {
                    "bucket": "LTCG_112_NO_INDEX",
                    "gain": _fmt_signed(gain_no_idx, store),
                    "standalone_tax_preview": format(tax_no_idx, "f"),
                },
                "option_indexed_20": None,
            })

    # Intra-head loss set-off across property buckets (s.70)
    pos = {b: max(ZERO, buckets_gross[b]) for b in buckets_gross}
    stcl = max(ZERO, -buckets_gross["STCG_NORMAL"])
    ltcl = max(ZERO, -buckets_gross["LTCG_112_NO_INDEX"]) + max(ZERO, -buckets_gross["LTCG_112_INDEXED_OPTION"])

    for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):
        t = min(ltcl, pos[b])
        pos[b] -= t
        ltcl -= t
    for b in ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX"):
        t = min(stcl, pos[b])
        pos[b] -= t
        stcl -= t

    net_total = sum(pos.values(), ZERO)
    cf_total = stcl + ltcl
    if cf_total > ZERO:
        warn("CARRY_FORWARD_NEEDS_TIMELY_RETURN", "WARN", "$.properties", "Unabsorbed capital loss carry-forward requires timely s.139(1) filing.")

    ici_cg = {
        "normal_rate": _fmt_money(pos["STCG_NORMAL"], store),
        "special": [
            {"bucket": b, "amount": _fmt_money(pos[b], store)}
            for b in ("LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION")
            if pos[b] > ZERO
        ],
    }

    return {
        "properties": prop_results,
        "any_dual_eligible": any_dual_eligible,
        "buckets_gross": {b: _fmt_signed(buckets_gross[b], store) for b in buckets_gross},
        "buckets_net": {b: _fmt_money(pos[b], store) for b in pos},
        "net_taxable_total": _fmt_money(net_total, store),
        "carried_forward_loss": {
            "STCL": _fmt_money(stcl, store),
            "LTCL": _fmt_money(ltcl, store),
            "total": _fmt_money(cf_total, store),
        },
        "ici_capital_gains": ici_cg,
        "warnings": list(warnings.values()),
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Validate, compute property CG (CII, s.50C, 2001 FMV, s.112 option), and evaluate ADR-011 alternatives."""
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
        _max_err = store.policy_int("PP_MAX_REPORTED_ERRORS")
        reading_ids = ("RD-CGP-01", "RD-CGP-02", "RD-CGP-03")
        readings_used = {rid: store.reading_value(rid) for rid in reading_ids}

        with decimal.localcontext() as ctx:
            ctx.prec = store.policy_int("PP_DECIMAL_PRECISION")
            norm = _validate_and_normalize(parsed, store)
            primary = _evaluate(norm, readings_used, store)
            warnings = list(primary["warnings"])

            # Compute ADR-011 alternatives: explicitly test the opposite property option (12.5% vs 20% indexed)
            # AND test RD-CGP-02 / RD-CGP-03 flips.
            alternatives: list[dict[str, Any]] = []
            alt_total = None

            if primary["any_dual_eligible"]:
                # Check explicit 12.5% vs explicit 20%
                alt_map_12 = dict(readings_used)
                alt_map_12["RD-CGP-01"] = "NO_INDEX_12_5"
                res_12 = _evaluate(norm, alt_map_12, store)
                alt_map_20 = dict(readings_used)
                alt_map_20["RD-CGP-01"] = "INDEXED_20"
                res_20 = _evaluate(norm, alt_map_20, store)

                # If primary matches 12.5% net buckets, the other option is 20%; else 12.5%
                if primary["buckets_net"] == res_12["buckets_net"] and primary["buckets_net"] != res_20["buckets_net"]:
                    other_res = res_20
                    other_name = "INDEXED_20"
                elif primary["buckets_net"] == res_20["buckets_net"] and primary["buckets_net"] != res_12["buckets_net"]:
                    other_res = res_12
                    other_name = "NO_INDEX_12_5"
                elif res_12["buckets_net"] != res_20["buckets_net"]:
                    other_res = res_12
                    other_name = "NO_INDEX_12_5"
                else:
                    other_res = None
                    other_name = ""

                if other_res is not None:
                    alt_total = other_res["net_taxable_total"]
                    alternatives.append({
                        "reading_id": "RD-CGP-01",
                        "reading_used": readings_used["RD-CGP-01"],
                        "alternative_reading": other_name,
                        "net_taxable_total": other_res["net_taxable_total"],
                        "buckets_net": other_res["buckets_net"],
                        "carried_forward_loss": other_res["carried_forward_loss"],
                    })

            for rid in ("RD-CGP-02", "RD-CGP-03"):
                entry = store.reading_entry(rid)
                cur = readings_used[rid]
                other = entry["alternative"] if cur == entry["default"] else entry["default"]
                alt_map = dict(readings_used)
                alt_map[rid] = other
                alt_res = _evaluate(norm, alt_map, store)
                if alt_res["buckets_net"] != primary["buckets_net"] or alt_res["carried_forward_loss"] != primary["carried_forward_loss"]:
                    if alt_total is None:
                        alt_total = alt_res["net_taxable_total"]
                    alternatives.append({
                        "reading_id": rid,
                        "reading_used": cur,
                        "alternative_reading": other,
                        "net_taxable_total": alt_res["net_taxable_total"],
                        "buckets_net": alt_res["buckets_net"],
                        "carried_forward_loss": alt_res["carried_forward_loss"],
                    })

            order_dependent = len(alternatives) > 0
            if order_dependent:
                warnings.append({
                    "code": "ORDER_DEPENDENT",
                    "severity": "WARN",
                    "path": "$.properties",
                    "message": "Pre-23-Jul-2024 property taxation option or boundary reading yields a distinct alternative; see workings.alternative_total and OPEN_QUESTIONS.md.",
                })

            workings = {
                "parameter_period": store.period["income_fy"],
                "readings_used": readings_used,
                "order_dependent": order_dependent,
                "alternatives": alternatives,
                "alternative_total": alt_total,
            }

            return {
                "pack_id": PACK_ID,
                "pack_version": PACK_VERSION,
                "status": "CALCULATED_UNAPPROVED",
                "results": {
                    "period": norm["period"],
                    "act": norm["act"],
                    "residency": norm["residency"],
                    "property_count": len(primary["properties"]),
                    "properties": primary["properties"],
                    "buckets_gross": primary["buckets_gross"],
                    "buckets_net": primary["buckets_net"],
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
        return _blocked([{"code": exc.code, "path": exc.path, "message": exc.message}])
    except Exception:
        return _blocked([{"code": "INTERNAL_ERROR", "path": "$", "message": "Unexpected internal error; no figures returned."}])


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params, readings=readings)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(raw, params=params, readings=readings)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Section 8 pure adapter: map RETURN_INPUT_V1 (+ optional capital_gains_properties) into CG_PROPERTY input."""
    if not isinstance(return_input, dict):
        raise PackBlockError("INPUT_NOT_OBJECT", "$", "return_input must be a dict")
    period_obj = return_input.get("period")
    if not isinstance(period_obj, dict) or period_obj.get("act") != "ITA_1961" or not isinstance(period_obj.get("income_fy"), str):
        raise PackBlockError("PERIOD_MISMATCH", "$.period", "Only ITA_1961 income_fy is supported")
    tp = return_input.get("taxpayer") or {}
    residency = tp.get("residency", "ROR") if isinstance(tp, dict) else "ROR"
    period_str = f"FY{period_obj['income_fy']}"
    ext = return_input.get("capital_gains_properties")
    if ext is not None:
        if not isinstance(ext, dict):
            raise PackBlockError("INPUT_TYPE", "$.capital_gains_properties", "Expected object")
        out = copy.deepcopy(ext)
        out.setdefault("period", period_str)
        out.setdefault("act", period_obj["act"])
        out.setdefault("residency", residency)
        return out
    scr = return_input.get("screening") or {}
    if isinstance(scr, dict) and scr.get("capital_gains") is True:
        return {
            "period": period_str,
            "act": period_obj["act"],
            "residency": residency,
            "properties": [],
            "missing_property_details": True,
        }
    return {
        "period": period_str,
        "act": period_obj["act"],
        "residency": residency,
        "properties": [],
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Section 8 pure adapter: emit ICI 0.1.0 heads.capital_gains fragment or populate template ICI doc."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackBlockError("INPUT_TYPE", "$", "to_ici_part requires a CALCULATED_UNAPPROVED CG_PROPERTY result")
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
