"""BUSINESS_BP_FY2526: books-based PGBP adjustments & WDV block depreciation (stdlib only)."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any
PACK_ID = "BUSINESS_BP_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_M = re.compile(r"^-?(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_RATE = re.compile(r"^0\.[0-9]+\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED = frozenset({"period", "act", "net_profit_books", "turnover", "book_depreciation", "unpaid_43b_addback", "cash_payments_40a3", "wdv_blocks"})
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
    pdoc = json.loads(PARAMS_PATH.read_text(encoding="utf-8"), parse_float=Decimal) if params is None else params
    cap_40a3 = Decimal(str(pdoc["parameters"]["L_40A3_CASH_CAP"]["value"]))
    audit_thr = Decimal(str(pdoc["parameters"]["L_44AB_TURNOVER"]["value"]))
    try:
        np_books = _m(doc.get("net_profit_books", "0.00"))
        turnover = _m(doc.get("turnover", "0.00"))
        book_dep = _m(doc.get("book_depreciation", "0.00"))
        add_43b = _m(doc.get("unpaid_43b_addback", "0.00"))
        if turnover < ZERO or book_dep < ZERO or add_43b < ZERO: raise ValueError("neg")
        add_40a3 = ZERO
        for pay in (doc.get("cash_payments_40a3") or []):
            amt = _m(pay)
            if amt > cap_40a3: add_40a3 += amt
        it_dep = ZERO
        for b in (doc.get("wdv_blocks") or []):
            op = _m(b.get("opening_wdv", "0.00"))
            add_full = _m(b.get("additions_ge_180d", "0.00"))
            add_half = _m(b.get("additions_lt_180d", "0.00"))
            sales = _m(b.get("sales_proceeds", "0.00"))
            rt_s = str(b.get("rate", "0.00"))
            if not RE_RATE.match(rt_s): raise ValueError("rate")
            rt = Decimal(rt_s)
            base_full = max(ZERO, op + add_full - sales)
            rem_sale = max(ZERO, sales - (op + add_full))
            base_half = max(ZERO, add_half - rem_sale)
            it_dep += _q(base_full * rt) + _q(base_half * rt / Decimal("2"))
    except (ValueError, InvalidOperation, TypeError):
        return _blk("INVALID_FIELD", "bad PGBP input")
    taxable_bp = _q(np_books + book_dep + add_43b + add_40a3 - it_dep)
    audit_req = turnover > audit_thr
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED", "results": {"taxable_business_income": f"{taxable_bp:.2f}", "it_depreciation": f"{it_dep:.2f}", "disallow_40a3": f"{add_40a3:.2f}", "addback_43b": f"{add_43b:.2f}", "tax_audit_44ab_required": audit_req}, "errors": [], "warnings": [{"code": "CA_AUDIT_44AB_REQUIRED", "severity": "WARNING", "message": "s.44AB audit threshold exceeded."}] if audit_req else [], "claims": dict(CLAIMS_FALSE)}
def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)
