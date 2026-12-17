"""CG_EXEMPT_FY2526: Capital gains reinvestment exemptions (ss.54, 54F, 54EC, 54B).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All caps, time windows, supported sections,
and ADR-011 readings live in params/FY2025-26.json and fail closed if missing.
Post-filing lock-in & unutilized CGAS clawback are NOT tracked here (SPEC.md).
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

PACK_ID = "CG_EXEMPT_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_INPUT_STRING_CHARS = 4096

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

ALL_BUCKETS = (
    "STCG_NORMAL",
    "STCG_111A",
    "LTCG_112_INDEXED_OPTION",
    "LTCG_112_NO_INDEX",
    "LTCG_112A",
    "VDA_115BBH",
)
RATE_PRIORITY = {
    "LTCG_112_INDEXED_OPTION": 0,
    "STCG_NORMAL": 1,
    "STCG_111A": 2,
    "LTCG_112_NO_INDEX": 3,
    "LTCG_112A": 4,
    "VDA_115BBH": 5,
}
REINVESTMENT_MODES = ("PURCHASE", "CONSTRUCTION", "SPECIFIED_BONDS")

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")

TOP_REQUIRED = ("period", "act", "buckets", "claims")
TOP_OPTIONAL = ("taxpayer", "readings", "missing_exempt_details")
TAXPAYER_OPTIONAL = ("type", "residency")

CLAIM_REQUIRED = (
    "id",
    "section",
    "bucket",
    "transfer_date",
    "gain_amount",
    "reinvestment_mode",
    "invested_amount",
)
CLAIM_OPTIONAL = (
    "investment_date",
    "cgas_deposited",
    "cgas_deposited_on_time",
    "net_consideration",
    "owns_more_than_one_other_house",
    "claiming_two_houses_option",
    "prior_2yr_agri_use",
)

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


def _fmt(val: Decimal) -> str:
    return f"{val.quantize(CENT):.2f}"


def _parse_money(val: Any, path: str, max_abs: Decimal, max_digits: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str):
        raise PackBlockError("INVALID_MONEY", path, "Money must be a 2dp ASCII string")
    if len(val) > max_digits:
        raise PackBlockError("INVALID_MONEY", path, "Money string exceeds max length")
    if val == "-0.00":
        raise PackBlockError("NEGATIVE_ZERO", path, "Negative zero is forbidden")
    if val.startswith("-"):
        raise PackBlockError("NEGATIVE_NOT_ALLOWED", path, "Negative amount is forbidden")
    if not RE_MONEY_2DP.match(val):
        raise PackBlockError("INVALID_MONEY", path, f"Expected 2dp ASCII string, got {val!r}")
    dec = Decimal(val)
    if dec > max_abs:
        raise PackBlockError("AMOUNT_OUT_OF_RANGE", path, f"Amount {val} exceeds ceiling")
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
        raise PackBlockError("INVALID_DATE", path, f"Calendar error in date {val!r}: {exc}") from exc


def _add_calendar_months(dt: datetime.date, months: int) -> datetime.date:
    total = dt.month - 1 + months
    year = dt.year + total // 12
    month = total % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(dt.day, last_day))


def _proportion_paise(gain: Decimal, cost: Decimal, net_cons: Decimal, rounding_mode: str) -> Decimal:
    """Exact integer paise rational product gain * cost / net_cons without float or truncation."""
    g_p = int(gain * 100)
    c_p = int(cost * 100)
    n_p = int(net_cons * 100)
    if n_p <= 0 or g_p <= 0 or c_p <= 0:
        return ZERO
    num = g_p * c_p
    q, rem = divmod(num, n_p)
    if rem != 0:
        if rounding_mode == decimal.ROUND_HALF_UP and rem * 2 >= n_p:
            q += 1
        elif rounding_mode == decimal.ROUND_UP:
            q += 1
        elif rounding_mode == decimal.ROUND_HALF_EVEN:
            if rem * 2 > n_p or (rem * 2 == n_p and q % 2 == 1):
                q += 1
    res = (Decimal(q) / Decimal(100)).quantize(CENT)
    return gain if res > gain else res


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
            raise PackBlockError("INVALID_TYPE", path, "JSON floats forbidden")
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
                    raise PackBlockError("INVALID_TYPE", path, "Keys must be strings")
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
        raise PackBlockError("MISSING_PARAMETER", f"$.params.{reading_id}", f"Missing reading {reading_id}")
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
    max_claims = int(_get_param(params, "P_MAX_CLAIMS"))
    max_abs = Decimal(_get_param(params, "P_MAX_ABS_AMOUNT"))
    expected_period = _get_param(params, "P_EXPECTED_PERIOD")
    expected_act = _get_param(params, "P_EXPECTED_ACT")
    fy_start = _parse_date(_get_param(params, "P_FY_START"), "$.params.P_FY_START")
    fy_end = _parse_date(_get_param(params, "P_FY_END"), "$.params.P_FY_END")
    allowed_taxpayers = _get_param(params, "P_ALLOWED_TAXPAYER_TYPES")
    allowed_residencies = _get_param(params, "P_ALLOWED_RESIDENCIES")
    supported_sections = set(_get_param(params, "L_SUPPORTED_SECTIONS"))
    eligible_map = _get_param(params, "L_SECTION_ELIGIBLE_BUCKETS")
    cap_54 = Decimal(_get_param(params, "L_54_MAX_COST_CAP"))
    cap_54_two_house = Decimal(_get_param(params, "L_54_TWO_HOUSE_GAIN_CAP"))
    cap_54f = Decimal(_get_param(params, "L_54F_MAX_COST_CAP"))
    cap_54ec = Decimal(_get_param(params, "L_54EC_MAX_CAP"))
    m_before = int(_get_param(params, "L_PURCHASE_BEFORE_MONTHS"))
    m_after = int(_get_param(params, "L_PURCHASE_AFTER_MONTHS"))
    m_construct = int(_get_param(params, "L_CONSTRUCT_AFTER_MONTHS"))
    m_54ec = int(_get_param(params, "L_54EC_WINDOW_MONTHS"))
    rounding_name = _get_param(params, "P_MONEY_ROUNDING")
    rounding_mode = getattr(decimal, rounding_name, None)
    if rounding_mode is None:
        raise PackBlockError("MISSING_PARAMETER", "$.params.P_MONEY_ROUNDING", f"Invalid rounding {rounding_name!r}")
    _ = _get_param(params, "P_MONEY_QUANTUM")
    _ = _get_param(params, "P_MAX_INPUT_BYTES")

    _check_depth_and_plain(doc, max_depth, max_digits)
    if not isinstance(doc, dict):
        raise PackBlockError("NOT_AN_OBJECT", "$", "Top-level input must be JSON object")

    allowed_top = set(TOP_REQUIRED) | set(TOP_OPTIONAL)
    for k in sorted(doc.keys()):
        if k not in allowed_top:
            raise PackBlockError("UNKNOWN_FIELD", f"$.{k}", f"Unknown field {k!r}")
    for req in TOP_REQUIRED:
        if req not in doc:
            raise PackBlockError("MISSING_FIELD", f"$.{req}", f"Missing field {req!r}")

    if doc.get("missing_exempt_details") is True:
        raise PackBlockError(
            "EXEMPTION_SCHEDULE_MISSING",
            "$.missing_exempt_details",
            "RETURN_INPUT_V1 indicated capital gains without reinvestment exemption claim schedule",
        )
    if doc.get("missing_exempt_details") not in (None, False):
        raise PackBlockError("INVALID_TYPE", "$.missing_exempt_details", "Must be boolean")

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

    raw_buckets = doc["buckets"]
    if not isinstance(raw_buckets, dict):
        raise PackBlockError("INVALID_TYPE", "$.buckets", "buckets must be object")
    for k in sorted(raw_buckets.keys()):
        if k not in ALL_BUCKETS:
            raise PackBlockError("UNKNOWN_GAIN_BUCKET", f"$.buckets.{k}", f"Unknown bucket {k!r}")
    buckets = {
        b: (_parse_money(raw_buckets[b], f"$.buckets.{b}", max_abs, max_digits) if b in raw_buckets else ZERO)
        for b in ALL_BUCKETS
    }

    raw_claims = doc["claims"]
    if not isinstance(raw_claims, list):
        raise PackBlockError("INVALID_TYPE", "$.claims", "claims must be array")
    if len(raw_claims) > max_claims:
        raise PackBlockError("INPUT_TOO_LARGE", "$.claims", f"Claims exceed P_MAX_CLAIMS ({max_claims})")

    claims: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    allowed_claim_keys = set(CLAIM_REQUIRED) | set(CLAIM_OPTIONAL)

    for idx, item in enumerate(raw_claims):
        p = f"$.claims[{idx}]"
        if not isinstance(item, dict):
            raise PackBlockError("INVALID_TYPE", p, "Each claim must be object")
        for k in sorted(item.keys()):
            if k not in allowed_claim_keys:
                raise PackBlockError("UNKNOWN_FIELD", f"{p}.{k}", f"Unknown field {k!r}")
        for req in CLAIM_REQUIRED:
            if req not in item:
                raise PackBlockError("MISSING_FIELD", f"{p}.{req}", f"Missing field {req!r}")

        cid = item["id"]
        if not isinstance(cid, str) or not RE_ASCII_ID.match(cid) or len(cid) > 64:
            raise PackBlockError("INVALID_ID", f"{p}.id", f"Invalid claim id {cid!r}")
        if cid in seen_ids:
            raise PackBlockError("DUPLICATE_CLAIM_ID", f"{p}.id", f"Duplicate claim id {cid!r}")
        seen_ids.add(cid)

        sec = item["section"]
        if not isinstance(sec, str) or sec not in supported_sections:
            raise PackBlockError(
                "UNSUPPORTED_EXEMPTION_SECTION",
                f"{p}.section",
                f"Section {sec!r} is unsupported or unsourced; supported sections: {sorted(supported_sections)}",
            )

        bucket = item["bucket"]
        if not isinstance(bucket, str) or bucket not in ALL_BUCKETS:
            raise PackBlockError("UNKNOWN_GAIN_BUCKET", f"{p}.bucket", f"Unknown bucket {bucket!r}")
        if bucket not in eligible_map.get(sec, []):
            raise PackBlockError(
                "INELIGIBLE_GAIN_BUCKET_FOR_SECTION",
                f"{p}.bucket",
                f"Bucket {bucket!r} is ineligible for exemption u/s {sec}",
            )

        tdate = _parse_date(item["transfer_date"], f"{p}.transfer_date")
        if tdate < fy_start or tdate > fy_end:
            raise PackBlockError(
                "TRANSFER_DATE_OUTSIDE_FY",
                f"{p}.transfer_date",
                f"Transfer date {tdate.isoformat()} outside FY2025-26",
            )

        gain_amt = _parse_money(item["gain_amount"], f"{p}.gain_amount", max_abs, max_digits)
        if gain_amt <= ZERO:
            raise PackBlockError("NON_POSITIVE_GAIN_FOR_EXEMPTION", f"{p}.gain_amount", "gain_amount must be > 0.00")
        if gain_amt > buckets[bucket]:
            raise PackBlockError(
                "CLAIM_GAIN_EXCEEDS_BUCKET",
                f"{p}.gain_amount",
                f"Claim gain_amount {gain_amt} exceeds bucket {bucket} balance {buckets[bucket]}",
            )

        mode = item["reinvestment_mode"]
        if not isinstance(mode, str) or mode not in REINVESTMENT_MODES:
            raise PackBlockError("INVALID_ENUM", f"{p}.reinvestment_mode", f"Must be one of {REINVESTMENT_MODES}")
        if sec == "54EC" and mode != "SPECIFIED_BONDS":
            raise PackBlockError("INVALID_REINVESTMENT_MODE", f"{p}.reinvestment_mode", "s.54EC requires SPECIFIED_BONDS")
        if sec in ("54", "54F") and mode not in ("PURCHASE", "CONSTRUCTION"):
            raise PackBlockError("INVALID_REINVESTMENT_MODE", f"{p}.reinvestment_mode", f"s.{sec} requires PURCHASE or CONSTRUCTION")
        if sec == "54B" and mode != "PURCHASE":
            raise PackBlockError("INVALID_REINVESTMENT_MODE", f"{p}.reinvestment_mode", "s.54B requires PURCHASE")

        invested = _parse_money(item["invested_amount"], f"{p}.invested_amount", max_abs, max_digits)
        inv_date: datetime.date | None = None
        if "investment_date" in item and item["investment_date"] is not None:
            inv_date = _parse_date(item["investment_date"], f"{p}.investment_date")
        elif invested > ZERO:
            raise PackBlockError(
                "INVESTMENT_DATE_REQUIRED",
                f"{p}.investment_date",
                "investment_date is required when invested_amount > 0.00",
            )

        cgas = _parse_money(item["cgas_deposited"], f"{p}.cgas_deposited", max_abs, max_digits) if "cgas_deposited" in item else ZERO
        if sec == "54EC" and cgas > ZERO:
            raise PackBlockError("CGAS_NOT_APPLICABLE_TO_54EC", f"{p}.cgas_deposited", "CGAS deposit is inapplicable to s.54EC bonds")

        cgas_on_time: bool | None = item.get("cgas_deposited_on_time")
        if cgas > ZERO:
            if not isinstance(cgas_on_time, bool):
                raise PackBlockError("CGAS_TIMELINESS_REQUIRED", f"{p}.cgas_deposited_on_time", "cgas_deposited_on_time bool required when cgas_deposited > 0")
        elif cgas_on_time is not None and not isinstance(cgas_on_time, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.cgas_deposited_on_time", "Must be boolean")

        net_cons: Decimal | None = None
        if sec == "54F":
            if "net_consideration" not in item:
                raise PackBlockError("NET_CONSIDERATION_REQUIRED_FOR_54F", f"{p}.net_consideration", "s.54F requires net_consideration")
            net_cons = _parse_money(item["net_consideration"], f"{p}.net_consideration", max_abs, max_digits)
            if net_cons <= ZERO:
                raise PackBlockError("NON_POSITIVE_NET_CONSIDERATION", f"{p}.net_consideration", "net_consideration must be > 0.00")
        elif "net_consideration" in item:
            net_cons = _parse_money(item["net_consideration"], f"{p}.net_consideration", max_abs, max_digits)

        owns_multi = item.get("owns_more_than_one_other_house", False)
        if not isinstance(owns_multi, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.owns_more_than_one_other_house", "Must be boolean")

        two_houses = item.get("claiming_two_houses_option", False)
        if not isinstance(two_houses, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.claiming_two_houses_option", "Must be boolean")

        prior_agri = item.get("prior_2yr_agri_use")
        if sec == "54B":
            if not isinstance(prior_agri, bool):
                raise PackBlockError("PRIOR_AGRI_USE_FLAG_REQUIRED", f"{p}.prior_2yr_agri_use", "s.54B requires boolean prior_2yr_agri_use")
        elif prior_agri is not None and not isinstance(prior_agri, bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.prior_2yr_agri_use", "Must be boolean")

        claims.append(
            {
                "id": cid,
                "section": sec,
                "bucket": bucket,
                "transfer_date": tdate,
                "gain_amount": gain_amt,
                "reinvestment_mode": mode,
                "invested_amount": invested,
                "investment_date": inv_date,
                "cgas_deposited": cgas,
                "cgas_on_time": True if cgas_on_time is None else cgas_on_time,
                "net_consideration": net_cons,
                "owns_multi": owns_multi,
                "two_houses": two_houses,
                "prior_agri": True if prior_agri is None else prior_agri,
            }
        )

    doc_readings = doc.get("readings")
    if doc_readings is not None:
        if not isinstance(doc_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.readings", "readings must be object")
        for rk in sorted(doc_readings.keys()):
            if rk not in ("RD-CGX-01", "RD-CGX-02"):
                raise PackBlockError("UNKNOWN_READING", f"$.readings.{rk}", f"Unknown reading {rk!r}")
    if arg_readings is not None:
        if not isinstance(arg_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.arg_readings", "readings argument must be object")
        for rk in sorted(arg_readings.keys()):
            if rk not in ("RD-CGX-01", "RD-CGX-02"):
                raise PackBlockError("UNKNOWN_READING", f"$.arg_readings.{rk}", f"Unknown reading {rk!r}")

    rd_constr = _parse_reading_override(params, doc_readings, arg_readings, "RD-CGX-01")
    rd_alloc = _parse_reading_override(params, doc_readings, arg_readings, "RD-CGX-02")

    return {
        "taxpayer": {"type": tp_type, "residency": residency},
        "buckets": buckets,
        "claims": claims,
        "cap_54": cap_54,
        "cap_54_two_house": cap_54_two_house,
        "cap_54f": cap_54f,
        "cap_54ec": cap_54ec,
        "m_before": m_before,
        "m_after": m_after,
        "m_construct": m_construct,
        "m_54ec": m_54ec,
        "rounding_mode": rounding_mode,
        "readings": {"RD-CGX-01": rd_constr, "RD-CGX-02": rd_alloc},
    }


def _evaluate(norm: dict[str, Any], rd_constr: str, rd_alloc: str) -> dict[str, Any]:
    remaining_bucket = {b: norm["buckets"][b] for b in ALL_BUCKETS}
    exempt_by_bucket = {b: ZERO for b in ALL_BUCKETS}
    rem_54ec_cap = norm["cap_54ec"]

    if rd_alloc == "HIGHEST_TAX_RATE_BUCKET_FIRST":
        ordered = sorted(norm["claims"], key=lambda c: (RATE_PRIORITY[c["bucket"]], c["section"], c["id"]))
    else:
        ordered = sorted(norm["claims"], key=lambda c: c["id"])

    claim_results: list[dict[str, Any]] = []
    notes: set[str] = set()

    for c in ordered:
        sec = c["section"]
        bucket = c["bucket"]
        tdate = c["transfer_date"]
        mode = c["reinvestment_mode"]
        inv_amt = c["invested_amount"]
        inv_date = c["investment_date"]
        cgas_amt = c["cgas_deposited"]

        window_ok = True
        inv_eligible = ZERO
        if inv_amt > ZERO and inv_date is not None:
            if sec in ("54", "54F"):
                if mode == "PURCHASE":
                    lo = _add_calendar_months(tdate, -norm["m_before"])
                    hi = _add_calendar_months(tdate, norm["m_after"])
                    window_ok = lo <= inv_date <= hi
                else:
                    lo = _add_calendar_months(tdate, -norm["m_before"]) if rd_constr == "ALLOW_PRE_SALE_IF_WITHIN_3Y" else tdate
                    hi = _add_calendar_months(tdate, norm["m_construct"])
                    window_ok = lo <= inv_date <= hi
            elif sec == "54EC":
                hi = _add_calendar_months(tdate, norm["m_54ec"])
                window_ok = tdate <= inv_date <= hi
            elif sec == "54B":
                hi = _add_calendar_months(tdate, norm["m_after"])
                window_ok = tdate <= inv_date <= hi
            inv_eligible = inv_amt if window_ok else ZERO
            if not window_ok:
                notes.add("INVESTMENT_OUTSIDE_STATUTORY_WINDOW")

        cgas_eligible = cgas_amt if (cgas_amt > ZERO and c["cgas_on_time"]) else ZERO
        if cgas_amt > ZERO and not c["cgas_on_time"]:
            notes.add("CGAS_DEPOSITED_AFTER_DUE_DATE")

        total_reinvested = inv_eligible + cgas_eligible
        disqualified_reason: str | None = None

        if sec == "54":
            if c["two_houses"] and c["gain_amount"] > norm["cap_54_two_house"]:
                disqualified_reason = "S54_TWO_HOUSE_GAIN_EXCEEDS_2CR"
                notes.add(disqualified_reason)
                computed = ZERO
            else:
                capped_cost = min(total_reinvested, norm["cap_54"])
                computed = min(c["gain_amount"], capped_cost)
        elif sec == "54F":
            if c["owns_multi"]:
                disqualified_reason = "S54F_DISQUALIFIED_MULTIPLE_HOUSES"
                notes.add(disqualified_reason)
                computed = ZERO
            else:
                capped_cost = min(total_reinvested, norm["cap_54f"])
                assert c["net_consideration"] is not None
                if capped_cost >= c["net_consideration"]:
                    computed = c["gain_amount"]
                else:
                    computed = _proportion_paise(c["gain_amount"], capped_cost, c["net_consideration"], norm["rounding_mode"])
        elif sec == "54EC":
            eligible_for_cap = min(c["gain_amount"], total_reinvested, rem_54ec_cap)
            rem_54ec_cap -= eligible_for_cap
            computed = eligible_for_cap
        else:  # 54B
            if not c["prior_agri"]:
                disqualified_reason = "S54B_PRIOR_AGRI_USE_NOT_MET"
                notes.add(disqualified_reason)
                computed = ZERO
            else:
                computed = min(c["gain_amount"], total_reinvested)

        bucket_avail = remaining_bucket[bucket]
        exempt_granted = min(computed, bucket_avail)
        remaining_bucket[bucket] -= exempt_granted
        exempt_by_bucket[bucket] += exempt_granted

        claim_results.append(
            {
                "id": c["id"],
                "section": sec,
                "bucket": bucket,
                "gain_amount": _fmt(c["gain_amount"]),
                "eligible_investment": _fmt(inv_eligible),
                "eligible_cgas": _fmt(cgas_eligible),
                "statutory_exempt": _fmt(computed),
                "exempt_granted": _fmt(exempt_granted),
                "window_ok": window_ok,
                "disqualified_reason": disqualified_reason,
            }
        )

    gross_total = sum(norm["buckets"].values(), ZERO)
    exempt_total = sum(exempt_by_bucket.values(), ZERO)
    remaining_total = sum(remaining_bucket.values(), ZERO)
    assert gross_total - exempt_total == remaining_total, "Gain exemption conservation mismatch"

    return {
        "before_exemption": {b: _fmt(norm["buckets"][b]) for b in ALL_BUCKETS},
        "exempt_by_bucket": {b: _fmt(exempt_by_bucket[b]) for b in ALL_BUCKETS},
        "remaining_taxable_by_bucket": {b: _fmt(remaining_bucket[b]) for b in ALL_BUCKETS},
        "totals": {
            "gross_capital_gains_total": _fmt(gross_total),
            "exempt_total": _fmt(exempt_total),
            "remaining_taxable_total": _fmt(remaining_total),
            "s54ec_cap_remaining": _fmt(rem_54ec_cap),
        },
        "claims": sorted(claim_results, key=lambda r: r["id"]),
        "condition_notes": sorted(notes),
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

    rd_constr = norm["readings"]["RD-CGX-01"]
    rd_alloc = norm["readings"]["RD-CGX-02"]
    primary = _evaluate(norm, rd_constr, rd_alloc)

    warnings: list[dict[str, Any]] = []
    alt_total: dict[str, Any] = {}

    for code in primary["condition_notes"]:
        warnings.append(
            {
                "code": code,
                "severity": "WARN",
                "message_key": f"cg_exempt.warn.{code}",
                "step_id": "W-CGX-1",
                "message": f"Exemption condition warning {code} reduced claimed relief to 0.00 where applicable.",
            }
        )

    if Decimal(primary["totals"]["exempt_total"]) > ZERO:
        warnings.append(
            {
                "code": "POST_FILING_LOCKIN_NOT_TRACKED",
                "severity": "INFO",
                "message_key": "cg_exempt.info.LOCKIN_NOT_TRACKED",
                "step_id": "W-CGX-2",
                "message": "Post-filing holding lock-in (3y/5y) and unutilized CGAS withdrawal clawback in subsequent AYs are NOT tracked by CG_EXEMPT_FY2526.",
            }
        )

    other_constr = "ALLOW_PRE_SALE_IF_WITHIN_3Y" if rd_constr == "STRICT_POST_TRANSFER_ONLY" else "STRICT_POST_TRANSFER_ONLY"
    alt_c = _evaluate(norm, other_constr, rd_alloc)
    if alt_c["exempt_by_bucket"] != primary["exempt_by_bucket"]:
        alt_total["CG_EXEMPT:RD-CGX-01"] = {
            "reading_id": "RD-CGX-01",
            "alternative_reading": other_constr,
            "exempt_by_bucket": alt_c["exempt_by_bucket"],
            "remaining_taxable_by_bucket": alt_c["remaining_taxable_by_bucket"],
        }

    other_alloc = "SORTED_BY_ID" if rd_alloc == "HIGHEST_TAX_RATE_BUCKET_FIRST" else "HIGHEST_TAX_RATE_BUCKET_FIRST"
    alt_a = _evaluate(norm, rd_constr, other_alloc)
    if alt_a["exempt_by_bucket"] != primary["exempt_by_bucket"]:
        alt_total["CG_EXEMPT:RD-CGX-02"] = {
            "reading_id": "RD-CGX-02",
            "alternative_reading": other_alloc,
            "exempt_by_bucket": alt_a["exempt_by_bucket"],
            "remaining_taxable_by_bucket": alt_a["remaining_taxable_by_bucket"],
        }

    if alt_total:
        warnings.append(
            {
                "code": "ORDER_DEPENDENT",
                "severity": "WARN",
                "message_key": "cg_exempt.warn.ORDER_DEPENDENT",
                "step_id": "W-CGX-ALT",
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
            "tracking_post_filing_lockin": False,
            **{k: v for k, v in primary.items() if k != "condition_notes"},
        },
        "workings": {
            "steps": [
                {
                    "step_id": "W-CGX-1",
                    "description": f"Evaluated {len(norm['claims'])} reinvestment claim(s) across ss.54, 54F, 54EC, 54B; exempt_total={primary['totals']['exempt_total']}.",
                },
                {
                    "step_id": "W-CGX-2",
                    "description": f"Remaining taxable gains after exemptions = {primary['totals']['remaining_taxable_total']}; post-filing lock-in tracking disabled.",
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
    """Extract CG_EXEMPT_FY2526 skeleton from RETURN_INPUT_V1.

    Fails closed via missing_exempt_details=True when screening.capital_gains is
    true without a reinvestment claim schedule in RETURN_INPUT_V1 v1.0.
    """
    if not isinstance(return_input, dict):
        raise PackBlockError("INVALID_TYPE", "$", "return_input must be dict")
    taxpayer_in = return_input.get("taxpayer", {})
    if not isinstance(taxpayer_in, dict):
        raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")

    screening = return_input.get("screening", {})
    has_cg = bool(screening.get("capital_gains", False)) if isinstance(screening, dict) else False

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
        "buckets": {},
        "claims": [],
    }
    if has_cg:
        out["missing_exempt_details"] = True
    return out


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Emit ICI 0.1.0 capital_gains fragment with remaining taxable gains post-exemptions."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED" or not isinstance(result.get("results"), dict):
        raise PackBlockError("NOT_CALCULATED", "$", "Cannot export ICI fragment from non-calculated result")

    rem = result["results"]["remaining_taxable_by_bucket"]
    special_list = []
    for b in ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "VDA_115BBH"):
        val = rem[b]
        if Decimal(val) > ZERO:
            special_list.append({"bucket": b, "amount": val})

    cg_fragment = {
        "normal_rate": rem["STCG_NORMAL"],
        "special": special_list,
    }
    if template_ici is None:
        return {"capital_gains": cg_fragment}

    ici_doc = copy.deepcopy(template_ici)
    if "by_regime" in ici_doc:
        for reg in ("NEW", "OLD"):
            if reg in ici_doc["by_regime"]:
                ici_doc["by_regime"][reg]["heads"]["capital_gains"] = copy.deepcopy(cg_fragment)
    else:
        ici_doc["heads"]["capital_gains"] = cg_fragment
    return ici_doc
