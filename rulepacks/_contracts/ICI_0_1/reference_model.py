"""ICI 0.1 reference model - validator for the Income Components Interface.

Pack ICI_0_1 (kind SPEC), owner DEV-04, TaxDesk Sprint 1, milestone M1.
Status DRAFT_UNAPPROVED. Nothing in this file is approved, verified or filing-ready.

Rule ids (full text in SPEC.md): R-ICI-01 .. R-ICI-12.
Standard library only; no network; no I/O inside validate() or compute().
The enumerations and the few legal parameters are read ONCE, at import time, from
ici.schema.json in this same folder (key x-parameters), so no legal constant is
hard-coded in this file.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

PACK_ID = "ICI_0_1"
PACK_VERSION = "0.1.0"

_SCHEMA_FILE = Path(__file__).resolve().parent / "ici.schema.json"


def _read_parameters() -> dict[str, Any]:
    """Read x-parameters from the schema file that sits in this pack folder."""
    with _SCHEMA_FILE.open("r", encoding="utf-8") as handle:
        schema = json.load(handle)
    return {name: entry["value"] for name, entry in schema["x-parameters"].items()}


_PARAMS = _read_parameters()
ICI_VERSION: str = _PARAMS["ici_version"]
ACTS: tuple[str, ...] = tuple(_PARAMS["acts"])
TAXPAYER_TYPES: tuple[str, ...] = tuple(_PARAMS["taxpayer_types"])
RESIDENCIES: tuple[str, ...] = tuple(_PARAMS["residencies"])
AGE_CATEGORIES: tuple[str, ...] = tuple(_PARAMS["age_categories"])
REGIMES: tuple[str, ...] = tuple(_PARAMS["regimes"])
SIGNED_FIELDS: frozenset[str] = frozenset(_PARAMS["signed_money_fields"])
BUCKETS: dict[str, tuple[str, ...]] = {
    "capital_gains": tuple(_PARAMS["special_buckets_capital_gains"]),
    "other_sources": tuple(_PARAMS["special_buckets_other_sources"]),
}
NEW_REGIME_ALLOWED_SECTIONS: frozenset[str] = frozenset(_PARAMS["new_regime_allowed_sections"])
_SENIOR_AGE: int = _PARAMS["age_threshold_senior"]
_SUPER_SENIOR_AGE: int = _PARAMS["age_threshold_super_senior"]
_PRECEDING_DAY: bool = _PARAMS["age_attained_on_preceding_day"]
_EARLIEST_DOB = date.fromisoformat(_PARAMS["earliest_plausible_dob"])

_MONEY_RE = re.compile(_PARAMS["money_pattern"])
_SETOFF_KEY_RE = re.compile(_PARAMS["set_off_key_pattern"])
_SECTION_KEY_RE = re.compile(_PARAMS["section_key_pattern"])
_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_SPAN_RE = re.compile(r"^([0-9]{4})-([0-9]{2})$")

_SINGLE_KEYS = ("ici_version", "period", "taxpayer", "regime", "heads", "set_off", "deductions", "exempt_income_for_rate", "credits")
_DUAL_KEYS = ("ici_version", "period", "taxpayer", "by_regime", "credits")
_BLOCK_KEYS = ("heads", "set_off", "deductions", "exempt_income_for_rate")
_HEAD_KEYS = ("salary", "house_property", "business_profession", "capital_gains", "other_sources")
_CREDIT_KEYS = ("tds", "tcs", "advance_tax", "self_assessment_tax")


class PackInputError(ValueError):
    """Input that is not an ICI candidate at all (R-ICI-03). Carries code and field."""

    def __init__(self, code: str, field: str, message: str) -> None:
        super().__init__(f"{code} at {field}: {message}")
        self.code = code
        self.field = field


Finding = dict[str, str]


def _add(out: list[Finding], code: str, field: str, message: str, rule: str, severity: str = "ERROR") -> None:
    out.append({"code": code, "severity": severity, "field": field, "rule_id": rule, "message": message})


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _keys(obj: Any, required: tuple[str, ...], path: str, rule: str, out: list[Finding], extra_ok: tuple[str, ...] = ()) -> bool:
    """R-ICI-03: the object must have exactly the required keys. Returns False if it is not an object."""
    if not isinstance(obj, dict):
        _add(out, "WRONG_TYPE", path or "$", "expected a JSON object", rule)
        return False
    for key in required:
        if key not in obj:
            _add(out, "MISSING_KEY", _join(path, key), f"missing key '{key}'", rule)
    for key in sorted(obj):
        if key not in required and key not in extra_ok:
            _add(out, "UNKNOWN_KEY", _join(path, key), f"unknown key '{key}'", rule)
    return True


def is_money(value: Any) -> bool:
    """R-ICI-04: True only for a JSON string with exactly two decimals (no float, no '-0.00')."""
    if isinstance(value, bool) or not isinstance(value, str):
        return False
    return _MONEY_RE.fullmatch(value) is not None and value != "-0.00"


def _money(value: Any, path: str, out: list[Finding], signed: bool = False, rule: str = "R-ICI-04") -> Decimal | None:
    """R-ICI-04 format and R-ICI-05 sign policy. Returns the Decimal if the value is usable."""
    if not is_money(value):
        _add(out, "BAD_MONEY", path, "money must be a JSON string with exactly two decimals (for example \"125000.00\")", rule)
        return None
    amount = Decimal(value)
    if amount < 0 and not signed:
        _add(out, "NEGATIVE_NOT_ALLOWED", path, "a negative amount is not allowed in this field", "R-ICI-05")
        return None
    return amount


def _money_object(node: Any, keys: tuple[str, ...], path: str, rule: str, out: list[Finding]) -> None:
    if not _keys(node, keys, path, rule, out):
        return
    for key in keys:
        if key in node:
            _money(node[key], _join(path, key), out, rule=rule)


def _span_start(value: Any) -> int | None:
    """Start year of a 'YYYY-YY' span, or None when malformed or not consecutive (R-ICI-06)."""
    if not isinstance(value, str):
        return None
    match = _SPAN_RE.fullmatch(value)
    if match is None:
        return None
    start = int(match.group(1))
    if int(match.group(2)) != (start + 1) % 100 or not 1900 <= start <= 2200:
        return None
    return start


def _add_years(day: date, years: int) -> date:
    """Same calendar day `years` later; 29 February in a non-leap year becomes 1 March."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return date(day.year + years, 3, 1)


