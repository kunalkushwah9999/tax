"""Standard reference_model entrypoint wrapper and Section 8 adapters for HPOS_FY2526 (stdlib only)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_DIR = Path(__file__).resolve().parent


def _load_impl() -> Any:
    mod = sys.modules.get("hpos_reference_impl")
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location("hpos_reference_impl", PACK_DIR / "reference_impl.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hpos_reference_impl"] = mod
    spec.loader.exec_module(mod)
    return mod


_impl = _load_impl()
PackInputError = _impl.PackInputError
compute = _impl.compute
load_params = _impl.load_params


def _req_param(P: Any, key: str) -> Any:
    if not isinstance(P, (dict, type(_impl._DEFAULT_PARAMS))) or key not in P or P[key] is None:
        raise PackInputError("MISSING_PARAMETER", f"$params.{key}", f"missing required parameter {key!r}")
    return P[key]


def _reject_float(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"float literal not allowed: {token!r}")


def _reject_const(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"non-finite constant not allowed: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise PackInputError("DUPLICATE_KEY", f"$.{k}", f"duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth(obj: Any, path: str, depth: int, max_depth: int, seen: set[int] | None = None) -> None:
    if depth > max_depth:
        raise PackInputError("BAD_JSON", path, f"depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    tracker = set() if seen is None else seen
    oid = id(obj)
    if oid in tracker:
        raise PackInputError("BAD_TYPE", path, "cyclic container not allowed")
    tracker.add(oid)
    try:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str):
                    raise PackInputError("BAD_JSON", path, "keys must be strings")
                _check_depth(v, f"{path}.{k}", depth + 1, max_depth, tracker)
            return
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                _check_depth(item, f"{path}[{i}]", depth + 1, max_depth, tracker)
            return
        raise PackInputError("BAD_TYPE", path, f"unsupported value type {type(obj).__name__}")
    finally:
        tracker.remove(oid)


def parse_strict_json(raw: str | bytes, params: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, NaN, duplicate keys, or excessive depth."""
    P = _impl._DEFAULT_PARAMS if params is None else params
    max_bytes = int(_req_param(P, "max_json_bytes"))
    max_depth = int(_req_param(P, "max_json_depth"))
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise PackInputError("BODY_TOO_LARGE", "$", "payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackInputError("BAD_JSON", "$", f"invalid UTF-8: {exc}") from exc
        if text.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
    elif isinstance(raw, str):
        if raw.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
        if len(raw.encode("utf-8")) > max_bytes:
            raise PackInputError("BODY_TOO_LARGE", "$", "payload exceeds max_json_bytes")
        text = raw
    else:
        raise PackInputError("BAD_TYPE", "$", "expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except PackInputError:
        raise
    except json.JSONDecodeError as exc:
        raise PackInputError("BAD_JSON", "$", f"malformed JSON: {exc.msg}") from exc
    _check_depth(parsed, "$", 1, max_depth)
    return parsed


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run HPOS calculation and convert PackInputError into standard INPUT_REJECTED envelope."""
    P = _impl._DEFAULT_PARAMS if params is None else params
    try:
        max_depth = int(_req_param(P, "max_json_depth"))
        _check_depth(doc, "$", 1, max_depth)
        return compute(doc, params=params)
    except PackInputError as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "field": exc.field, "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON input and execute HPOS calculation."""
    try:
        parsed = parse_strict_json(raw, params=params)
    except PackInputError as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "results": {"error": {"code": exc.code, "field": exc.field, "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, params=params)


def from_return_input(return_input: dict[str, Any], regime: str | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 to HPOS_FY2526 input schema (pure, no I/O)."""
    if not isinstance(return_input, dict) or "period" not in return_input or "other_sources" not in return_input:
        raise PackInputError("NOT_AN_OBJECT", "$", "expected RETURN_INPUT_V1 dict")
    req_reg = regime if regime is not None else return_input.get("regime", "NEW")
    if req_reg == "BOTH":
        req_reg = "NEW"
    as_of = return_input.get("filing", {}).get("filing_date") or "2026-12-08"

    hps: list[dict[str, Any]] = []
    for p in return_input.get("house_properties", []):
        row = {k: v for k, v in p.items() if k == "construction_year_end" or v is not None}
        hps.append(row)

    os_in = return_input["other_sources"]
    os_out: dict[str, Any] = {
        "interest_savings": os_in["interest_savings"],
        "interest_deposits": os_in["interest_deposits"],
        "interest_refund": os_in["interest_refund"],
        "dividends": os_in["dividends"],
        "family_pension": os_in["family_pension"],
        "gifts_non_relative_total": os_in["gifts_non_relative_total"],
        "winnings": os_in["winnings"],
    }
    if os_in.get("dividend_interest_expense") is not None:
        os_out["dividend_interest_expense"] = os_in["dividend_interest_expense"]
    if os_in.get("has_unmodelled_receipts") is not None:
        os_out["has_unmodelled_receipts"] = os_in["has_unmodelled_receipts"]
    elif return_input.get("fact_status", {}).get("other_sources") == "UNKNOWN" or return_input.get("fact_status", {}).get("house_property") == "UNKNOWN":
        os_out["has_unmodelled_receipts"] = True

    return {
        "period": dict(return_input["period"]),
        "regime": req_reg,
        "as_of": as_of,
        "house_properties": hps,
        "other_sources": os_out,
    }


def _age_category_from_return(return_input: dict[str, Any], P: Any) -> str:
    dob = date.fromisoformat(return_input["taxpayer"]["dob"])
    fy_start = int(return_input["period"]["income_fy"].split("-")[0])
    period_end = date(fy_start + 1, int(_req_param(P, "fy_end_month")), int(_req_param(P, "fy_end_day")))
    ref_day = period_end + timedelta(days=1)
    age = ref_day.year - dob.year - ((ref_day.month, ref_day.day) < (dob.month, dob.day))
    if age >= int(_req_param(P, "super_senior_age_threshold")):
        return "SUPER_SENIOR"
    if age >= int(_req_param(P, "senior_age_threshold")):
        return "SENIOR"
    return "BELOW_60"


def to_ici_part(result: dict[str, Any], return_input: dict[str, Any] | None = None, regime: str = "OLD", params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build ICI 0.1 fragment for house_property and other_sources, or full validated ICI 0.1 doc."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackInputError("RESULT_NOT_CALCULATED", "status", "cannot convert non-calculated result to ICI 0.1")
    res = result["results"]
    hp_net = res["house_property"]["net"]
    os_norm = res["other_sources"]["normal_rate"]
    os_spec = [item for item in res["other_sources"].get("special", []) if Decimal(item["amount"]) > Decimal("0.00")]

    if return_input is None:
        return {
            "heads": {
                "house_property": {"net": hp_net},
                "other_sources": {"normal_rate": os_norm, "special": os_spec},
            }
        }

    P = _impl._DEFAULT_PARAMS if params is None else params
    tp = return_input["taxpayer"]
    cr = return_input["credits"]
    return {
        "ici_version": "0.1",
        "period": dict(return_input["period"]),
        "taxpayer": {
            "type": tp["type"],
            "residency": tp["residency"],
            "dob": tp["dob"],
            "age_category": _age_category_from_return(return_input, P),
        },
        "regime": regime,
        "heads": {
            "salary": {"net": "0.00"},
            "house_property": {"net": hp_net},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": []},
            "other_sources": {"normal_rate": os_norm, "special": os_spec},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {
            "tds": cr["tds"] or "0.00",
            "tcs": cr["tcs"] or "0.00",
            "advance_tax": cr["advance_tax"] or "0.00",
            "self_assessment_tax": cr["self_assessment_tax"] or "0.00",
        },
    }
