"""RECON_AIS_FY2526: AIS/26AS vs return reconciliation (stdlib only, never auto-corrects)."""
from __future__ import annotations
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any
PACK_ID = "RECON_AIS_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
RE_M = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
def _m(v: Any) -> Decimal:
    if not isinstance(v, str) or not RE_M.match(v): raise ValueError("money")
    return Decimal(v)
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or set(doc.keys()) - {"period", "act", "ais_entries", "return_entries"}:
        return _blk("INVALID_INPUT", "bad keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blk("UNSUPPORTED_PERIOD", "period")
    pdoc = json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if params is None else params
    tol = Decimal(str(pdoc["parameters"]["P_TOLERANCE"]["value"]))
    ais_l = doc.get("ais_entries"); ret_l = doc.get("return_entries")
    if not isinstance(ais_l, list) or not isinstance(ret_l, list): return _blk("INVALID_TYPE", "lists required")
    try:
        a_map = {str(x["key"]): _m(x["amount"]) for x in ais_l}
        r_map = {str(x["key"]): _m(x["amount"]) for x in ret_l}
    except (KeyError, TypeError, ValueError):
        return _blk("INVALID_ENTRY", "bad entry")
    mismatches = []
    for k in sorted(set(a_map) | set(r_map)):
        av = a_map.get(k); rv = r_map.get(k)
        if av is not None and rv is None:
            mismatches.append({"key": k, "class": "MISSING_IN_RETURN", "ais": f"{av:.2f}", "return": None})
        elif av is None and rv is not None:
            mismatches.append({"key": k, "class": "MISSING_IN_AIS", "ais": None, "return": f"{rv:.2f}"})
        elif abs(av - rv) > tol:
            mismatches.append({"key": k, "class": "AMOUNT_DIFFERS", "ais": f"{av:.2f}", "return": f"{rv:.2f}", "delta": f"{av - rv:.2f}"})
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"auto_corrected": False, "mismatch_count": len(mismatches), "mismatches": mismatches}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