def attained_on(dob: date, years: int) -> date:
    """Date on which a person born on `dob` attains `years` of age (R-ICI-07)."""
    anniversary = _add_years(dob, years)
    if _PRECEDING_DAY:
        return anniversary - timedelta(days=1)
    return anniversary


def age_category_for(dob: date, period_end: date) -> str:
    """Age category at any time up to `period_end` (R-ICI-07)."""
    if attained_on(dob, _SUPER_SENIOR_AGE) <= period_end:
        return "SUPER_SENIOR"
    if attained_on(dob, _SENIOR_AGE) <= period_end:
        return "SENIOR"
    return "BELOW_60"


def _check_period(period: Any, out: list[Finding]) -> date | None:
    """R-ICI-06: period shape per Act. Returns the last day of the period when derivable."""
    if not _keys(period, ("act", "income_fy", "assessment_year", "tax_year"), "period", "R-ICI-06", out):
        return None
    act = period.get("act")
    if act not in ACTS:
        _add(out, "BAD_ENUM", "period.act", f"act must be one of {list(ACTS)}", "R-ICI-06")
        return None
    if act == "ITA_1961":
        fy_start = _span_start(period.get("income_fy"))
        ay_start = _span_start(period.get("assessment_year"))
        if "income_fy" in period and fy_start is None:
            _add(out, "BAD_PERIOD", "period.income_fy", "income_fy must look like 2025-26", "R-ICI-06")
        if "assessment_year" in period and ay_start is None:
            _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must look like 2026-27", "R-ICI-06")
        if fy_start is not None and ay_start is not None and ay_start != fy_start + 1:
            _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must start one year after income_fy", "R-ICI-06")
        if period.get("tax_year") is not None:
            _add(out, "BAD_PERIOD", "period.tax_year", "tax_year must be null under ITA_1961", "R-ICI-06")
        start = fy_start
    else:
        start = _span_start(period.get("tax_year"))
        if "tax_year" in period and start is None:
            _add(out, "BAD_PERIOD", "period.tax_year", "tax_year must look like 2026-27 under ITA_2025", "R-ICI-06")
        for key in ("income_fy", "assessment_year"):
            if period.get(key) is not None:
                _add(out, "BAD_PERIOD", _join("period", key), f"{key} must be null under ITA_2025", "R-ICI-06")
    return date(start + 1, 3, 31) if start is not None else None


