"""NOTICE_FY2526: Structured tax notice triage — always EXPERT_REVIEW (stdlib only)."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from typing import Any
PACK_ID = "NOTICE_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
TYPES = {"143(1)", "139(9)", "142(1)", "148", "148A", "156"}
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or set(doc.keys()) - {"period", "act", "section", "as_of_date", "response_due_date"}:
        return _blk("INVALID_INPUT", "bad keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blk("UNSUPPORTED_PERIOD", "period")
    sec = str(doc.get("section") or "")
    if sec not in TYPES: return _blk("UNKNOWN_NOTICE_SECTION", sec)
    try:
        as_of = date.fromisoformat(str(doc["as_of_date"]))
        due = date.fromisoformat(str(doc["response_due_date"]))
    except (KeyError, ValueError):
        return _blk("INVALID_DATE", "ISO date required")
    pdoc = json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if params is None else params
    urg_days = int(pdoc["parameters"]["P_URGENT_DAYS"]["value"])
    days_left = (due - as_of).days
    urgency = "OVERDUE" if days_left < 0 else ("URGENT" if days_left <= urg_days else "STANDARD")
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"section": sec, "days_left": days_left, "urgency": urgency, "route": "EXPERT_REVIEW", "is_legal_representation": False}, "errors": [], "warnings": [{"code": "ALWAYS_EXPERT_REVIEW", "severity": "WARNING", "message": "Draft triage only; consult a practicing CA or tax advocate."}], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
