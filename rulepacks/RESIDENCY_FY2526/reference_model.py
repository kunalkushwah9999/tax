"""RESIDENCY_FY2526: Deterministic s.6 individual residential status pack (stdlib only).

Status: DRAFT_UNAPPROVED. Not CA reviewed, not filing ready.
Evaluates ROR, RNOR, NON_RESIDENT, and s.6(1A) deemed resident (-> RNOR).
Missing decisive facts emit SCOPE_BLOCKED / NEEDS_INFO, never a silent guess.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from typing import Any

PACK_ID = "RESIDENCY_FY2526"
PACK_VERSION = "0.1.0"
PACK_DIR = Path(__file__).resolve().parent
PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")

CLAIMS_FALSE = {
    "approved": False,
    "ca_reviewed": False,
    "filing_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "production_ready": False,
    "public_release_authorized": False,
}

ALLOWED_KEYS = frozenset({
    "period",
    "act",
    "days_in_india_fy",
    "days_in_india_prev_4y",
    "days_in_india_prev_7y",
    "nr_years_in_prev_10",
    "is_indian_citizen",
    "is_pio",
    "leaving_for_employment_abroad",
    "is_visiting_india",
    "indian_income_non_foreign",
    "liable_to_tax_abroad",
})


class ResidencyError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_params(path: Path = PARAMS_PATH) -> dict[str, Any]:
    def _reject_float(tok: str) -> Any:
        raise ResidencyError("FLOAT_REJECTED", f"Float token {tok!r} rejected in params")

    return json.loads(path.read_text(encoding="utf-8"), parse_float=_reject_float)


def _p(params: dict[str, Any], pid: str) -> Any:
    return params["parameters"][pid]["value"]


def _blocked(code: str, message: str, missing_facts: list[str] | None = None) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "errors": [{"code": code, "message": message}],
        "missing_facts": list(missing_facts or []),
        "warnings": [],
        "claims": dict(CLAIMS_FALSE),
    }


def _int_field(doc: dict[str, Any], key: str, max_val: int) -> int | None:
    if key not in doc or doc[key] is None:
        return None
    val = doc[key]
    if isinstance(val, bool) or not isinstance(val, int) or val < 0 or val > max_val:
        raise ResidencyError("INVALID_INT_FIELD", f"{key} must be int in 0..{max_val}")
    return val


def _bool_field(doc: dict[str, Any], key: str, default: bool | None = None) -> bool | None:
    if key not in doc or doc[key] is None:
        return default
    val = doc[key]
    if not isinstance(val, bool):
        raise ResidencyError("INVALID_BOOL_FIELD", f"{key} must be boolean")
    return val


def _money_field(doc: dict[str, Any], key: str) -> Decimal | None:
    if key not in doc or doc[key] is None:
        return None
    raw = doc[key]
    if not isinstance(raw, str) or not RE_MONEY.match(raw):
        raise ResidencyError("INVALID_MONEY_FIELD", f"{key} must be 2dp decimal string")
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise ResidencyError("INVALID_MONEY_FIELD", f"{key} invalid decimal") from exc


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _blocked("INVALID_INPUT", "Input must be a JSON object.")
    unknown = sorted(set(doc.keys()) - ALLOWED_KEYS)
    if unknown:
        return _blocked("UNKNOWN_FIELD", f"Unknown keys rejected: {unknown}")
    if doc.get("period") != "FY2025-26" or doc.get("act") != "ITA_1961":
        return _blocked("UNSUPPORTED_PERIOD", "Only FY2025-26 / ITA_1961 supported.")

    pdoc = load_params() if params is None else params
    d182 = int(_p(pdoc, "L_BASIC_DAYS_182"))
    d60 = int(_p(pdoc, "L_BASIC_DAYS_60"))
    d120 = int(_p(pdoc, "L_BASIC_DAYS_120"))
    d365 = int(_p(pdoc, "L_PRIOR_4Y_DAYS"))
    inc_thr = Decimal(str(_p(pdoc, "L_NON_FOREIGN_INCOME_THRESHOLD")))
    rnor_nr = int(_p(pdoc, "L_RNOR_MIN_NR_YEARS_OF_10"))
    rnor_7y = int(_p(pdoc, "L_RNOR_MAX_7Y_DAYS"))
    max_fy = int(_p(pdoc, "E_MAX_DAYS_FY"))
    max_4y = int(_p(pdoc, "E_MAX_DAYS_4Y"))
    max_7y = int(_p(pdoc, "E_MAX_DAYS_7Y"))

    try:
        days_fy = _int_field(doc, "days_in_india_fy", max_fy)
        days_4y = _int_field(doc, "days_in_india_prev_4y", max_4y)
        days_7y = _int_field(doc, "days_in_india_prev_7y", max_7y)
        nr_10 = _int_field(doc, "nr_years_in_prev_10", 10)
        is_citizen = _bool_field(doc, "is_indian_citizen")
        is_pio = _bool_field(doc, "is_pio", False)
        leaving = _bool_field(doc, "leaving_for_employment_abroad", False)
        visiting = _bool_field(doc, "is_visiting_india", False)
        liable_abroad = _bool_field(doc, "liable_to_tax_abroad")
        ind_inc = _money_field(doc, "indian_income_non_foreign")
    except ResidencyError as exc:
        return _blocked(exc.code, exc.message)

    if days_fy is None:
        return _blocked("NEEDS_INFO_STAY_DAYS", "days_in_india_fy is required.", ["days_in_india_fy"])
    if is_citizen is None:
        return _blocked("NEEDS_INFO_CITIZENSHIP", "is_indian_citizen is required.", ["is_indian_citizen"])

    # R-RES-01: Basic 182-day test s.6(1)(a)
    special_visit = bool(visiting and (is_citizen or is_pio))
    special_leave = bool(leaving and is_citizen)
    res_by_182 = days_fy >= d182
    res_by_60 = False
    res_by_120 = False
    deemed_6_1a = False
    rule_id = "R-RES-NR"

    if res_by_182:
        rule_id = "R-RES-6-1A-182"
    elif special_leave:
        # s.6(1)(c) Expl. 1(a): citizen leaving for employment abroad gets 182-day threshold
        rule_id = "R-RES-NR-LEAVE"
    elif special_visit:
        if ind_inc is None:
            return _blocked("NEEDS_INFO_INDIAN_INCOME", "indian_income_non_foreign required for visiting citizen/PIO.", ["indian_income_non_foreign"])
        if ind_inc > inc_thr:
            if days_4y is None:
                return _blocked("NEEDS_INFO_PREV_4Y_DAYS", "days_in_india_prev_4y required for 120-day rule.", ["days_in_india_prev_4y"])
            if days_fy >= d120 and days_4y >= d365:
                res_by_120 = True
                rule_id = "R-RES-6-1C-120"
    else:
        if days_fy >= d60:
            if days_4y is None:
                return _blocked("NEEDS_INFO_PREV_4Y_DAYS", "days_in_india_prev_4y required for 60+365 rule.", ["days_in_india_prev_4y"])
            if days_4y >= d365:
                res_by_60 = True
                rule_id = "R-RES-6-1C-60"

    # R-RES-02: Deemed resident s.6(1A) -> always RNOR if otherwise NR
    if not (res_by_182 or res_by_60 or res_by_120) and is_citizen:
        if ind_inc is not None and ind_inc > inc_thr:
            if liable_abroad is None:
                return _blocked("NEEDS_INFO_TAX_LIABILITY_ABROAD", "liable_to_tax_abroad is required for s.6(1A) deemed resident check.", ["liable_to_tax_abroad"])
            if liable_abroad is False:
                deemed_6_1a = True
                rule_id = "R-RES-DEEMED-6-1A"

    # Determine ROR vs RNOR vs NON_RESIDENT
    if deemed_6_1a or res_by_120:
        status = "RNOR"
    elif res_by_182 or res_by_60:
        if nr_10 is None or days_7y is None:
            missing = []
            if nr_10 is None:
                missing.append("nr_years_in_prev_10")
            if days_7y is None:
                missing.append("days_in_india_prev_7y")
            return _blocked("NEEDS_INFO_RNOR_HISTORY", "Prior 10-year NR count and 7-year stay days required for ROR vs RNOR.", missing)
        if nr_10 >= rnor_nr or days_7y <= rnor_7y:
            status = "RNOR"
            rule_id = "R-RES-RNOR-6-6A"
        else:
            status = "ROR"
            rule_id = "R-RES-ROR"
    else:
        status = "NON_RESIDENT"

    scope_map = {
        "ROR": {"indian_income_taxable": True, "foreign_income_taxable": True, "rebate_87a_eligible": True},
        "RNOR": {"indian_income_taxable": True, "foreign_income_taxable": False, "rebate_87a_eligible": True},
        "NON_RESIDENT": {"indian_income_taxable": True, "foreign_income_taxable": False, "rebate_87a_eligible": False},
    }

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "residency": status,
            "rule_id": rule_id,
            "deemed_resident_6_1a": deemed_6_1a,
            "resident_by_120_day": res_by_120,
            "scope_of_income": scope_map[status],
        },
        "errors": [],
        "warnings": [{"code": "SECONDARY_RNOR_CHECK", "severity": "INFO", "message": "s.6(6) RNOR history rules pending primary Act review."}] if status in ("ROR", "RNOR") and not (deemed_6_1a or res_by_120) else [],
        "claims": dict(CLAIMS_FALSE),
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    return compute(doc, params=params)


def from_return_input(return_input: dict[str, Any], stay_facts: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(return_input, dict) or stay_facts is None:
        return _blocked("NEEDS_INFO_STAY_FACTS", "stay_facts required for residency evaluation.", ["stay_facts"])
    out = dict(stay_facts)
    out.setdefault("period", "FY2025-26")
    out.setdefault("act", "ITA_1961")
    return compute(out)


def to_ici_part(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise ResidencyError("RESULT_NOT_CALCULATED", "Cannot emit ICI fragment from non-calculated residency result.")
    return {"taxpayer": {"residency": result["results"]["residency"]}}
