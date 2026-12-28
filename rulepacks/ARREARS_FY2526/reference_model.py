"""ARREARS_FY2526: s.89 / Rule 21A salary arrears relief calculator (stdlib only)."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import re
from typing import Any

PACK_ID = "ARREARS_FY2526"
PACK_VERSION = "0.1.0"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED = frozenset({"period", "act", "current_tax_with_arrears", "current_tax_without_arrears", "prior_years", "form10e_filed"})

class Err(Exception):
    def __init__(self, code: str, msg: str) -> None:
        super().__init__(msg); self.code = code; self.msg = msg

def _m(v: Any, name: str) -> Decimal:
    if not isinstance(v, str) or not RE_MONEY.match(v):
        raise Err("INVALID_MONEY", f"{name} must be 2dp decimal string")
    try:
        return Decimal(v)
    except InvalidOperation as exc:
        raise Err("INVALID_MONEY", name) from exc

def _blocked(code: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": code, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}

def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _blocked("INVALID_INPUT", "Input must be object.")
    if set(doc.keys()) - ALLOWED:
        return _blocked("UNKNOWN_FIELD", "Unknown keys rejected.")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blocked("UNSUPPORTED_PERIOD", "Only FY2025-26 / ITA_1961 supported.")
    f10e = doc.get("form10e_filed")
    if not isinstance(f10e, bool):
        return _blocked("NEEDS_INFO_FORM10E", "form10e_filed boolean required.")
    pys = doc.get("prior_years")
    if not isinstance(pys, list):
        return _blocked("NEEDS_INFO_PRIOR_YEARS", "prior_years list required.")
    try:
        cur_w = _m(doc.get("current_tax_with_arrears", "0.00"), "current_tax_with_arrears")
        cur_wo = _m(doc.get("current_tax_without_arrears", "0.00"), "current_tax_without_arrears")
        if cur_w < cur_wo:
            raise Err("INVALID_TAX_PAIR", "with_arrears tax cannot be less than without_arrears")
        cur_diff = cur_w - cur_wo
        prior_diff = ZERO
        for i, row in enumerate(pys):
            if not isinstance(row, dict) or set(row.keys()) - {"fy", "tax_with_share", "tax_without_share", "params_verified"}:
                raise Err("INVALID_PRIOR_YEAR", f"prior_years[{i}] invalid")
            if not row.get("params_verified", False):
                raise Err("PRIOR_YEAR_PARAMS_UNVERIFIED", f"Prior year {row.get('fy')} tax figures must be explicitly verified.")
            tw = _m(row.get("tax_with_share"), f"prior_years[{i}].tax_with_share")
            two = _m(row.get("tax_without_share"), f"prior_years[{i}].tax_without_share")
            if tw < two:
                raise Err("INVALID_TAX_PAIR", f"prior_years[{i}] tax_with_share < tax_without_share")
            prior_diff += (tw - two)
    except Err as exc:
        return _blocked(exc.code, exc.msg)
    relief = max(ZERO, cur_diff - prior_diff) if f10e else ZERO
    warns = [{"code": "FORM10E_REQUIRED", "severity": "WARNING", "message": "Form 10E not filed; relief set to 0.00."}] if (not f10e and cur_diff > prior_diff) else []
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"current_year_diff": f"{cur_diff:.2f}", "prior_years_diff": f"{prior_diff:.2f}", "relief_89": f"{relief:.2f}", "form10e_filed": f10e}, "errors": [], "warnings": warns, "claims": dict(CLAIMS_FALSE)}

def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