def _check_taxpayer(taxpayer: Any, period_end: date | None, out: list[Finding]) -> str | None:
    """R-ICI-07: taxpayer fields and age category. Returns the derived category if any."""
    if not _keys(taxpayer, ("type", "residency", "dob", "age_category"), "taxpayer", "R-ICI-07", out):
        return None
    for key, allowed in (("type", TAXPAYER_TYPES), ("residency", RESIDENCIES), ("age_category", AGE_CATEGORIES)):
        if key in taxpayer and taxpayer[key] not in allowed:
            _add(out, "BAD_ENUM", _join("taxpayer", key), f"{key} must be one of {list(allowed)}", "R-ICI-07")
    dob_text = taxpayer.get("dob")
    dob: date | None = None
    if "dob" in taxpayer:
        if isinstance(dob_text, str) and _DATE_RE.fullmatch(dob_text):
            try:
                dob = date.fromisoformat(dob_text)
            except ValueError:
                dob = None
        if dob is None:
            _add(out, "BAD_DATE", "taxpayer.dob", "dob must be a real date written YYYY-MM-DD", "R-ICI-07")
    if dob is None:
        return None
    if dob < _EARLIEST_DOB:
        _add(out, "DOB_IMPLAUSIBLE", "taxpayer.dob", "dob is earlier than the sanity bound", "R-ICI-07", "WARNING")
    if period_end is None or dob > period_end:
        if period_end is not None:
            _add(out, "DOB_AFTER_PERIOD_END", "taxpayer.dob", f"dob is after the last day of the period ({period_end.isoformat()})", "R-ICI-07")
        return None
    expected = age_category_for(dob, period_end)
    if taxpayer.get("age_category") in AGE_CATEGORIES and taxpayer["age_category"] != expected:
        _add(out, "AGE_CATEGORY_MISMATCH", "taxpayer.age_category", f"age_category should be {expected} for this dob and period", "R-ICI-07")
    return expected


def _check_special(node: dict[str, Any], head: str, node_path: str, out: list[Finding]) -> None:
    """R-ICI-08: special-rate buckets of one head."""
    path = _join(node_path, "special")
    items = node["special"]
    if not isinstance(items, list):
        _add(out, "WRONG_TYPE", path, "special must be a list", "R-ICI-08")
        return
    seen: set[str] = set()
    duplicate_reported = False
    for index, item in enumerate(items):
        item_path = f"{path}[{index}]"
        if not _keys(item, ("bucket", "amount"), item_path, "R-ICI-03", out):
            continue
        if "bucket" in item:
            bucket = item["bucket"]
            if not isinstance(bucket, str) or bucket not in BUCKETS[head]:
                _add(out, "BAD_BUCKET", _join(item_path, "bucket"), f"bucket must be one of {list(BUCKETS[head])} for {head}", "R-ICI-08")
            elif bucket in seen:
                if not duplicate_reported:
                    _add(out, "DUPLICATE_BUCKET", path, "a bucket may appear only once; sum the amounts first", "R-ICI-08")
                    duplicate_reported = True
            else:
                seen.add(bucket)
        if "amount" in item:
            _money(item["amount"], _join(item_path, "amount"), out)


def _check_heads(heads: Any, base: str, out: list[Finding]) -> list[str]:
    """R-ICI-03/04/05/08: income heads. Returns the paths of negative signed fields."""
    negatives: list[str] = []
    path = _join(base, "heads")
    if not _keys(heads, _HEAD_KEYS, path, "R-ICI-03", out):
        return negatives
    plan = (("salary", ("net",)), ("house_property", ("net",)), ("business_profession", ("net", "speculative_net")))
    for head, fields in plan:
        if head not in heads:
            continue
        node_path = _join(path, head)
        if not _keys(heads[head], fields, node_path, "R-ICI-03", out):
            continue
        for field in fields:
            if field not in heads[head]:
                continue
            field_path = _join(node_path, field)
            amount = _money(heads[head][field], field_path, out, signed=f"heads.{head}.{field}" in SIGNED_FIELDS)
            if amount is not None and amount < 0:
                negatives.append(field_path)
    for head in ("capital_gains", "other_sources"):
        if head not in heads:
            continue
        node_path = _join(path, head)
        if not _keys(heads[head], ("normal_rate", "special"), node_path, "R-ICI-03", out):
            continue
        if "normal_rate" in heads[head]:
            _money(heads[head]["normal_rate"], _join(node_path, "normal_rate"), out)
        if "special" in heads[head]:
            _check_special(heads[head], head, node_path, out)
    return negatives


