"""BFCL_FY2526: Brought-forward capital losses (s.74 / s.80 / s.115BBH).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Python 3 standard library only. All legal parameters (8-year window, target
buckets, timely-return rule, ADR-011 readings) live in params/FY2025-26.json
and are loaded by exact ID (fail-closed if missing).
"""
from __future__ import annotations

import copy
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "BFCL_FY2526"
PACK_VERSION = "0.1.0"

PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MAX_INPUT_STRING_CHARS = 4096

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

ALL_GAIN_BUCKETS = (
    "STCG_NORMAL",
    "STCG_111A",
    "LTCG_112_INDEXED_OPTION",
    "LTCG_112_NO_INDEX",
    "LTCG_112A",
    "VDA_115BBH",
)
ELIGIBLE_GAIN_BUCKETS = (
    "STCG_NORMAL",
    "STCG_111A",
    "LTCG_112_INDEXED_OPTION",
    "LTCG_112_NO_INDEX",
    "LTCG_112A",
)
STCG_BUCKETS = ("STCG_NORMAL", "STCG_111A")
LTCG_BUCKETS = ("LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A")

TIMELINESS_VALUES = ("ON_TIME", "BELATED", "CONDONED_119_2B", "UNKNOWN")
LOSS_TYPES = ("STCL", "LTCL")

RE_ASCII_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_MONEY_2DP = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_AY = re.compile(r"^AY([0-9]{4})-([0-9]{2})\Z")

TOP_REQUIRED = ("period", "act", "current_year_gains", "brought_forward_losses")
TOP_OPTIONAL = (
    "taxpayer",
    "current_year_losses",
    "current_year_return_on_time",
    "readings",
    "missing_bfcl_details",
)
TAXPAYER_OPTIONAL = ("type", "residency")
LOT_REQUIRED = ("id", "loss_ay", "loss_type", "amount", "filing_timeliness")
LOT_OPTIONAL = ("section_note", "unabsorbed_verified")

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
        raise PackBlockError("INVALID_MONEY", path, "Money must be a 2dp decimal string, not number or bool")
    if len(val) > max_digits:
        raise PackBlockError("INVALID_MONEY", path, "Money string exceeds maximum digit length")
    if val == "-0.00":
        raise PackBlockError("NEGATIVE_ZERO", path, "Negative zero is not permitted")
    if val.startswith("-"):
        raise PackBlockError("NEGATIVE_NOT_ALLOWED", path, "Negative money amount is not permitted")
    if not RE_MONEY_2DP.match(val):
        raise PackBlockError("INVALID_MONEY", path, f"Expected exact 2dp ASCII money string, got {val!r}")
    dec = Decimal(val)
    if dec > max_abs:
        raise PackBlockError("AMOUNT_OUT_OF_RANGE", path, f"Amount {val} exceeds P_MAX_ABS_AMOUNT")
    return dec


def _parse_ay(ay_str: Any, path: str) -> tuple[int, str]:
    if not isinstance(ay_str, str):
        raise PackBlockError("INVALID_TYPE", path, "Assessment year must be string AYYYYY-YY")
    m = RE_AY.match(ay_str)
    if not m:
        raise PackBlockError("INVALID_ASSESSMENT_YEAR", path, f"Expected AYYYYY-YY format, got {ay_str!r}")
    start_y = int(m.group(1))
    end_yy = int(m.group(2))
    if end_yy != (start_y + 1) % 100:
        raise PackBlockError("INVALID_ASSESSMENT_YEAR", path, f"Non-consecutive assessment year {ay_str!r}")
    return start_y, ay_str


def _format_ay(start_y: int) -> str:
    return f"AY{start_y:04d}-{(start_y + 1) % 100:02d}"


def _check_depth_and_plain(obj: Any, max_depth: int, max_digits: int) -> None:
    seen: set[int] = set()

    def _walk(node: Any, depth: int, path: str) -> None:
        if depth > max_depth:
            raise PackBlockError("INPUT_TOO_DEEP", path, f"Nesting depth exceeds {max_depth}")
        if isinstance(node, bool) or node is None:
            return
        if isinstance(node, int):
            if len(str(node)) > max_digits:
                raise PackBlockError("INPUT_TOO_LARGE", path, "Integer literal too large")
            return
        if isinstance(node, float):
            raise PackBlockError("INVALID_TYPE", path, "JSON floats are forbidden; use exact decimal strings")
        if isinstance(node, str):
            if len(node) > MAX_INPUT_STRING_CHARS:
                raise PackBlockError("INPUT_TOO_LARGE", path, f"String field exceeds {MAX_INPUT_STRING_CHARS} characters")
            return
        obj_id = id(node)
        if obj_id in seen:
            raise PackBlockError("CYCLIC_INPUT", path, "Cyclic Python container is not permitted")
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
        raise PackBlockError(
            "INVALID_READING",
            f"$.readings.{reading_id}",
            f"Reading {reading_id} must be one of {meta['allowed_values']}, got {val!r}",
        )
    return str(val)


