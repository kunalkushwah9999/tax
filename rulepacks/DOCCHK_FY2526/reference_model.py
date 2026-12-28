"""DOCCHK_FY2526: Extracted-facts validator against DOCS_CANON (stdlib only)."""
from __future__ import annotations
from typing import Any
PACK_ID = "DOCCHK_FY2526"
PACK_VERSION = "0.1.0"
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
REQ_FIELDS = {"FORM16": ("gross_salary", "tds"), "FORM26AS": ("fy", "tds_total"), "INTEREST_CERT": ("bank_name", "interest_amount"), "PROOF_80C": ("instrument", "amount")}
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or set(doc.keys()) - {"period", "act", "doc_type", "extracted_facts", "human_confirmed"}:
        return _blk("INVALID_INPUT", "bad keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blk("UNSUPPORTED_PERIOD", "period")
    dt = str(doc.get("doc_type") or "").upper()
    if dt not in REQ_FIELDS: return _blk("UNKNOWN_DOC_TYPE", dt)
    facts = doc.get("extracted_facts")
    if not isinstance(facts, dict): return _blk("MISSING_FACTS", "extracted_facts dict required")
    missing = [f for f in REQ_FIELDS[dt] if facts.get(f) in (None, "")]
    confirmed = bool(doc.get("human_confirmed", False))
    verdict = "READY_FOR_REVIEW" if (not missing and confirmed) else ("NEEDS_CONFIRMATION" if not missing else "MISSING_FIELDS")
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"doc_type": dt, "verdict": verdict, "missing_fields": missing, "human_confirmed": confirmed}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
