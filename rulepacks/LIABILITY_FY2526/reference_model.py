"""Standard reference_model entrypoint wrapper for LIABILITY_FY2526 (M3, stdlib only)."""

from __future__ import annotations

import copy
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

PACK_DIR = Path(__file__).resolve().parent


def _load_impl() -> Any:
    mod = sys.modules.get("liability_reference_impl")
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location("liability_reference_impl", PACK_DIR / "reference_impl.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["liability_reference_impl"] = mod
    spec.loader.exec_module(mod)
    return mod


_impl = _load_impl()
PackInputError = _impl.PackInputError
compute = _impl.compute
load_params = _impl.load_params


def _claims_false() -> dict[str, bool]:
    return {
        "approved": False,
        "ca_reviewed": False,
        "filing_ready": False,
        "independent_ca_approved": False,
        "measured_scale_claim": False,
        "official_utility_verified": False,
        "production_ready": False,
        "public_release_authorized": False,
    }


def _check_depth(node: Any, limit: int, depth: int = 1) -> None:
    if depth > limit:
        raise ValueError("JSON nesting exceeds maximum allowed depth")
    if isinstance(node, dict):
        for val in node.values():
            _check_depth(val, limit, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _check_depth(item, limit, depth + 1)


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key: {k}")
        out[k] = v
    return out


def _reject_float_token(tok: str) -> Any:
    raise ValueError(f"JSON float literal forbidden: {tok}")


def _reject_const_token(tok: str) -> Any:
    raise ValueError(f"Non-finite constant forbidden: {tok}")


def run(
    doc: Any,
    params: Any = None,
    readings: dict[str, str] | None = None,
    surcharge_result: Any = None,
) -> dict[str, Any]:
    """Run LIABILITY calculation and map PackInputError cleanly into INPUT_REJECTED / SCOPE_BLOCKED."""
    try:
        return compute(doc, params=params, readings=readings, surcharge_result=surcharge_result)
    except PackInputError as exc:
        if exc.code in ("MISSING_PARAMETER", "INVALID_PARAMS"):
            return {
                "pack_id": _impl.PACK_ID,
                "pack_version": _impl.PACK_VERSION,
                "status": "SCOPE_BLOCKED",
                "claims": _claims_false(),
                "order_dependent": False,
                "alternative_total": {},
                "results": None,
                "workings": [],
                "warnings": [],
                "scope_blocked": {"code": exc.code, "reasons": [f"{exc.code}: {exc}"]},
            }
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "claims": _claims_false(),
            "order_dependent": False,
            "alternative_total": {},
            "results": {"error": {"code": exc.code, "field": exc.field, "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }


def run_json(
    raw: str | bytes,
    params: Any = None,
    readings: dict[str, str] | None = None,
    surcharge_result: Any = None,
) -> dict[str, Any]:
    """Parse strict JSON input (no floats, NaN/Infinity, duplicate keys, or oversized payload) and run."""
    params_map = _impl._normalize_params_arg(params)
    try:
        max_bytes = _impl._get_param(params_map, "max_input_bytes")
        max_depth = _impl._get_param(params_map, "max_json_depth")
    except PackInputError as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "SCOPE_BLOCKED",
            "claims": _claims_false(),
            "order_dependent": False,
            "alternative_total": {},
            "results": None,
            "workings": [],
            "warnings": [],
            "scope_blocked": {"code": exc.code, "reasons": [f"{exc.code}: {exc}"]},
        }
    try:
        if isinstance(raw, bytes):
            if len(raw) > max_bytes:
                raise ValueError("Payload exceeds max_input_bytes")
            text = raw.decode("utf-8", errors="strict")
        elif isinstance(raw, str):
            if len(raw.encode("utf-8")) > max_bytes:
                raise ValueError("Payload exceeds max_input_bytes")
            text = raw
        else:
            raise ValueError("raw payload must be str or bytes")
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_dup_keys,
            parse_float=_reject_float_token,
            parse_constant=_reject_const_token,
        )
        _check_depth(parsed, max_depth)
    except Exception as exc:
        return {
            "pack_id": _impl.PACK_ID,
            "pack_version": _impl.PACK_VERSION,
            "status": "INPUT_REJECTED",
            "claims": _claims_false(),
            "order_dependent": False,
            "alternative_total": {},
            "results": {"error": {"code": "BAD_JSON", "field": "$", "message": str(exc)}},
            "workings": [],
            "warnings": [],
            "scope_blocked": [],
        }
    return run(parsed, params=params, readings=readings, surcharge_result=surcharge_result)


def from_return_input(
    return_input: dict[str, Any],
    *,
    heads_override: dict[str, Any] | None = None,
    deductions_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 into a strict ICI 0.1 SINGLE document for LIABILITY_FY2526."""
    if not isinstance(return_input, dict):
        raise PackInputError("NOT_AN_OBJECT", "$", "return_input must be a JSON object")
    period_in = return_input.get("period", {})
    tp_in = return_input.get("taxpayer", {})
    dob = tp_in.get("dob", "1990-01-31")
    inc_fy = period_in.get("income_fy") or "2025-26"
    # Derive ICI age category from dob against period end
    year_end = int("20" + inc_fy.split("-")[1])
    byear, bmon, bday = (int(x) for x in dob.split("-"))
    attained = year_end - byear - (1 if (bmon, bday) > (4, 1) else 0)
    age_cat = "SUPER_SENIOR" if attained >= 80 else ("SENIOR" if attained >= 60 else "BELOW_60")

    sal_net = Decimal("0.00")
    for emp in return_input.get("salary_by_employer", []):
        sal_net += Decimal(emp.get("gross_salary_before_standard_deduction", "0.00"))
    hp_net = Decimal("0.00")
    for hp in return_input.get("house_properties", []):
        hp_net += Decimal(hp.get("net_income", "0.00"))
    os_in = return_input.get("other_sources", {})
    os_norm = sum(
        (
            Decimal(os_in.get(k, "0.00"))
            for k in ("interest_savings", "interest_deposits", "interest_refund", "dividends", "family_pension", "gifts_non_relative_total")
        ),
        Decimal("0.00"),
    )
    os_win = Decimal(os_in.get("winnings", "0.00"))
    os_special = [{"bucket": "WINNINGS_115BB", "amount": _impl._money(os_win)}] if os_win > 0 else []

    heads = copy.deepcopy(heads_override) if heads_override is not None else {
        "salary": {"net": _impl._money(sal_net)},
        "house_property": {"net": _impl._money(hp_net)},
        "business_profession": {"net": "0.00", "speculative_net": "0.00"},
        "capital_gains": {"normal_rate": "0.00", "special": []},
        "other_sources": {"normal_rate": _impl._money(os_norm), "special": os_special},
    }
    deductions = copy.deepcopy(deductions_override) if deductions_override is not None else {
        "chapter_via_allowed": "0.00",
        "by_section": {},
    }
    cr_in = return_input.get("credits", {})
    credits = {
        "tds": cr_in.get("tds", "0.00"),
        "tcs": cr_in.get("tcs", "0.00"),
        "advance_tax": cr_in.get("advance_tax", "0.00"),
        "self_assessment_tax": cr_in.get("self_assessment_tax", "0.00"),
    }
    regime = return_input.get("regime", "NEW")
    return {
        "ici_version": "0.1",
        "period": copy.deepcopy(period_in),
        "taxpayer": {
            "type": tp_in.get("type", "INDIVIDUAL"),
            "residency": tp_in.get("residency", "ROR"),
            "dob": dob,
            "age_category": age_cat,
        },
        "regime": regime if regime in ("NEW", "OLD") else "NEW",
        "heads": heads,
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": deductions,
        "exempt_income_for_rate": {"agricultural": return_input.get("agricultural_income", "0.00")},
        "credits": credits,
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """ICI 0.1 carries pre-tax heads; pass template_ici untouched or return liability summary fragment."""
    if template_ici is not None:
        return copy.deepcopy(template_ici)
    return {
        "pack_id": _impl.PACK_ID,
        "pack_version": _impl.PACK_VERSION,
        "status": result.get("status", "SCOPE_BLOCKED"),
        "claims": copy.deepcopy(result.get("claims", _claims_false())),
        "results": copy.deepcopy(result.get("results")),
    }
