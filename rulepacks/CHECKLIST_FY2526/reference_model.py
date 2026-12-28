"""CHECKLIST_FY2526: Deterministic return readiness checklist (stdlib only)."""
from __future__ import annotations
from typing import Any
PACK_ID = "CHECKLIST_FY2526"
PACK_VERSION = "0.1.0"
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
FLAG_DOCS = {"salary": ["FORM16"], "capital_gains": ["BROKER_PNL"], "house_property": ["HOME_LOAN_CERT"], "ded_80c": ["PROOF_80C"], "interest": ["INTEREST_CERT"]}
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or set(doc.keys()) - {"period", "act", "flags", "received_docs"}:
        return _blk("INVALID_INPUT", "bad keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blk("UNSUPPORTED_PERIOD", "period")
    flags = doc.get("flags", {})
    raw_rec = doc.get("received_docs", [])
    if not isinstance(flags, dict) or not isinstance(raw_rec, list):
        return _blk("INVALID_TYPE", "flags dict and received_docs list")
    rec = set(raw_rec)
    needed = {"AIS", "FORM26AS"}
    for fl, docs in FLAG_DOCS.items():
        if flags.get(fl): needed.update(docs)
    ordered = sorted(needed)
    missing = [x for x in ordered if x not in rec]
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"required_docs": ordered, "missing_docs": missing, "received_count": len(ordered) - len(missing), "total_count": len(ordered)}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
