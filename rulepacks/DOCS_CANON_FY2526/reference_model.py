"""DOCS_CANON_FY2526: Canonical document list & status validator (stdlib only)."""
from __future__ import annotations
from typing import Any
PACK_ID = "DOCS_CANON_FY2526"
PACK_VERSION = "0.1.0"
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
VALID_STATUSES = frozenset({"MISSING", "RECEIVED", "CHECKED", "MISMATCH", "WAIVED_BY_USER"})
CATALOGUE = {
    "FORM16": {"required_fields": ["gross_salary", "tds"], "proves": "salary"},
    "FORM16A": {"required_fields": ["deductor_tan", "tds"], "proves": "other_tds"},
    "AIS": {"required_fields": ["fy", "entries"], "proves": "ais_recon"},
    "FORM26AS": {"required_fields": ["fy", "tds_total"], "proves": "tds_credits"},
    "INTEREST_CERT": {"required_fields": ["bank_name", "interest_amount"], "proves": "interest"},
    "RENT_RECEIPT": {"required_fields": ["landlord_name", "rent_paid"], "proves": "hra"},
    "PROOF_80C": {"required_fields": ["instrument", "amount"], "proves": "ded_80c"},
    "BROKER_PNL": {"required_fields": ["broker", "rows"], "proves": "capital_gains"},
    "HOME_LOAN_CERT": {"required_fields": ["lender", "interest_paid"], "proves": "house_property"},
    "ESOP_STATEMENT": {"required_fields": ["grant_date", "fmv_inr"], "proves": "esop"},
    "DONATION_80G": {"required_fields": ["donee_pan", "amount"], "proves": "ded_80g"},
}
def _blk(c: str, msg: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": c, "message": msg}], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or set(doc.keys()) - {"period", "act", "doc_type", "doc_status"}:
        return _blk("INVALID_INPUT", "bad input/keys")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blk("UNSUPPORTED_PERIOD", "period")
    dt = str(doc.get("doc_type") or "").upper()
    st = str(doc.get("doc_status") or "MISSING").upper()
    if dt not in CATALOGUE: return _blk("UNKNOWN_DOC_TYPE", f"Unknown doc_type {dt}")
    if st not in VALID_STATUSES: return _blk("INVALID_DOC_STATUS", f"Bad status {st}")
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"doc_type": dt, "doc_status": st, "required_fields": list(CATALOGUE[dt]["required_fields"]), "proves": CATALOGUE[dt]["proves"]}, "errors": [], "warnings": [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
