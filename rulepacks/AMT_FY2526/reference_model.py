"""AMT_FY2526: ss.115JC-115JF Alternate Minimum Tax pack (stdlib only)."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any
PACK_ID = "AMT_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_M = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED = frozenset({"period", "act", "regime", "adjusted_total_income", "regular_tax", "has_qualifying_deductions", "bf_amt_credit"})
def _q(v: Decimal) -> Decimal: return v.quantize(CENT, rounding=ROUND_HALF_UP)
def _m(v: Any) -> Decimal:
    if not isinstance(v, str) or not RE_M.match(v): raise ValueError("money")
    return Decimal(v)
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict): return _blk("INVALID_INPUT", "object required")
    if set(doc.keys()) - ALLOWED: return _blk("UNKNOWN_FIELD", "unknown keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961": return _blk("UNSUPPORTED_PERIOD", "period")
    regime = str(doc.get("regime") or "OLD").upper()
    if regime not in ("NEW", "OLD"): return _blk("INVALID_REGIME", "regime")
    has_q = doc.get("has_qualifying_deductions", False)
    if not isinstance(has_q, bool): return _blk("INVALID_BOOL", "bool")
    pdoc = json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if params is None else params
    rate = Decimal(str(pdoc["parameters"]["L_AMT_RATE"]["value"]))
    thr = Decimal(str(pdoc["parameters"]["L_AMT_THRESHOLD"]["value"]))
    try:
        ati = _m(doc.get("adjusted_total_income", "0.00"))
        reg = _m(doc.get("regular_tax", "0.00"))
        bf_cr = _m(doc.get("bf_amt_credit", "0.00"))
    except (ValueError, InvalidOperation):
        return _blk("INVALID_MONEY", "bad money")
    applicable = (regime == "OLD") and has_q and (ati > thr)
    amt_tax = _q(ati * rate) if applicable else ZERO
    credit_created = max(ZERO, amt_tax - reg) if applicable else ZERO
    credit_used = min(bf_cr, max(ZERO, reg - amt_tax)) if (regime == "OLD" and reg > amt_tax) else ZERO
    final_tax = max(reg, amt_tax) - credit_used if applicable else max(ZERO, reg - credit_used)
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"amt_applicable": applicable, "amt_tax": f"{amt_tax:.2f}", "final_tax_before_cess": f"{final_tax:.2f}", "credit_created": f"{credit_created:.2f}", "credit_used": f"{credit_used:.2f}"}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
