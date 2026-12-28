"""AGRI_FY2526: Agricultural income partial-integration rate calculator (stdlib only)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "AGRI_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_MONEY = re.compile(r"^-?(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED_KEYS = frozenset({"period", "act", "regime", "age_category", "non_agri_income", "net_agri_income"})


class AgriError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_params(path: Path = PARAMS_PATH) -> dict[str, Any]:
    def _rej(tok: str) -> Any:
        raise AgriError("FLOAT_REJECTED", f"Float token {tok!r}")

    return json.loads(path.read_text(encoding="utf-8"), parse_float=_rej)


def _q(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def _fmt(v: Decimal) -> str:
    return f"{_q(v):.2f}"


def _p(params: dict[str, Any], pid: str) -> Any:
    return params["parameters"][pid]["value"]


def _m(doc: dict[str, Any], key: str) -> Decimal:
    raw = doc.get(key)
    if not isinstance(raw, str) or not RE_MONEY.match(raw):
        raise AgriError("INVALID_MONEY", f"{key} must be 2dp decimal string")
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise AgriError("INVALID_MONEY", f"{key} invalid decimal") from exc


def _slab_new(inc: Decimal, bands: list[dict[str, Any]]) -> Decimal:
    tax = ZERO
    prev = ZERO
    for b in bands:
        up = None if b["upper"] is None else Decimal(str(b["upper"]))
        rt = Decimal(str(b["rate"]))
        if inc <= prev:
            break
        hi = inc if up is None else min(inc, up)
        tax += (hi - prev) * rt
        if up is None:
            break
        prev = up
    return _q(tax)


def _slab_old(inc: Decimal, bel: Decimal, spec: dict[str, Any]) -> Decimal:
    mid_up = Decimal(str(spec["MID_UPPER"]))
    high_up = Decimal(str(spec["HIGH_UPPER"]))
    tax = ZERO
    if inc > bel and mid_up > bel:
        tax += (min(inc, mid_up) - bel) * Decimal(str(spec["MID_RATE"]))
    if inc > mid_up:
        tax += (min(inc, high_up) - mid_up) * Decimal(str(spec["HIGH_RATE"]))
    if inc > high_up:
        tax += (inc - high_up) * Decimal(str(spec["TOP_RATE"]))
    return _q(tax)


def _blocked(code: str, message: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": code, "message": message}], "warnings": [], "claims": dict(CLAIMS_FALSE)}


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _blocked("INVALID_INPUT", "Input must be object.")
    unknown = sorted(set(doc.keys()) - ALLOWED_KEYS)
    if unknown:
        return _blocked("UNKNOWN_FIELD", f"Unknown keys rejected: {unknown}")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blocked("UNSUPPORTED_PERIOD", "Only FY2025-26 / ITA_1961 supported.")
    regime = str(doc.get("regime") or "NEW").upper()
    if regime not in ("NEW", "OLD"):
        return _blocked("INVALID_REGIME", "regime must be NEW or OLD.")
    age = str(doc.get("age_category") or "BELOW_60").upper()
    if age not in ("BELOW_60", "SENIOR", "SUPER_SENIOR"):
        return _blocked("INVALID_AGE_CATEGORY", "Invalid age_category.")
    try:
        non_agri = _m(doc, "non_agri_income")
        agri = _m(doc, "net_agri_income")
    except AgriError as exc:
        return _blocked(exc.code, exc.message)
    if non_agri < ZERO:
        return _blocked("INVALID_MONEY", "non_agri_income cannot be negative.")

    pdoc = load_params() if params is None else params
    trigger = Decimal(str(_p(pdoc, "L_AGRI_TRIGGER")))
    bel = Decimal(str(_p(pdoc, "L_BASIC_EXEMPTION_NEW"))) if regime == "NEW" else Decimal(str(_p(pdoc, "L_BASIC_EXEMPTION_OLD")[age]))
    eff_agri = max(ZERO, agri)  # Farming loss is ignored for partial integration (never reduces non-agri tax).
    applies = (eff_agri > trigger) and (non_agri > bel)

    def _tax(x: Decimal) -> Decimal:
        return _slab_new(x, _p(pdoc, "L_SLABS_NEW")) if regime == "NEW" else _slab_old(x, bel, _p(pdoc, "L_SLABS_OLD"))

    base_tax = _tax(non_agri)
    if applies:
        step1 = _tax(non_agri + eff_agri)
        step2 = _tax(bel + eff_agri)
        step3 = max(ZERO, step1 - step2)
    else:
        step1 = base_tax
        step2 = ZERO
        step3 = base_tax

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime": regime,
            "age_category": age,
            "basic_exemption": _fmt(bel),
            "integration_applied": applies,
            "step1_tax_on_combined": _fmt(step1),
            "step2_tax_on_bel_plus_agri": _fmt(step2),
            "step3_slab_tax": _fmt(step3),
            "incremental_tax_from_agri": _fmt(max(ZERO, step3 - base_tax)),
        },
        "errors": [],
        "warnings": [{"code": "AGRI_FARM_LOSS_IGNORED", "severity": "INFO", "message": "Negative agricultural income treated as 0.00 for rate integration."}] if agri < ZERO else [],
        "claims": dict(CLAIMS_FALSE),
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)


def from_return_input(return_input: dict[str, Any], non_agri_income: str = "0.00") -> dict[str, Any]:
    if not isinstance(return_input, dict):
        return _blocked("INVALID_INPUT", "return_input must be object.")
    agri = ((return_input.get("exempt_income_for_rate") or {}).get("agricultural")) or "0.00"
    reg = "NEW" if str(return_input.get("regime") or "NEW").upper() == "BOTH" else str(return_input.get("regime") or "NEW").upper()
    return compute({"period": "FY2025-26", "act": "ITA_1961", "regime": reg, "non_agri_income": non_agri_income, "net_agri_income": str(agri)})


def to_ici_part(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise AgriError("RESULT_NOT_CALCULATED", "Cannot emit ICI fragment.")
    return {"exempt_income_for_rate": {"integration_applied": result["results"]["integration_applied"], "slab_tax_with_integration": result["results"]["step3_slab_tax"]}}