def _validate_and_normalize(
    doc: Any,
    params: dict[str, Any],
    arg_readings: dict[str, Any] | None,
) -> dict[str, Any]:
    max_depth = int(_get_param(params, "P_MAX_JSON_DEPTH"))
    max_digits = int(_get_param(params, "P_MAX_DIGIT_CHARS"))
    max_lots = int(_get_param(params, "P_MAX_LOTS"))
    max_abs = Decimal(_get_param(params, "P_MAX_ABS_AMOUNT"))
    expected_period = _get_param(params, "P_EXPECTED_PERIOD")
    current_ay_str = _get_param(params, "P_CURRENT_ASSESSMENT_YEAR")
    current_ay_start, _ = _parse_ay(current_ay_str, "$.params.P_CURRENT_ASSESSMENT_YEAR")
    expected_act = _get_param(params, "P_EXPECTED_ACT")
    allowed_taxpayers = _get_param(params, "P_ALLOWED_TAXPAYER_TYPES")
    allowed_residencies = _get_param(params, "P_ALLOWED_RESIDENCIES")
    carry_forward_years = int(_get_param(params, "L_BFCL_CARRY_FORWARD_YEARS"))
    stcl_targets = list(_get_param(params, "L_BFCL_STCL_TARGET_BUCKETS"))
    ltcl_targets = list(_get_param(params, "L_BFCL_LTCL_TARGET_BUCKETS"))
    no_setoff_buckets = list(_get_param(params, "L_BFCL_NO_SETOFF_BUCKETS"))
    requires_timely = bool(_get_param(params, "L_BFCL_REQUIRES_TIMELY_RETURN"))
    bucket_orders = _get_param(params, "P_BUCKET_ORDERS")
    _ = _get_param(params, "P_MONEY_QUANTUM")
    _ = _get_param(params, "P_MONEY_ROUNDING")
    _ = _get_param(params, "P_MAX_INPUT_BYTES")

    _check_depth_and_plain(doc, max_depth, max_digits)
    if not isinstance(doc, dict):
        raise PackBlockError("NOT_AN_OBJECT", "$", "Top-level input must be a JSON object")

    allowed_top = set(TOP_REQUIRED) | set(TOP_OPTIONAL)
    for k in sorted(doc.keys()):
        if k not in allowed_top:
            raise PackBlockError("UNKNOWN_FIELD", f"$.{k}", f"Unknown top-level field {k!r}")
    for req in TOP_REQUIRED:
        if req not in doc:
            raise PackBlockError("MISSING_FIELD", f"$.{req}", f"Missing required field {req!r}")

    if doc.get("missing_bfcl_details") is True:
        raise PackBlockError(
            "BROUGHT_FORWARD_LEDGER_MISSING",
            "$.missing_bfcl_details",
            "RETURN_INPUT_V1 indicated brought_forward_losses=true without lot-level BFCL ledger",
        )
    if doc.get("missing_bfcl_details") not in (None, False):
        raise PackBlockError("INVALID_TYPE", "$.missing_bfcl_details", "missing_bfcl_details must be boolean")

    if doc["period"] != expected_period:
        raise PackBlockError("PERIOD_MISMATCH", "$.period", f"Expected {expected_period!r}, got {doc['period']!r}")
    if doc["act"] != expected_act:
        raise PackBlockError("ACT_UNSUPPORTED_FOR_FY2526", "$.act", f"Expected {expected_act!r}, got {doc['act']!r}")

    # Taxpayer validation
    tp = doc.get("taxpayer")
    tp_type = "INDIVIDUAL"
    residency = "ROR"
    if tp is not None:
        if not isinstance(tp, dict):
            raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")
        for k in sorted(tp.keys()):
            if k not in TAXPAYER_OPTIONAL:
                raise PackBlockError("UNKNOWN_FIELD", f"$.taxpayer.{k}", f"Unknown taxpayer field {k!r}")
        if "type" in tp:
            if not isinstance(tp["type"], str) or tp["type"] not in allowed_taxpayers:
                raise PackBlockError(
                    "NON_INDIVIDUAL_NOT_SUPPORTED",
                    "$.taxpayer.type",
                    f"Only {allowed_taxpayers} supported, got {tp['type']!r}",
                )
            tp_type = tp["type"]
        if "residency" in tp:
            if not isinstance(tp["residency"], str) or tp["residency"] not in allowed_residencies:
                raise PackBlockError(
                    "UNSUPPORTED_RESIDENCY",
                    "$.taxpayer.residency",
                    f"Residency must be one of {allowed_residencies}, got {tp['residency']!r}",
                )
            residency = tp["residency"]

    # Current-year gains
    cyg_raw = doc["current_year_gains"]
    if not isinstance(cyg_raw, dict):
        raise PackBlockError("INVALID_TYPE", "$.current_year_gains", "current_year_gains must be object")
    for k in sorted(cyg_raw.keys()):
        if k not in ALL_GAIN_BUCKETS:
            raise PackBlockError("UNKNOWN_GAIN_BUCKET", f"$.current_year_gains.{k}", f"Unknown gain bucket {k!r}")
    gains: dict[str, Decimal] = {}
    for b in ALL_GAIN_BUCKETS:
        if b in cyg_raw:
            gains[b] = _parse_money(cyg_raw[b], f"$.current_year_gains.{b}", max_abs, max_digits)
        else:
            gains[b] = ZERO

    # Optional current-year losses
    cyl_raw = doc.get("current_year_losses")
    cy_losses: dict[str, Decimal] = {"STCL": ZERO, "LTCL": ZERO}
    if cyl_raw is not None:
        if not isinstance(cyl_raw, dict):
            raise PackBlockError("INVALID_TYPE", "$.current_year_losses", "current_year_losses must be object")
        for k in sorted(cyl_raw.keys()):
            if k not in LOSS_TYPES:
                raise PackBlockError("UNKNOWN_FIELD", f"$.current_year_losses.{k}", f"Unknown loss type {k!r}")
        for lt in LOSS_TYPES:
            if lt in cyl_raw:
                cy_losses[lt] = _parse_money(cyl_raw[lt], f"$.current_year_losses.{lt}", max_abs, max_digits)

    cy_timeliness = doc.get("current_year_return_on_time")
    if cy_losses["STCL"] > ZERO or cy_losses["LTCL"] > ZERO:
        if cy_timeliness is None:
            raise PackBlockError(
                "CURRENT_YEAR_FILING_TIMELINESS_REQUIRED",
                "$.current_year_return_on_time",
                "current_year_return_on_time is required when current_year_losses > 0",
            )
    if cy_timeliness is not None:
        if cy_timeliness not in TIMELINESS_VALUES:
            raise PackBlockError(
                "INVALID_ENUM",
                "$.current_year_return_on_time",
                f"Must be one of {TIMELINESS_VALUES}",
            )
        if cy_timeliness == "UNKNOWN" and (cy_losses["STCL"] > ZERO or cy_losses["LTCL"] > ZERO):
            raise PackBlockError(
                "BFCL_FILING_TIMELINESS_UNKNOWN",
                "$.current_year_return_on_time",
                "Cannot determine s.80 eligibility when current_year_return_on_time is UNKNOWN",
            )

    # Brought-forward lots
    bf_raw = doc["brought_forward_losses"]
    if not isinstance(bf_raw, list):
        raise PackBlockError("INVALID_TYPE", "$.brought_forward_losses", "brought_forward_losses must be array")
    if len(bf_raw) > max_lots:
        raise PackBlockError("INPUT_TOO_LARGE", "$.brought_forward_losses", f"Exceeds P_MAX_LOTS ({max_lots})")

    seen_ids: set[str] = set()
    lots: list[dict[str, Any]] = []
    allowed_lot_keys = set(LOT_REQUIRED) | set(LOT_OPTIONAL)
    for idx, item in enumerate(bf_raw):
        p = f"$.brought_forward_losses[{idx}]"
        if not isinstance(item, dict):
            raise PackBlockError("INVALID_TYPE", p, "Each lot must be an object")
        for k in sorted(item.keys()):
            if k not in allowed_lot_keys:
                raise PackBlockError("UNKNOWN_FIELD", f"{p}.{k}", f"Unknown lot field {k!r}")
        for req in LOT_REQUIRED:
            if req not in item:
                raise PackBlockError("MISSING_FIELD", f"{p}.{req}", f"Missing lot field {req!r}")

        lot_id = item["id"]
        if not isinstance(lot_id, str) or not RE_ASCII_ID.match(lot_id) or len(lot_id) > 64:
            raise PackBlockError("INVALID_ID", f"{p}.id", f"Lot id must match ASCII identifier regex, got {lot_id!r}")
        if lot_id in seen_ids:
            raise PackBlockError("DUPLICATE_LOT_ID", f"{p}.id", f"Duplicate lot id {lot_id!r}")
        seen_ids.add(lot_id)

        ay_start, ay_norm = _parse_ay(item["loss_ay"], f"{p}.loss_ay")
        if ay_start >= current_ay_start:
            raise PackBlockError(
                "BFCL_LOSS_AY_NOT_PRIOR",
                f"{p}.loss_ay",
                f"Brought-forward loss_ay {ay_norm} must precede {current_ay_str}",
            )

        ltype = item["loss_type"]
        if not isinstance(ltype, str) or ltype not in LOSS_TYPES:
            raise PackBlockError("INVALID_ENUM", f"{p}.loss_type", f"loss_type must be STCL or LTCL, got {ltype!r}")

        amt = _parse_money(item["amount"], f"{p}.amount", max_abs, max_digits)

        timeliness = item["filing_timeliness"]
        if not isinstance(timeliness, str) or timeliness not in TIMELINESS_VALUES:
            raise PackBlockError(
                "INVALID_ENUM",
                f"{p}.filing_timeliness",
                f"filing_timeliness must be one of {TIMELINESS_VALUES}, got {timeliness!r}",
            )
        if timeliness == "UNKNOWN":
            raise PackBlockError(
                "BFCL_FILING_TIMELINESS_UNKNOWN",
                f"{p}.filing_timeliness",
                "Cannot decide s.80 eligibility silently when filing_timeliness is UNKNOWN",
            )

        if "unabsorbed_verified" in item and not isinstance(item["unabsorbed_verified"], bool):
            raise PackBlockError("INVALID_TYPE", f"{p}.unabsorbed_verified", "unabsorbed_verified must be boolean")

        lots.append(
            {
                "id": lot_id,
                "loss_ay": ay_norm,
                "loss_ay_start": ay_start,
                "loss_type": ltype,
                "amount": amt,
                "filing_timeliness": timeliness,
                "section_note": item.get("section_note"),
            }
        )

    doc_readings = doc.get("readings")
    if doc_readings is not None:
        if not isinstance(doc_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.readings", "readings must be object")
        for rk in sorted(doc_readings.keys()):
            if rk not in ("RD-BFCL-01", "RD-BFCL-02", "RD-BFCL-03"):
                raise PackBlockError("UNKNOWN_READING", f"$.readings.{rk}", f"Unknown reading key {rk!r}")
    if arg_readings is not None:
        if not isinstance(arg_readings, dict):
            raise PackBlockError("INVALID_TYPE", "$.arg_readings", "readings argument must be object")
        for rk in sorted(arg_readings.keys()):
            if rk not in ("RD-BFCL-01", "RD-BFCL-02", "RD-BFCL-03"):
                raise PackBlockError("UNKNOWN_READING", f"$.arg_readings.{rk}", f"Unknown reading key {rk!r}")

    rd_belated = _parse_reading_override(params, doc_readings, arg_readings, "RD-BFCL-01")
    rd_order = _parse_reading_override(params, doc_readings, arg_readings, "RD-BFCL-02")
    rd_stcl_ltcl = _parse_reading_override(params, doc_readings, arg_readings, "RD-BFCL-03")

    if not isinstance(bucket_orders, dict) or rd_order not in bucket_orders:
        raise PackBlockError("MISSING_PARAMETER", "$.params.P_BUCKET_ORDERS", f"Missing order map for {rd_order}")

    return {
        "taxpayer": {"type": tp_type, "residency": residency},
        "current_ay": current_ay_str,
        "current_ay_start": current_ay_start,
        "carry_forward_years": carry_forward_years,
        "stcl_targets": stcl_targets,
        "ltcl_targets": ltcl_targets,
        "no_setoff_buckets": no_setoff_buckets,
        "requires_timely": requires_timely,
        "bucket_orders": bucket_orders,
        "gains": gains,
        "cy_losses": cy_losses,
        "cy_timeliness": cy_timeliness or "ON_TIME",
        "lots": lots,
        "readings": {
            "RD-BFCL-01": rd_belated,
            "RD-BFCL-02": rd_order,
            "RD-BFCL-03": rd_stcl_ltcl,
        },
    }


def _run_plan(
    norm: dict[str, Any],
    rd_belated: str,
    rd_order: str,
    rd_stcl_ltcl: str,
) -> dict[str, Any]:
    current_ay_start = norm["current_ay_start"]
    cf_years = norm["carry_forward_years"]
    stcl_targets = set(norm["stcl_targets"])
    ltcl_targets = set(norm["ltcl_targets"])
    no_setoff = set(norm["no_setoff_buckets"])
    requires_timely = norm["requires_timely"]

    order_cfg = norm["bucket_orders"][rd_order]
    stcg_order = [b for b in order_cfg["STCG"] if b in stcl_targets and b not in no_setoff]
    ltcg_order_stcl = [b for b in order_cfg["LTCG"] if b in stcl_targets and b not in no_setoff]
    ltcg_order_ltcl = [b for b in order_cfg["LTCG"] if b in ltcl_targets and b not in no_setoff]

    remaining_gain = {b: norm["gains"][b] for b in ALL_GAIN_BUCKETS}

    # Build deterministic lot records sorted oldest AY first, then id
    sorted_lots = sorted(norm["lots"], key=lambda x: (x["loss_ay_start"], x["loss_type"], x["id"]))
    records: list[dict[str, Any]] = []
    for lot in sorted_lots:
        age_ay = current_ay_start - lot["loss_ay_start"]
        rem_years = max(0, cf_years - age_ay)
        expired_prior = ZERO
        forfeited_belated = ZERO
        available = ZERO
        pre_status = "ELIGIBLE"

        if age_ay > cf_years:
            expired_prior = lot["amount"]
            pre_status = "EXPIRED_BEFORE_CURRENT_AY"
            rem_years = 0
        elif requires_timely and lot["filing_timeliness"] == "BELATED" and rd_belated == "DISALLOW_BELATED":
            forfeited_belated = lot["amount"]
            pre_status = "DISALLOWED_BELATED_S80"
            rem_years = 0
        else:
            available = lot["amount"]

        records.append(
            {
                "id": lot["id"],
                "loss_ay": lot["loss_ay"],
                "loss_ay_start": lot["loss_ay_start"],
                "loss_type": lot["loss_type"],
                "filing_timeliness": lot["filing_timeliness"],
                "opening_amount": lot["amount"],
                "age_in_ay": age_ay,
                "remaining_years_after_current": rem_years,
                "expires_after_ay": _format_ay(lot["loss_ay_start"] + cf_years),
                "expired_before_current": expired_prior,
                "forfeited_belated": forfeited_belated,
                "eligible_amount": available,
                "available": available,
                "absorbed": ZERO,
                "absorbed_by_bucket": {},
                "pre_status": pre_status,
                "provisional_belated_allowed": (
                    lot["filing_timeliness"] == "BELATED" and rd_belated == "ALLOW_PROVISIONAL"
                ),
            }
        )

    applications: list[dict[str, Any]] = []
    step_no = 0

    def _apply_lot_against(rec: dict[str, Any], target_buckets: list[str], reason: str) -> None:
        nonlocal step_no
        if rec["available"] <= ZERO:
            return
        for b in target_buckets:
            if rec["available"] <= ZERO:
                break
            g = remaining_gain[b]
            if g <= ZERO:
                continue
            used = rec["available"] if rec["available"] <= g else g
            rec["available"] -= used
            rec["absorbed"] += used
            rec["absorbed_by_bucket"][b] = rec["absorbed_by_bucket"].get(b, ZERO) + used
            remaining_gain[b] = g - used
            step_no += 1
            applications.append(
                {
                    "step": f"BF-{step_no}",
                    "lot_id": rec["id"],
                    "loss_ay": rec["loss_ay"],
                    "loss_type": rec["loss_type"],
                    "target_bucket": b,
                    "amount": _fmt(used),
                    "reason": reason,
                }
            )

    # Phase 1: Brought-forward STCL against STCG buckets (oldest AY first)
    for rec in records:
        if rec["loss_type"] == "STCL":
            _apply_lot_against(rec, stcg_order, "S74_STCL_AGAINST_STCG")

    # Phase 2: Brought-forward LTCL and remaining STCL against LTCG buckets
    if rd_stcl_ltcl == "RESTRICTED_LTCL_FIRST":
        for rec in records:
            if rec["loss_type"] == "LTCL":
                _apply_lot_against(rec, ltcg_order_ltcl, "S74_LTCL_AGAINST_LTCG")
        for rec in records:
            if rec["loss_type"] == "STCL":
                _apply_lot_against(rec, ltcg_order_stcl, "S74_STCL_AGAINST_LTCG")
    else:
        # OLDEST_AY_FIRST_FIFO: consume earliest expiring AY first; tie-break LTCL before STCL within same AY
        fifo_mixed = sorted(records, key=lambda r: (r["loss_ay_start"], 0 if r["loss_type"] == "LTCL" else 1, r["id"]))
        for rec in fifo_mixed:
            if rec["loss_type"] == "LTCL":
                _apply_lot_against(rec, ltcg_order_ltcl, "S74_FIFO_LTCL_AGAINST_LTCG")
            else:
                _apply_lot_against(rec, ltcg_order_stcl, "S74_FIFO_STCL_AGAINST_LTCG")

    # Phase 3: Finalize BFCL lots (expiry at end of year 8 vs carry forward)
    bf_open_total = ZERO
    bf_exp_prior_total = ZERO
    bf_forf_belated_total = ZERO
    bf_exp_end_total = ZERO
    bf_stcl_used = ZERO
    bf_ltcl_used = ZERO
    cf_stcl_total = ZERO
    cf_ltcl_total = ZERO

    ledger_out: list[dict[str, Any]] = []
    by_ay: dict[str, dict[str, Any]] = {}

    def _add_to_by_ay(ay: str, ltype: str, amt: Decimal, rem_yrs: int, exp_ay: str) -> None:
        if ay not in by_ay:
            by_ay[ay] = {
                "loss_ay": ay,
                "STCL": ZERO,
                "LTCL": ZERO,
                "total": ZERO,
                "remaining_years_after_current": rem_yrs,
                "expires_after_ay": exp_ay,
            }
        by_ay[ay][ltype] += amt
        by_ay[ay]["total"] += amt

    for rec in records:
        bf_open_total += rec["opening_amount"]
        bf_exp_prior_total += rec["expired_before_current"]
        bf_forf_belated_total += rec["forfeited_belated"]
        if rec["loss_type"] == "STCL":
            bf_stcl_used += rec["absorbed"]
        else:
            bf_ltcl_used += rec["absorbed"]

        unabsorbed = rec["available"]
        expired_end = ZERO
        cf_out = ZERO
        if rec["pre_status"] in ("EXPIRED_BEFORE_CURRENT_AY", "DISALLOWED_BELATED_S80"):
            status = rec["pre_status"]
        else:
            if rec["remaining_years_after_current"] == 0:
                expired_end = unabsorbed
                cf_out = ZERO
                if unabsorbed == ZERO:
                    status = "ABSORBED_FULL"
                elif rec["absorbed"] > ZERO:
                    status = "ABSORBED_PARTIAL_EXPIRED"
                else:
                    status = "EXPIRED_END_OF_CURRENT_AY"
            else:
                expired_end = ZERO
                cf_out = unabsorbed
                if unabsorbed == ZERO:
                    status = "ABSORBED_FULL"
                elif rec["absorbed"] > ZERO:
                    status = "ABSORBED_PARTIAL"
                else:
                    status = "CARRIED_FORWARD_UNABSORBED"

        bf_exp_end_total += expired_end
        if rec["loss_type"] == "STCL":
            cf_stcl_total += cf_out
        else:
            cf_ltcl_total += cf_out

        if cf_out > ZERO:
            _add_to_by_ay(
                rec["loss_ay"],
                rec["loss_type"],
                cf_out,
                rec["remaining_years_after_current"],
                rec["expires_after_ay"],
            )

        ledger_out.append(
            {
                "id": rec["id"],
                "loss_ay": rec["loss_ay"],
                "loss_type": rec["loss_type"],
                "filing_timeliness": rec["filing_timeliness"],
                "opening_amount": _fmt(rec["opening_amount"]),
                "age_in_ay": rec["age_in_ay"],
                "absorbed": _fmt(rec["absorbed"]),
                "absorbed_by_bucket": {k: _fmt(v) for k, v in rec["absorbed_by_bucket"].items()},
                "expired_before_current": _fmt(rec["expired_before_current"]),
                "forfeited_belated": _fmt(rec["forfeited_belated"]),
                "expired_end_of_current": _fmt(expired_end),
                "carry_forward_out": _fmt(cf_out),
                "remaining_years_after_current": rec["remaining_years_after_current"],
                "expires_after_ay": rec["expires_after_ay"],
                "status": status,
                "provisional_belated_allowed": rec["provisional_belated_allowed"],
            }
        )

    # Phase 4: Optional current-year unabsorbed losses added to carry-forward ledger
    cy_added_total = ZERO
    cy_forf_belated = ZERO
    cy_timeliness = norm["cy_timeliness"]
    for lt in LOSS_TYPES:
        amt = norm["cy_losses"][lt]
        if amt <= ZERO:
            continue
        cy_added_total += amt
        exp_ay = _format_ay(current_ay_start + cf_years)
        if requires_timely and cy_timeliness == "BELATED" and rd_belated == "DISALLOW_BELATED":
            cy_forf_belated += amt
            bf_forf_belated_total += amt
            ledger_out.append(
                {
                    "id": f"CY-{norm['current_ay']}-{lt}",
                    "loss_ay": norm["current_ay"],
                    "loss_type": lt,
                    "filing_timeliness": cy_timeliness,
                    "opening_amount": _fmt(amt),
                    "age_in_ay": 0,
                    "absorbed": "0.00",
                    "absorbed_by_bucket": {},
                    "expired_before_current": "0.00",
                    "forfeited_belated": _fmt(amt),
                    "expired_end_of_current": "0.00",
                    "carry_forward_out": "0.00",
                    "remaining_years_after_current": 0,
                    "expires_after_ay": exp_ay,
                    "status": "DISALLOWED_BELATED_S80",
                    "provisional_belated_allowed": False,
                }
            )
        else:
            cf_out = amt
            if lt == "STCL":
                cf_stcl_total += cf_out
            else:
                cf_ltcl_total += cf_out
            _add_to_by_ay(norm["current_ay"], lt, cf_out, cf_years, exp_ay)
            ledger_out.append(
                {
                    "id": f"CY-{norm['current_ay']}-{lt}",
                    "loss_ay": norm["current_ay"],
                    "loss_type": lt,
                    "filing_timeliness": cy_timeliness,
                    "opening_amount": _fmt(amt),
                    "age_in_ay": 0,
                    "absorbed": "0.00",
                    "absorbed_by_bucket": {},
                    "expired_before_current": "0.00",
                    "forfeited_belated": "0.00",
                    "expired_end_of_current": "0.00",
                    "carry_forward_out": _fmt(cf_out),
                    "remaining_years_after_current": cf_years,
                    "expires_after_ay": exp_ay,
                    "status": "CURRENT_YEAR_CARRIED_FORWARD",
                    "provisional_belated_allowed": (cy_timeliness == "BELATED" and rd_belated == "ALLOW_PROVISIONAL"),
                }
            )

    gross_eligible_cg = sum((norm["gains"][b] for b in ALL_GAIN_BUCKETS if b not in no_setoff), ZERO)
    setoff_total = bf_stcl_used + bf_ltcl_used
    net_eligible_cg = sum((remaining_gain[b] for b in ALL_GAIN_BUCKETS if b not in no_setoff), ZERO)
    vda_untouched = sum((remaining_gain[b] for b in no_setoff if b in remaining_gain), ZERO)
    cf_total = cf_stcl_total + cf_ltcl_total

    # Conservation invariants
    assert gross_eligible_cg - setoff_total == net_eligible_cg, "Gain conservation mismatch"
    assert (
        bf_open_total + cy_added_total
        == setoff_total + bf_exp_prior_total + bf_forf_belated_total + bf_exp_end_total + cf_total
    ), "Loss conservation mismatch"

    by_ay_formatted = {}
    for ay in sorted(by_ay.keys()):
        row = by_ay[ay]
        by_ay_formatted[ay] = {
            "loss_ay": ay,
            "STCL": _fmt(row["STCL"]),
            "LTCL": _fmt(row["LTCL"]),
            "total": _fmt(row["total"]),
            "remaining_years_after_current": row["remaining_years_after_current"],
            "expires_after_ay": row["expires_after_ay"],
        }

    return {
        "after_set_off": {b: _fmt(remaining_gain[b]) for b in ALL_GAIN_BUCKETS},
        "before_set_off": {b: _fmt(norm["gains"][b]) for b in ALL_GAIN_BUCKETS},
        "totals": {
            "gross_eligible_cg": _fmt(gross_eligible_cg),
            "bfcl_set_off_total": _fmt(setoff_total),
            "bf_stcl_used": _fmt(bf_stcl_used),
            "bf_ltcl_used": _fmt(bf_ltcl_used),
            "net_eligible_cg": _fmt(net_eligible_cg),
            "vda_untouched_total": _fmt(vda_untouched),
            "bf_loss_brought_forward_total": _fmt(bf_open_total),
            "current_year_loss_added_total": _fmt(cy_added_total),
            "bf_loss_expired_before_current": _fmt(bf_exp_prior_total),
            "bf_loss_forfeited_belated": _fmt(bf_forf_belated_total),
            "bf_loss_expired_end_of_current": _fmt(bf_exp_end_total),
            "carry_forward_out_total": _fmt(cf_total),
            "carry_forward_stcl_total": _fmt(cf_stcl_total),
            "carry_forward_ltcl_total": _fmt(cf_ltcl_total),
        },
        "carry_forward_ledger": ledger_out,
        "carry_forward_by_ay": by_ay_formatted,
        "applications": applications,
    }


def _collect_warnings_and_alternatives(
    norm: dict[str, Any],
    primary: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    warnings: list[dict[str, Any]] = []
    alt_total: dict[str, Any] = {}
    readings = norm["readings"]
    no_setoff = set(norm["no_setoff_buckets"])

    has_belated_bf = any(lot["filing_timeliness"] == "BELATED" for lot in norm["lots"])
    has_belated_cy = norm["cy_timeliness"] == "BELATED" and (
        norm["cy_losses"]["STCL"] > ZERO or norm["cy_losses"]["LTCL"] > ZERO
    )
    has_condoned = any(lot["filing_timeliness"] == "CONDONED_119_2B" for lot in norm["lots"]) or (
        norm["cy_timeliness"] == "CONDONED_119_2B"
        and (norm["cy_losses"]["STCL"] > ZERO or norm["cy_losses"]["LTCL"] > ZERO)
    )

    if has_belated_bf or has_belated_cy:
        warnings.append(
            {
                "code": "BFCL_BELATED_S80_REVIEW_REQUIRED",
                "severity": "WARN",
                "message_key": "bfcl.warn.BELATED_S80_REVIEW_REQUIRED",
                "step_id": "W-BFCL-S80",
                "message": "One or more loss returns filed belatedly; governed by s.80 / s.139(1) unless s.119(2)(b) condonation applies (OPEN_QUESTIONS OQ-BFCL-01).",
            }
        )
        other_belated = "ALLOW_PROVISIONAL" if readings["RD-BFCL-01"] == "DISALLOW_BELATED" else "DISALLOW_BELATED"
        alt_b = _run_plan(norm, other_belated, readings["RD-BFCL-02"], readings["RD-BFCL-03"])
        if (
            alt_b["after_set_off"] != primary["after_set_off"]
            or alt_b["totals"]["carry_forward_out_total"] != primary["totals"]["carry_forward_out_total"]
            or alt_b["totals"]["bf_loss_forfeited_belated"] != primary["totals"]["bf_loss_forfeited_belated"]
        ):
            alt_total["BFCL:RD-BFCL-01"] = {
                "reading_id": "RD-BFCL-01",
                "alternative_reading": other_belated,
                "after_set_off": alt_b["after_set_off"],
                "totals": alt_b["totals"],
                "carry_forward_by_ay": alt_b["carry_forward_by_ay"],
            }

    if has_condoned:
        warnings.append(
            {
                "code": "CONDONATION_119_2B_USER_DECLARED",
                "severity": "INFO",
                "message_key": "bfcl.info.CONDONATION_119_2B_USER_DECLARED",
                "step_id": "W-BFCL-119",
                "message": "Carry-forward relied on user-declared CBDT condonation u/s 119(2)(b); verify formal order during CA review.",
            }
        )

    vda_amt = sum((norm["gains"][b] for b in no_setoff if b in norm["gains"]), ZERO)
    if vda_amt > ZERO and (norm["lots"] or norm["cy_losses"]["STCL"] > ZERO or norm["cy_losses"]["LTCL"] > ZERO):
        warnings.append(
            {
                "code": "VDA_NOT_ELIGIBLE_FOR_BFCL_SETOFF",
                "severity": "INFO",
                "message_key": "bfcl.info.VDA_NOT_ELIGIBLE",
                "step_id": "W-BFCL-VDA",
                "message": "VDA_115BBH cannot be reduced by brought-forward capital losses u/s 115BBH(2).",
            }
        )

    if Decimal(primary["totals"]["bf_loss_expired_before_current"]) > ZERO:
        warnings.append(
            {
                "code": "BFCL_EXPIRED_BEFORE_CURRENT_AY",
                "severity": "INFO",
                "message_key": "bfcl.info.EXPIRED_BEFORE_CURRENT_AY",
                "step_id": "W-BFCL-EXP-PRIOR",
                "message": "Losses older than 8 assessment years expired prior to AY2026-27 and were excluded from set-off and carry-forward.",
            }
        )

    if Decimal(primary["totals"]["bf_loss_expired_end_of_current"]) > ZERO:
        warnings.append(
            {
                "code": "BFCL_EXPIRED_END_OF_YEAR_8",
                "severity": "INFO",
                "message_key": "bfcl.info.EXPIRED_END_OF_YEAR_8",
                "step_id": "W-BFCL-EXP-YR8",
                "message": "Unabsorbed year-8 losses (AY2018-19) lapse at the end of AY2026-27 and do not carry forward.",
            }
        )

    other_order = "LOWEST_RATE_FIRST" if readings["RD-BFCL-02"] == "TAX_RATE_DESCENDING" else "TAX_RATE_DESCENDING"
    alt_o = _run_plan(norm, readings["RD-BFCL-01"], other_order, readings["RD-BFCL-03"])
    if alt_o["after_set_off"] != primary["after_set_off"]:
        alt_total["BFCL:RD-BFCL-02"] = {
            "reading_id": "RD-BFCL-02",
            "alternative_reading": other_order,
            "after_set_off": alt_o["after_set_off"],
            "totals": alt_o["totals"],
        }

    other_cross = "OLDEST_AY_FIRST_FIFO" if readings["RD-BFCL-03"] == "RESTRICTED_LTCL_FIRST" else "RESTRICTED_LTCL_FIRST"
    alt_c = _run_plan(norm, readings["RD-BFCL-01"], readings["RD-BFCL-02"], other_cross)
    if (
        alt_c["totals"]["carry_forward_stcl_total"] != primary["totals"]["carry_forward_stcl_total"]
        or alt_c["totals"]["carry_forward_ltcl_total"] != primary["totals"]["carry_forward_ltcl_total"]
        or alt_c["totals"]["carry_forward_out_total"] != primary["totals"]["carry_forward_out_total"]
        or alt_c["carry_forward_by_ay"] != primary["carry_forward_by_ay"]
    ):
        alt_total["BFCL:RD-BFCL-03"] = {
            "reading_id": "RD-BFCL-03",
            "alternative_reading": other_cross,
            "after_set_off": alt_c["after_set_off"],
            "totals": alt_c["totals"],
            "carry_forward_by_ay": alt_c["carry_forward_by_ay"],
        }

    if alt_total:
        warnings.append(
            {
                "code": "ORDER_DEPENDENT",
                "severity": "WARN",
                "message_key": "bfcl.warn.ORDER_DEPENDENT",
                "step_id": "W-BFCL-ALT",
                "message": f"Outcome depends on legal/ordering readings ({', '.join(sorted(alt_total.keys()))}); see workings.alternative_total.",
            }
        )

    return warnings, (alt_total if alt_total else None)


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    return run(doc, params=params, readings=readings)


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    loaded_readings: dict[str, Any] = {}
    try:
        loaded_params = load_params() if params is None else params
        norm = _validate_and_normalize(doc, loaded_params, readings)
        loaded_readings = copy.deepcopy(norm["readings"])
        primary = _run_plan(
            norm,
            norm["readings"]["RD-BFCL-01"],
            norm["readings"]["RD-BFCL-02"],
            norm["readings"]["RD-BFCL-03"],
        )
        warnings, alt_total = _collect_warnings_and_alternatives(norm, primary)
        return {
            "pack_id": PACK_ID,
            "pack_version": PACK_VERSION,
            "status": "CALCULATED_UNAPPROVED",
            "claims": _build_claims(),
            "results": {
                "period": _get_param(loaded_params, "P_EXPECTED_PERIOD"),
                "assessment_year": norm["current_ay"],
                "act": _get_param(loaded_params, "P_EXPECTED_ACT"),
                "taxpayer": norm["taxpayer"],
                **primary,
            },
            "workings": {
                "steps": [
                    {
                        "step_id": "W-BFCL-1",
                        "description": f"Checked {len(norm['lots'])} brought-forward lots against 8-AY window ending {norm['current_ay']} and s.80 timely filing.",
                    },
                    {
                        "step_id": "W-BFCL-2",
                        "description": f"Applied {len(primary['applications'])} FIFO set-off step(s) respecting s.74 STCL/LTCL rules and s.115BBH(2) VDA exclusion.",
                    },
                ],
                "alternative_total": alt_total,
            },
            "warnings": warnings,
            "scope_blocked": [],
            "readings": loaded_readings,
        }
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc, loaded_readings=loaded_readings)


def run_json(text_or_bytes: str | bytes, params: dict[str, Any] | None = None, readings: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        loaded_params = load_params() if params is None else params
        max_bytes = int(_get_param(loaded_params, "P_MAX_INPUT_BYTES"))
    except PackBlockError as exc:
        return _scope_blocked_envelope(exc)

    if isinstance(text_or_bytes, bytes):
        if len(text_or_bytes) > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes"))
        try:
            text = text_or_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return _scope_blocked_envelope(PackBlockError("INVALID_ENCODING", "$", "Payload is not valid UTF-8"))
    elif isinstance(text_or_bytes, str):
        encoded_len = len(text_or_bytes.encode("utf-8", errors="replace"))
        if encoded_len > max_bytes:
            return _scope_blocked_envelope(PackBlockError("INPUT_TOO_LARGE", "$", f"Payload exceeds {max_bytes} bytes"))
        text = text_or_bytes
    else:
        return _scope_blocked_envelope(PackBlockError("INVALID_TYPE", "$", "Input must be str or bytes"))

    def _bad_float(tok: str) -> Any:
        raise PackBlockError("INVALID_TYPE", "$", f"JSON float {tok!r} is forbidden")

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
    """Extract BFCL_FY2526 input skeleton from RETURN_INPUT_V1 document.

    RETURN_INPUT_V1 v1.0 carries screening.brought_forward_losses and
    screening.carry_forward_losses flags without an itemized prior-AY loss
    schedule or current-year CG bucket totals; sets missing_bfcl_details=True
    when brought_forward_losses is flagged without bfcl_schedule.
    """
    if not isinstance(return_input, dict):
        raise PackBlockError("INVALID_TYPE", "$", "return_input must be dict")
    taxpayer_in = return_input.get("taxpayer", {})
    if not isinstance(taxpayer_in, dict):
        raise PackBlockError("INVALID_TYPE", "$.taxpayer", "taxpayer must be object")

    res = taxpayer_in.get("residency", "ROR")
    tp_type = taxpayer_in.get("type", "INDIVIDUAL")
    screening = return_input.get("screening", {})
    has_bf = bool(screening.get("brought_forward_losses", False)) if isinstance(screening, dict) else False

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
            "type": tp_type,
            "residency": res,
        },
        "current_year_gains": {},
        "brought_forward_losses": [],
    }
    if has_bf:
        out["missing_bfcl_details"] = True
    return out


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """Emit ICI 0.1.0 fragment with updated capital_gains and carry_forward_out."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED" or not isinstance(result.get("results"), dict):
        raise PackBlockError("NOT_CALCULATED", "$", "Cannot export ICI fragment from non-calculated result")

    res = result["results"]
    after = res["after_set_off"]
    totals = res["totals"]

    special_list = []
    for bucket in ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "VDA_115BBH"):
        val = after.get(bucket, "0.00")
        if Decimal(val) > ZERO:
            special_list.append({"bucket": bucket, "amount": val})

    cf_out: dict[str, str] = {}
    if Decimal(totals["carry_forward_stcl_total"]) > ZERO:
        cf_out["STCL"] = totals["carry_forward_stcl_total"]
    if Decimal(totals["carry_forward_ltcl_total"]) > ZERO:
        cf_out["LTCL"] = totals["carry_forward_ltcl_total"]

    applied: dict[str, str] = {}
    if Decimal(totals["bf_stcl_used"]) > ZERO:
        applied["BF_STCL_USED"] = totals["bf_stcl_used"]
    if Decimal(totals["bf_ltcl_used"]) > ZERO:
        applied["BF_LTCL_USED"] = totals["bf_ltcl_used"]

    cg_fragment = {
        "normal_rate": after.get("STCG_NORMAL", "0.00"),
        "special": special_list,
    }
    setoff_fragment = {
        "applied": applied,
        "carry_forward_out": cf_out,
    }

    if template_ici is None:
        return {
            "capital_gains": cg_fragment,
            "set_off": setoff_fragment,
        }

    def _patch_block(block: dict[str, Any]) -> None:
        block["heads"]["capital_gains"] = copy.deepcopy(cg_fragment)
        merged_applied = dict(block["set_off"].get("applied", {}))
        for k, v in applied.items():
            merged_applied[k] = _fmt(Decimal(merged_applied.get(k, "0.00")) + Decimal(v))
        merged_cf = dict(block["set_off"].get("carry_forward_out", {}))
        for k, v in cf_out.items():
            merged_cf[k] = v
        block["set_off"] = {
            "applied": merged_applied,
            "carry_forward_out": merged_cf,
        }

    ici_doc = copy.deepcopy(template_ici)
    if "by_regime" in ici_doc:
        for reg in ("NEW", "OLD"):
            if reg in ici_doc["by_regime"]:
                _patch_block(ici_doc["by_regime"][reg])
    else:
        _patch_block(ici_doc)
    return ici_doc