def _check_set_off(set_off: Any, base: str, negatives: list[str], out: list[Finding]) -> None:
    """R-ICI-09: set-off record and its consistency with negative heads."""
    path = _join(base, "set_off")
    if not _keys(set_off, ("applied", "carry_forward_out"), path, "R-ICI-03", out):
        return
    applied_count = 0
    for name in ("applied", "carry_forward_out"):
        if name not in set_off:
            continue
        node_path = _join(path, name)
        if not isinstance(set_off[name], dict):
            _add(out, "WRONG_TYPE", node_path, "expected a JSON object", "R-ICI-09")
            continue
        for key in sorted(set_off[name]):
            key_path = _join(node_path, key)
            if not _SETOFF_KEY_RE.fullmatch(key):
                _add(out, "BAD_KEY_NAME", key_path, "set-off keys are UPPER_SNAKE", "R-ICI-09")
            _money(set_off[name][key], key_path, out, rule="R-ICI-09")
        if name == "applied":
            applied_count = len(set_off[name])
    if negatives and applied_count > 0:
        _add(out, "SET_OFF_AMBIGUOUS", _join(path, "applied"), "a head is negative although set-off is recorded as applied", "R-ICI-09")
    elif negatives:
        for negative_path in negatives:
            _add(out, "SET_OFF_PENDING", negative_path, "loss before inter-head set-off; consumers without set-off logic must return SCOPE_BLOCKED", "R-ICI-09", "WARNING")


def _check_deductions(deductions: Any, base: str, regime: str, out: list[Finding]) -> None:
    """R-ICI-10: Chapter VI-A deductions."""
    path = _join(base, "deductions")
    if not _keys(deductions, ("chapter_via_allowed", "by_section"), path, "R-ICI-03", out):
        return
    total = None
    if "chapter_via_allowed" in deductions:
        total = _money(deductions["chapter_via_allowed"], _join(path, "chapter_via_allowed"), out, rule="R-ICI-10")
    sections_ok = "by_section" in deductions
    sections_sum = Decimal("0.00")
    if "by_section" in deductions:
        section_path = _join(path, "by_section")
        if not isinstance(deductions["by_section"], dict):
            _add(out, "WRONG_TYPE", section_path, "expected a JSON object", "R-ICI-10")
            sections_ok = False
        else:
            for key in sorted(deductions["by_section"]):
                key_path = _join(section_path, key)
                if not _SECTION_KEY_RE.fullmatch(key):
                    _add(out, "BAD_KEY_NAME", key_path, "section keys look like 80C or 80CCD_1B", "R-ICI-10")
                amount = _money(deductions["by_section"][key], key_path, out, rule="R-ICI-10")
                if amount is None:
                    sections_ok = False
                    continue
                sections_sum += amount
                if regime == "NEW" and amount != 0 and key not in NEW_REGIME_ALLOWED_SECTIONS:
                    _add(out, "NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST", key_path, "non-zero amount under the new regime for a section outside the allowed list (warning only)", "R-ICI-10", "WARNING")
    if total is not None and sections_ok:
        total_path = _join(path, "chapter_via_allowed")
        if total > sections_sum:
            _add(out, "CHAPTER_VIA_EXCEEDS_SECTIONS", total_path, "chapter_via_allowed exceeds the sum of by_section", "R-ICI-10")
        elif total < sections_sum:
            _add(out, "CHAPTER_VIA_BELOW_SECTIONS", total_path, "chapter_via_allowed is below the sum of by_section (an overall limit applied?)", "R-ICI-10", "WARNING")


def _check_block(block: dict[str, Any], base: str, regime: str, out: list[Finding]) -> None:
    """Checks the four regime-specific parts of a single document or of one by_regime block."""
    negatives: list[str] = []
    if "heads" in block:
        negatives = _check_heads(block["heads"], base, out)
    if "set_off" in block:
        _check_set_off(block["set_off"], base, negatives, out)
    if "deductions" in block:
        _check_deductions(block["deductions"], base, regime, out)
    if "exempt_income_for_rate" in block:
        _money_object(block["exempt_income_for_rate"], ("agricultural",), _join(base, "exempt_income_for_rate"), "R-ICI-11", out)


