"""FOREIGN_FY2526: Rule 128 FTC cap, Form 67 & Schedule FA disclosure pack (stdlib only)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "FOREIGN_FY2526"
PACK_VERSION = "0.1.0"
PARAMS_PATH = Path(__file__).resolve().parent / "params" / "FY2025-26.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
CLAIMS_FALSE = {"approved": False, "ca_reviewed": False, "filing_ready": False, "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "production_ready": False, "public_release_authorized": False}
ALLOWED_KEYS = frozenset({"period", "act", "residency", "indian_total_income", "indian_total_tax", "foreign_entries", "form67_filed", "has_foreign_assets"})


class ForeignError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _q(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def _fmt(v: Decimal) -> str:
    return f"{_q(v):.2f}"


def _m(val: Any, name: str) -> Decimal:
    if not isinstance(val, str) or not RE_MONEY.match(val):
        raise ForeignError("INVALID_MONEY", f"{name} must be 2dp decimal string")
    try:
        return Decimal(val)
    except InvalidOperation as exc:
        raise ForeignError("INVALID_MONEY", f"{name} invalid decimal") from exc


def _blocked(code: str, message: str) -> dict[str, Any]:
    return {"pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "SCOPE_BLOCKED", "results": None, "errors": [{"code": code, "message": message}], "warnings": [], "claims": dict(CLAIMS_FALSE)}


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _blocked("INVALID_INPUT", "Input must be a JSON object.")
    unknown = sorted(set(doc.keys()) - ALLOWED_KEYS)
    if unknown:
        return _blocked("UNKNOWN_FIELD", f"Unknown keys rejected: {unknown}")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blocked("UNSUPPORTED_PERIOD", "Only FY2025-26 / ITA_1961 supported.")

    residency = str(doc.get("residency") or "ROR").upper()
    if residency not in ("ROR", "RNOR", "NON_RESIDENT"):
        return _blocked("INVALID_RESIDENCY", "residency must be ROR, RNOR, or NON_RESIDENT")

    entries = doc.get("foreign_entries")
    if not isinstance(entries, list):
        return _blocked("NEEDS_INFO_FOREIGN_ENTRIES", "foreign_entries list required.")
    form67 = doc.get("form67_filed")
    if entries and form67 is None:
        return _blocked("NEEDS_INFO_FORM67", "form67_filed must be explicitly true or false when claiming FTC.")
    if form67 is not None and not isinstance(form67, bool):
        return _blocked("INVALID_BOOL", "form67_filed must be boolean.")
    has_fa = doc.get("has_foreign_assets", bool(entries))
    if not isinstance(has_fa, bool):
        return _blocked("INVALID_BOOL", "has_foreign_assets must be boolean.")

    try:
        total_inc = _m(doc.get("indian_total_income", "0.00"), "indian_total_income")
        total_tax = _m(doc.get("indian_total_tax", "0.00"), "indian_total_tax")
        total_for_inc = ZERO
        total_for_tax = ZERO
        total_ftc = ZERO
        per_entry = []
        for idx, item in enumerate(entries):
            if not isinstance(item, dict):
                raise ForeignError("INVALID_ENTRY", f"foreign_entries[{idx}] must be object")
            if set(item.keys()) - {"country", "income_type", "income_inr", "foreign_tax_inr", "treaty_section"}:
                raise ForeignError("UNKNOWN_ENTRY_FIELD", f"Unknown field in foreign_entries[{idx}]")
            country = str(item.get("country") or "").upper()
            if not country:
                raise ForeignError("MISSING_COUNTRY", f"foreign_entries[{idx}].country required")
            inc = _m(item.get("income_inr", "0.00"), f"foreign_entries[{idx}].income_inr")
            ftax = _m(item.get("foreign_tax_inr", "0.00"), f"foreign_entries[{idx}].foreign_tax_inr")
            sec = str(item.get("treaty_section") or "90")
            if sec not in ("90", "90A", "91"):
                raise ForeignError("INVALID_TREATY_SECTION", f"treaty_section must be 90, 90A, or 91")
            total_for_inc += inc
            total_for_tax += ftax
            if residency != "ROR" or not form67 or total_inc <= ZERO or total_tax <= ZERO or inc <= ZERO:
                allowed = ZERO
                ind_attr = ZERO
            else:
                ind_attr = _q(total_tax * inc / total_inc)
                allowed = min(ftax, ind_attr)
            total_ftc += allowed
            per_entry.append({"country": country, "treaty_section": sec, "income_inr": _fmt(inc), "foreign_tax_inr": _fmt(ftax), "indian_tax_attributable": _fmt(ind_attr), "ftc_allowed": _fmt(allowed)})
    except ForeignError as exc:
        return _blocked(exc.code, exc.message)

    warnings = []
    if entries and form67 is False:
        warnings.append({"code": "FORM67_NOT_FILED_FTC_DENIED", "severity": "WARNING", "message": "FTC set to 0.00 because Form 67 is not filed (Rule 128(9))."})
    if entries and residency != "ROR":
        warnings.append({"code": "NON_ROR_NO_FTC", "severity": "INFO", "message": "FTC u/s 90/91 is restricted to ROR taxpayers."})
    if has_fa and residency == "ROR":
        warnings.append({"code": "SCHEDULE_FA_REQUIRED", "severity": "WARNING", "message": "Schedule FA disclosure required for foreign assets held by ROR."})

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "residency": residency,
            "total_foreign_income_inr": _fmt(total_for_inc),
            "total_foreign_tax_inr": _fmt(total_for_tax),
            "ftc_allowed_total": _fmt(total_ftc),
            "schedule_fa_required": bool(has_fa and residency == "ROR"),
            "form67_required": bool(entries and residency == "ROR"),
            "entries": per_entry,
        },
        "errors": [],
        "warnings": warnings,
        "claims": dict(CLAIMS_FALSE),
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)


def from_return_input(return_input: dict[str, Any], foreign_ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(return_input, dict) or foreign_ctx is None:
        return _blocked("NEEDS_INFO_FOREIGN_FACTS", "foreign_ctx required.")
    out = dict(foreign_ctx)
    out.setdefault("period", "FY2025-26")
    out.setdefault("act", "ITA_1961")
    out.setdefault("residency", (return_input.get("taxpayer") or {}).get("residency", "ROR"))
    return compute(out)


def to_ici_part(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise ForeignError("RESULT_NOT_CALCULATED", "Cannot emit ICI fragment from non-calculated FOREIGN result.")
    return {"credits": {"foreign_tax_credit": result["results"]["ftc_allowed_total"]}}
