"""CLUBBING_FY2526: ss.60-64 clubbing & s.10(32) minor-child exemption (stdlib only)."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from typing import Any
PACK_ID = "CLUBBING_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED = frozenset({"period", "act", "regime", "minor_children", "spouse_transferred_income", "revoked_transfer_income"})
def _m(v: Any) -> Decimal:
    if not isinstance(v, str) or not RE_MONEY.match(v): raise ValueError("money")
    return Decimal(v)
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict): return _blk("INVALID_INPUT", "object required")
    if set(doc.keys()) - ALLOWED: return _blk("UNKNOWN_FIELD", "unknown keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961": return _blk("UNSUPPORTED_PERIOD", "period")
    regime = str(doc.get("regime") or "NEW").upper()
    if regime not in ("NEW", "OLD"): return _blk("INVALID_REGIME", "regime")
    pdoc = json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if params is None else params
    ex_cap = Decimal(str(pdoc["parameters"]["L_S10_32_PER_CHILD"]["value"]))
    kids = doc.get("minor_children", [])
    if not isinstance(kids, list): return _blk("INVALID_MINOR_LIST", "list")
    try:
        spouse = _m(doc.get("spouse_transferred_income", "0.00"))
        revoked = _m(doc.get("revoked_transfer_income", "0.00"))
        minor_clubbed = ZERO
        minor_exempt = ZERO
        for k in kids:
            if not isinstance(k, dict): raise ValueError("kid")
            inc = _m(k.get("income", "0.00"))
            if k.get("is_disabled_80u") or k.get("earned_by_own_skill"):
                continue
            ex = min(inc, ex_cap) if regime == "OLD" else ZERO
            minor_exempt += ex
            minor_clubbed += (inc - ex)
    except (ValueError, InvalidOperation):
        return _blk("INVALID_MONEY", "bad money/item")
    total = minor_clubbed + spouse + revoked
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"minor_clubbed_net": f"{minor_clubbed:.2f}", "minor_exemption_10_32": f"{minor_exempt:.2f}", "spouse_clubbed": f"{spouse:.2f}", "revoked_clubbed": f"{revoked:.2f}", "total_clubbed_addition": f"{total:.2f}"}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