def _analyse(doc: dict[str, Any]) -> tuple[list[Finding], dict[str, Any]]:
    out: list[Finding] = []
    derived: dict[str, Any] = {"document_kind": None, "period_end": None, "expected_age_category": None}
    has_single = "regime" in doc
    has_dual = "by_regime" in doc
    extra_ok: tuple[str, ...] = ()
    if has_single and has_dual:
        _add(out, "REGIME_CONFLICT", "regime", "give either 'regime' (single document) or 'by_regime' (dual document), not both", "R-ICI-02")
        kind, required, extra_ok = "SINGLE", _SINGLE_KEYS, ("by_regime",)
    elif has_single:
        kind, required = "SINGLE", _SINGLE_KEYS
    elif has_dual:
        kind, required = "DUAL", _DUAL_KEYS
    else:
        _add(out, "MISSING_KEY", "regime", "neither 'regime' nor 'by_regime' is present", "R-ICI-02")
        kind, required = None, tuple(key for key in _SINGLE_KEYS if key != "regime")
    derived["document_kind"] = kind
    _keys(doc, required, "", "R-ICI-03", out, extra_ok)
    if "ici_version" in doc and doc["ici_version"] != ICI_VERSION:
        _add(out, "BAD_VERSION", "ici_version", f"this validator accepts only ici_version '{ICI_VERSION}'", "R-ICI-01")
    period_end = _check_period(doc["period"], out) if "period" in doc else None
    derived["period_end"] = period_end.isoformat() if period_end is not None else None
    if "taxpayer" in doc:
        derived["expected_age_category"] = _check_taxpayer(doc["taxpayer"], period_end, out)
    if kind == "SINGLE":
        if "regime" in doc and doc["regime"] not in REGIMES:
            _add(out, "BAD_ENUM", "regime", f"regime must be one of {list(REGIMES)} (use a dual document for both)", "R-ICI-02")
        _check_block(doc, "", doc.get("regime", ""), out)
    elif kind == "DUAL":
        by_regime = doc["by_regime"]
        if _keys(by_regime, REGIMES, "by_regime", "R-ICI-12", out):
            for regime in REGIMES:
                if regime not in by_regime:
                    continue
                base = _join("by_regime", regime)
                if _keys(by_regime[regime], _BLOCK_KEYS, base, "R-ICI-12", out):
                    _check_block(by_regime[regime], base, regime, out)
    if "credits" in doc:
        _money_object(doc["credits"], _CREDIT_KEYS, "credits", "R-ICI-11", out)
    out.sort(key=lambda f: (f["field"], f["code"], f["severity"], f["message"]))
    return out, derived


def validate(doc: Any) -> list[Finding]:
    """Return all findings (ERROR and WARNING) for an ICI candidate. Pure; never raises on content."""
    if not isinstance(doc, dict):
        return [{"code": "NOT_AN_OBJECT", "severity": "ERROR", "field": "$", "rule_id": "R-ICI-03", "message": "an ICI document must be a JSON object"}]
    return _analyse(doc)[0]


def compute(case: dict[str, Any]) -> dict[str, Any]:
    """Envelope (STANDARDS section 4) for the validation of one ICI document. Pure and deterministic."""
    if not isinstance(case, dict):
        raise PackInputError("NOT_AN_OBJECT", "$", "an ICI document must be a JSON object")
    findings, derived = _analyse(case)
    errors = [f for f in findings if f["severity"] == "ERROR"]
    warnings = [f for f in findings if f["severity"] == "WARNING"]
    workings = [
        {"step": "V-01", "rule_id": "R-ICI-01", "text": "Contract version read from the document", "values": {"ici_version": str(case.get("ici_version"))}},
        {"step": "V-02", "rule_id": "R-ICI-02", "text": "Document kind detected", "values": {"document_kind": str(derived["document_kind"])}},
        {"step": "V-03", "rule_id": "R-ICI-06", "text": "Last day of the period derived", "values": {"period_end": str(derived["period_end"])}},
        {"step": "V-04", "rule_id": "R-ICI-07", "text": "Age category derived from dob and the last day of the period", "values": {"expected_age_category": str(derived["expected_age_category"])}},
        {"step": "V-05", "rule_id": "R-ICI-03", "text": "Findings counted", "values": {"errors": str(len(errors)), "warnings": str(len(warnings))}},
    ]
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "valid": not errors,
            "document_kind": derived["document_kind"],
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "derived": {"period_end": derived["period_end"], "expected_age_category": derived["expected_age_category"]},
        },
        "workings": workings,
        "warnings": [{"code": f["code"], "text": f"{f['field']}: {f['message']}"} for f in warnings],
        "scope_blocked": None,
    }
