"""RETURN_INPUT_V1 contract validator, envelope wrapper, and golden-case converter.

Standard library only; no hardcoded legal/policy limits (loaded once from
return_input.schema.json); deterministic and side-effect free.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from typing import Any, Mapping

PACK_ID = "RETURN_INPUT_V1"
PACK_VERSION = "1.0.0"

_SCHEMA_PATH = Path(__file__).resolve().parent / "return_input.schema.json"
_UTF8_BOM = "\ufeff"


class _ParsedFloat(str):
    """Marker type returned by strict JSON parsing when a JSON number has a decimal or exponent."""


def _load_params() -> dict[str, Any]:
    with _SCHEMA_PATH.open("r", encoding="utf-8") as handle:
        schema = json.load(handle, parse_float=Decimal)
    return {k: v["value"] for k, v in schema["x-parameters"].items()}


_PARAMS = _load_params()
VERSION: str = _PARAMS["return_input_version"]
ACTS: tuple[str, ...] = tuple(_PARAMS["acts"])
TAXPAYER_TYPES: tuple[str, ...] = tuple(_PARAMS["taxpayer_types"])
RESIDENCIES: tuple[str, ...] = tuple(_PARAMS["residencies"])
REGIMES: tuple[str, ...] = tuple(_PARAMS["regimes"])
FACT_STATES: tuple[str, ...] = tuple(_PARAMS["fact_status_values"])
RETURN_TYPES: tuple[str, ...] = tuple(_PARAMS["return_types"])
EMPLOYER_TYPES: tuple[str, ...] = tuple(_PARAMS["employer_types"])
HP_TYPES: tuple[str, ...] = tuple(_PARAMS["house_property_types"])
LOAN_PURPOSES: tuple[str, ...] = tuple(_PARAMS["loan_purposes"])
AGE_SENIOR: int = int(_PARAMS["age_threshold_senior"])
AGE_SUPER_SENIOR: int = int(_PARAMS["age_threshold_super_senior"])
PRECEDING_DAY: bool = bool(_PARAMS["age_attained_on_preceding_day"])
EARLIEST_DOB = date.fromisoformat(_PARAMS["earliest_plausible_dob"])
FY_END_MONTH: int = int(_PARAMS["fy_end_month"])
FY_END_DAY: int = int(_PARAMS["fy_end_day"])
OWNERSHIP_MAX = Decimal(_PARAMS["ownership_percent_max"])
VACANCY_MAX: int = int(_PARAMS["vacancy_months_max"])
MAX_BYTES: int = int(_PARAMS["max_input_bytes"])
MAX_DEPTH: int = int(_PARAMS["max_json_depth"])
MAX_NODES: int = int(_PARAMS["max_nodes"])
MAX_LIST: int = int(_PARAMS["max_list_items"])
SCREENING_FLAGS: tuple[str, ...] = tuple(_PARAMS["screening_flags"])
FACT_BLOCKS: tuple[str, ...] = tuple(_PARAMS["fact_status_blocks"])

_MONEY_RE = re.compile(_PARAMS["money_pattern"])
_SIGNED_MONEY_RE = re.compile(_PARAMS["signed_money_pattern"])
_SECTION_RE = re.compile(_PARAMS["section_key_pattern"])
_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_SPAN_RE = re.compile(r"^([0-9]{4})-([0-9]{2})$")
_PCT_RE = re.compile(r"^[0-9]+(\.[0-9]+)?$")

_TOP_REQUIRED = (
    "return_input_version",
    "period",
    "taxpayer",
    "regime",
    "filing",
    "salary_by_employer",
    "interest",
    "house_properties",
    "other_sources",
    "deductions",
    "exempt_income_for_rate",
    "credits",
    "fact_status",
    "completeness",
    "screening",
)
_TOP_OPTIONAL = ("unmodelled_income",)
_SAL_REQ = ("id", "gross_salary_before_standard_deduction")
_SAL_OPT = (
    "employer_type",
    "basic_plus_da",
    "hra_received",
    "rent_paid",
    "metro_city",
    "professional_tax",
    "lta_claimed",
    "other_exemptions",
    "employer_nps_80ccd2",
)
_HP_REQ = (
    "property_id",
    "type",
    "ownership_share_percent",
    "rent_received_or_receivable",
    "municipal_value",
    "fair_rent",
    "standard_rent",
    "vacancy_months",
    "municipal_taxes_paid",
    "unrealised_rent",
    "arrears_received",
    "interest_paid_current_year",
    "pre_construction_interest_total",
    "construction_year_end",
)
_HP_OPT = (
    "loan_purpose",
    "capital_borrowed_fy",
    "lender_certificate_available",
    "unrealised_rent_conditions_met",
    "municipal_taxes_due_unpaid",
)
_OS_REQ = (
    "interest_savings",
    "interest_deposits",
    "interest_refund",
    "dividends",
    "family_pension",
    "gifts_non_relative_total",
    "winnings",
)
_OS_OPT = ("dividend_interest_expense", "has_unmodelled_receipts")

_FINDING_ORDER = ("field", "code", "severity", "message")
Finding = dict[str, str]


class PackInputError(ValueError):
    """Malformed envelope/JSON/non-object container error carrying structured code and field."""

    def __init__(self, code: str, field: str, message: str = "") -> None:
        super().__init__(f"{code} at {field}: {message}")
        self.code = code
        self.field = field


def _add(out: list[Finding], code: str, field: str, message: str, rule: str, severity: str = "ERROR") -> None:
    out.append({"code": code, "severity": severity, "field": field, "rule_id": rule, "message": message})


def _join(base: str, part: str) -> str:
    return f"{base}.{part}" if base else part


def _check_graph_bounds(obj: Any) -> None:
    """Iterative cycle, depth, and node-count guard for untrusted Python inputs."""
    nodes = 0
    stack: list[tuple[Any, int, frozenset[int]]] = [(obj, 0, frozenset())]
    while stack:
        node, depth, ancestors = stack.pop()
        nodes += 1
        if nodes > MAX_NODES:
            raise PackInputError("INPUT_TOO_DEEP", "$", "node count limit exceeded")
        if depth > MAX_DEPTH:
            raise PackInputError("INPUT_TOO_DEEP", "$", "nesting depth limit exceeded")
        if isinstance(node, (dict, list)):
            nid = id(node)
            if nid in ancestors:
                raise PackInputError("CYCLIC_INPUT", "$", "cyclic object reference")
            next_anc = ancestors | {nid}
            values = node.values() if isinstance(node, dict) else node
            for child in values:
                stack.append((child, depth + 1, next_anc))


def parse_strict_json(raw: str | bytes) -> Any:
    """Parse JSON bytes or text strictly: checks size, UTF-8, no BOM, no duplicates, no NaN/Inf."""
    if isinstance(raw, bytes):
        if len(raw) > MAX_BYTES:
            raise PackInputError("INPUT_TOO_LARGE", "$", "input exceeds max bytes")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PackInputError("INVALID_ENCODING", "$", str(exc)) from exc
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > MAX_BYTES:
            raise PackInputError("INPUT_TOO_LARGE", "$", "input exceeds max bytes")
        text = raw
    else:
        raise PackInputError("WRONG_TYPE", "$", "expected JSON string or UTF-8 bytes")

    if text.startswith(_UTF8_BOM):
        raise PackInputError("INVALID_ENCODING", "$", "UTF-8 BOM is not permitted")

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        seen: set[str] = set()
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in seen:
                raise PackInputError("DUPLICATE_KEY", k, f"duplicate key '{k}'")
            seen.add(k)
            out[k] = v
        return out

    def const_fn(name: str) -> Any:
        raise PackInputError("JSON_NONFINITE", "$", f"non-finite JSON constant '{name}'")

    def float_fn(raw_tok: str) -> _ParsedFloat:
        return _ParsedFloat(raw_tok)

    try:
        doc = json.loads(text, object_pairs_hook=hook, parse_constant=const_fn, parse_float=float_fn)
    except PackInputError:
        raise
    except (ValueError, RecursionError, MemoryError) as exc:
        raise PackInputError("INVALID_JSON", "$", str(exc)) from exc
    _check_graph_bounds(doc)
    return doc


def _keys(obj: Any, required: tuple[str, ...], path: str, out: list[Finding], optional: tuple[str, ...] = ()) -> bool:
    if not isinstance(obj, dict):
        _add(out, "WRONG_TYPE", path or "$", "expected a JSON object", "R-RI-02")
        return False
    for key in required:
        if key not in obj:
            _add(out, "MISSING_KEY", _join(path, key), f"missing required key '{key}'", "R-RI-02")
    allowed = set(required) | set(optional)
    for key in sorted(obj):
        if key not in allowed:
            _add(out, "UNKNOWN_KEY", _join(path, key), f"unknown key '{key}'", "R-RI-02")
    return True


def is_money(value: Any) -> bool:
    """True only for strict ASCII two-decimal non-negative rupee strings."""
    return type(value) is str and value.isascii() and _MONEY_RE.fullmatch(value) is not None


def _check_money(
    value: Any,
    field: str,
    out: list[Finding],
    *,
    allow_null: bool = False,
    confirmed_label: str = "",
) -> Decimal | None:
    if value is None:
        if allow_null:
            return None
        _add(
            out,
            "UNKNOWN_VALUE_WITH_CONFIRMED_STATUS",
            field,
            f"null not allowed when {confirmed_label or 'fact_status'} is CONFIRMED",
            "R-RI-04",
        )
        return None
    if isinstance(value, _ParsedFloat) or not isinstance(value, str):
        _add(out, "BAD_MONEY", field, "money must be a string with two decimals, not a JSON number/bool", "R-RI-03")
        return None
    if value.startswith("-"):
        if _SIGNED_MONEY_RE.fullmatch(value) and value != "-0.00":
            _add(out, "NEGATIVE_NOT_ALLOWED", field, "negative money not allowed in return input", "R-RI-03")
        else:
            _add(out, "BAD_MONEY", field, "invalid money string", "R-RI-03")
        return None
    if not _MONEY_RE.fullmatch(value):
        _add(out, "BAD_MONEY", field, "expected two-decimal string like '0.00'", "R-RI-03")
        return None
    return Decimal(value)


def _check_date(value: Any, field: str, rule: str, out: list[Finding]) -> date | None:
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        _add(out, "BAD_DATE", field, "expected YYYY-MM-DD string", rule)
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        _add(out, "BAD_DATE", field, "invalid calendar date", rule)
        return None


def _check_span(value: Any, field: str, rule: str, out: list[Finding]) -> int | None:
    if not isinstance(value, str):
        _add(out, "BAD_FY", field, "expected YYYY-YY period span", rule)
        return None
    m = _SPAN_RE.fullmatch(value)
    if m is None:
        _add(out, "BAD_FY", field, "expected YYYY-YY period span", rule)
        return None
    y1 = int(m.group(1))
    y2 = int(m.group(2))
    if y2 != (y1 + 1) % 100:
        _add(out, "BAD_FY", field, "second year must follow first year consecutively", rule)
        return None
    return y1


def _validate_period(period: Any, out: list[Finding]) -> date | None:
    if not _keys(period, ("act", "income_fy", "assessment_year", "tax_year"), "period", out):
        return None
    act = period.get("act")
    if act not in ACTS:
        _add(out, "BAD_ENUM", "period.act", f"act must be one of {ACTS}", "R-RI-05")
        return None
    fy = period.get("income_fy")
    ay = period.get("assessment_year")
    ty = period.get("tax_year")
    if act == "ITA_1961":
        if ty is not None:
            _add(out, "BAD_PERIOD", "period.tax_year", "tax_year must be null under ITA_1961", "R-RI-05")
        fy_yr = _check_span(fy, "period.income_fy", "R-RI-05", out)
        ay_yr = _check_span(ay, "period.assessment_year", "R-RI-05", out)
        if fy_yr is not None and ay_yr is not None:
            if ay_yr != fy_yr + 1:
                _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must follow income_fy", "R-RI-05")
            return date(ay_yr, FY_END_MONTH, FY_END_DAY)
    else:
        if fy is not None:
            _add(out, "BAD_PERIOD", "period.income_fy", "income_fy must be null under ITA_2025", "R-RI-05")
        if ay is not None:
            _add(out, "BAD_PERIOD", "period.assessment_year", "assessment_year must be null under ITA_2025", "R-RI-05")
        ty_yr = _check_span(ty, "period.tax_year", "R-RI-05", out)
        if ty_yr is not None:
            return date(ty_yr + 1, FY_END_MONTH, FY_END_DAY)
    return None


def _derive_age_category(dob: date, period_end: date) -> str:
    age = period_end.year - dob.year
    try:
        birthday = dob.replace(year=period_end.year)
    except ValueError:
        birthday = date(period_end.year, 2, 28)
    threshold_day = birthday - timedelta(days=1) if PRECEDING_DAY else birthday
    if period_end < threshold_day:
        age -= 1
    if age >= AGE_SUPER_SENIOR:
        return "SUPER_SENIOR"
    if age >= AGE_SENIOR:
        return "SENIOR"
    return "BELOW_60"


def _validate_taxpayer(taxpayer: Any, period_end: date | None, out: list[Finding]) -> str | None:
    if not _keys(taxpayer, ("type", "residency", "dob"), "taxpayer", out):
        return None
    if taxpayer.get("type") not in TAXPAYER_TYPES:
        _add(out, "BAD_ENUM", "taxpayer.type", f"must be one of {TAXPAYER_TYPES}", "R-RI-02")
    res = taxpayer.get("residency")
    if res not in RESIDENCIES:
        _add(out, "BAD_ENUM", "taxpayer.residency", f"must be one of {RESIDENCIES}", "R-RI-02")
    elif res == "RNOR":
        _add(out, "RNOR_OUTSIDE_STARTER_SCOPE", "taxpayer.residency", "RNOR is outside Stage A scope", "R-RI-13", severity="WARNING")
    elif res == "NON_RESIDENT":
        _add(out, "NON_RESIDENT_OUTSIDE_STARTER_SCOPE", "taxpayer.residency", "NON_RESIDENT is outside Stage A scope", "R-RI-13", severity="WARNING")
    dob = _check_date(taxpayer.get("dob"), "taxpayer.dob", "R-RI-06", out)
    if dob is not None and period_end is not None:
        if dob > period_end:
            _add(out, "DOB_AFTER_PERIOD_END", "taxpayer.dob", "dob cannot be after period end", "R-RI-06")
        else:
            if dob < EARLIEST_DOB:
                _add(out, "DOB_IMPLAUSIBLE", "taxpayer.dob", "dob before earliest plausible date", "R-RI-06", severity="WARNING")
            return _derive_age_category(dob, period_end)
    return None


def _validate_filing(filing: Any, out: list[Finding]) -> None:
    if not _keys(filing, ("return_type", "filing_date", "due_date"), "filing", out):
        return
    rtype = filing.get("return_type")
    if rtype not in RETURN_TYPES:
        _add(out, "BAD_ENUM", "filing.return_type", f"must be one of {RETURN_TYPES}", "R-RI-12")
    fdate = None
    if filing.get("filing_date") is not None:
        fdate = _check_date(filing.get("filing_date"), "filing.filing_date", "R-RI-12", out)
    ddate = None
    if filing.get("due_date") is not None:
        ddate = _check_date(filing.get("due_date"), "filing.due_date", "R-RI-12", out)
    if rtype == "BELATED":
        _add(out, "BELATED_REGIME_CHOICE_NEEDS_CA", "filing.return_type", "Belated return: never recommend regime savings without CA confirmation (R16)", "R-RI-12", severity="WARNING")
    elif rtype == "UNKNOWN":
        _add(out, "INCOMPLETE_FACTS", "filing.return_type", "Filing return_type is UNKNOWN; belated status unverified", "R-RI-12", severity="WARNING")
    if fdate is not None and ddate is not None and fdate > ddate and rtype == "ORIGINAL":
        _add(out, "INCONSISTENT_FILING_DATE", "filing.filing_date", "filing_date after due_date cannot be ORIGINAL", "R-RI-12")


def _validate_fact_status(fs: Any, out: list[Finding]) -> dict[str, str]:
    parsed = {b: "CONFIRMED" for b in FACT_BLOCKS}
    if not _keys(fs, FACT_BLOCKS, "fact_status", out):
        return parsed
    for b in FACT_BLOCKS:
        val = fs.get(b)
        if val not in FACT_STATES:
            _add(out, "BAD_ENUM", f"fact_status.{b}", f"must be one of {FACT_STATES}", "R-RI-04")
        else:
            parsed[b] = val
            if val == "UNKNOWN":
                _add(out, "INCOMPLETE_FACTS", f"fact_status.{b}", f"block '{b}' has fact_status UNKNOWN", "R-RI-04", severity="WARNING")
    return parsed


def _validate_salary(sal: Any, sal_status: str, out: list[Finding]) -> Decimal:
    total = Decimal("0.00")
    if not isinstance(sal, list):
        _add(out, "WRONG_TYPE", "salary_by_employer", "expected array", "R-RI-02")
        return total
    if len(sal) > MAX_LIST:
        _add(out, "INPUT_TOO_LARGE", "salary_by_employer", f"at most {MAX_LIST} employers allowed", "R-RI-07")
    seen_ids: set[str] = set()
    allow_null = sal_status == "UNKNOWN"
    for idx, item in enumerate(sal):
        f = f"salary_by_employer[{idx}]"
        if not _keys(item, _SAL_REQ, f, out, optional=_SAL_OPT):
            continue
        emp_id = item.get("id")
        if not isinstance(emp_id, str) or not emp_id.strip():
            _add(out, "WRONG_TYPE", f"{f}.id", "expected non-empty string", "R-RI-07")
        elif emp_id in seen_ids:
            _add(out, "DUPLICATE_EMPLOYER_ID", f"{f}.id", f"duplicate employer id '{emp_id}'", "R-RI-07")
        else:
            seen_ids.add(emp_id)
        gross = _check_money(
            item.get("gross_salary_before_standard_deduction"),
            f"{f}.gross_salary_before_standard_deduction",
            out,
            allow_null=allow_null,
            confirmed_label="fact_status.salary",
        )
        if gross is not None:
            total += gross
        if "employer_type" in item and item["employer_type"] not in EMPLOYER_TYPES:
            _add(out, "BAD_ENUM", f"{f}.employer_type", f"must be one of {EMPLOYER_TYPES}", "R-RI-07")
        if "metro_city" in item and not isinstance(item["metro_city"], bool):
            _add(out, "WRONG_TYPE", f"{f}.metro_city", "expected boolean", "R-RI-07")
        for opt_money in ("basic_plus_da", "hra_received", "rent_paid", "professional_tax", "lta_claimed", "other_exemptions", "employer_nps_80ccd2"):
            if opt_money in item:
                _check_money(item[opt_money], f"{f}.{opt_money}", out)
    return total


def _validate_house_properties(hps: Any, out: list[Finding]) -> None:
    if not isinstance(hps, list):
        _add(out, "WRONG_TYPE", "house_properties", "expected array", "R-RI-02")
        return
    if len(hps) > MAX_LIST:
        _add(out, "INPUT_TOO_LARGE", "house_properties", f"at most {MAX_LIST} properties allowed", "R-RI-08")
    seen_ids: set[str] = set()
    for idx, prop in enumerate(hps):
        f = f"house_properties[{idx}]"
        if not _keys(prop, _HP_REQ, f, out, optional=_HP_OPT):
            continue
        pid = prop.get("property_id")
        if not isinstance(pid, str) or not pid.strip():
            _add(out, "WRONG_TYPE", f"{f}.property_id", "expected non-empty string", "R-RI-08")
        elif pid in seen_ids:
            _add(out, "DUPLICATE_PROPERTY_ID", f"{f}.property_id", f"duplicate property_id '{pid}'", "R-RI-08")
        else:
            seen_ids.add(pid)
        ptype = prop.get("type")
        if ptype not in HP_TYPES:
            _add(out, "BAD_ENUM", f"{f}.type", f"must be one of {HP_TYPES}", "R-RI-08")
        pct = prop.get("ownership_share_percent")
        if not isinstance(pct, str) or not _PCT_RE.fullmatch(pct):
            _add(out, "INVALID_PERCENT", f"{f}.ownership_share_percent", "percent string above 0 and at most 100", "R-RI-08")
        else:
            try:
                pct_val = Decimal(pct)
                if pct_val <= 0 or pct_val > OWNERSHIP_MAX:
                    _add(out, "INVALID_PERCENT", f"{f}.ownership_share_percent", "must be > 0 and <= 100", "R-RI-08")
            except InvalidOperation:
                _add(out, "INVALID_PERCENT", f"{f}.ownership_share_percent", "invalid decimal percent", "R-RI-08")
        vac = prop.get("vacancy_months")
        if isinstance(vac, bool) or not isinstance(vac, int) or vac < 0 or vac > VACANCY_MAX:
            _add(out, "INVALID_INT", f"{f}.vacancy_months", f"expected integer 0..{VACANCY_MAX}", "R-RI-08")
        rent = _check_money(prop.get("rent_received_or_receivable"), f"{f}.rent_received_or_receivable", out)
        unreal = _check_money(prop.get("unrealised_rent"), f"{f}.unrealised_rent", out)
        for mf in ("municipal_value", "fair_rent", "standard_rent", "municipal_taxes_paid", "arrears_received", "interest_paid_current_year", "pre_construction_interest_total"):
            _check_money(prop.get(mf), f"{f}.{mf}", out)
        if prop.get("construction_year_end") is not None:
            _check_span(prop.get("construction_year_end"), f"{f}.construction_year_end", "R-RI-08", out)
        if "loan_purpose" in prop and prop["loan_purpose"] not in LOAN_PURPOSES:
            _add(out, "BAD_ENUM", f"{f}.loan_purpose", f"must be one of {LOAN_PURPOSES}", "R-RI-08")
        if prop.get("capital_borrowed_fy") is not None:
            _check_span(prop.get("capital_borrowed_fy"), f"{f}.capital_borrowed_fy", "R-RI-08", out)
        if "lender_certificate_available" in prop and not isinstance(prop["lender_certificate_available"], bool):
            _add(out, "WRONG_TYPE", f"{f}.lender_certificate_available", "expected boolean", "R-RI-08")
        if "municipal_taxes_due_unpaid" in prop:
            _check_money(prop["municipal_taxes_due_unpaid"], f"{f}.municipal_taxes_due_unpaid", out)
        urc = prop.get("unrealised_rent_conditions_met")
        if "unrealised_rent_conditions_met" in prop and urc is not None and not isinstance(urc, bool):
            _add(out, "WRONG_TYPE", f"{f}.unrealised_rent_conditions_met", "expected boolean or null", "R-RI-08")
        if unreal is not None and unreal > 0 and urc is None:
            _add(out, "MISSING_KEY", f"{f}.unrealised_rent_conditions_met", "required when unrealised_rent > 0.00", "R-RI-08")
        if rent is not None and unreal is not None and unreal > rent:
            _add(out, "INCONSISTENT_INPUT", f"{f}.unrealised_rent", "unrealised_rent cannot exceed rent_received_or_receivable", "R-RI-08")
        if ptype in ("SELF_OCCUPIED", "DEEMED_LET_OUT") and rent is not None and rent > 0:
            _add(out, "INCONSISTENT_INPUT", f"{f}.rent_received_or_receivable", "self-occupied or deemed-let-out house cannot carry rent > 0.00", "R-RI-08")
        if ptype == "DEEMED_LET_OUT" and isinstance(vac, int) and not isinstance(vac, bool) and vac != 0:
            _add(out, "INCONSISTENT_INPUT", f"{f}.vacancy_months", "vacancy_months must be 0 for DEEMED_LET_OUT", "R-RI-08")


def _validate_interest_and_os(
    interest: Any,
    other_sources: Any,
    fs: dict[str, str],
    out: list[Finding],
) -> None:
    int_null = fs["interest"] == "UNKNOWN"
    os_int_null = int_null or fs["other_sources"] == "UNKNOWN"
    sav = fd = nonq = None
    if _keys(interest, ("eligible_savings", "eligible_bank_fd", "nonqualifying_deposit"), "interest", out):
        sav = _check_money(interest.get("eligible_savings"), "interest.eligible_savings", out, allow_null=int_null, confirmed_label="fact_status.interest")
        fd = _check_money(interest.get("eligible_bank_fd"), "interest.eligible_bank_fd", out, allow_null=int_null, confirmed_label="fact_status.interest")
        nonq = _check_money(interest.get("nonqualifying_deposit"), "interest.nonqualifying_deposit", out, allow_null=int_null, confirmed_label="fact_status.interest")
    if _keys(other_sources, _OS_REQ, "other_sources", out, optional=_OS_OPT):
        os_sav = _check_money(other_sources.get("interest_savings"), "other_sources.interest_savings", out, allow_null=os_int_null, confirmed_label="fact_status.interest/other_sources")
        os_dep = _check_money(other_sources.get("interest_deposits"), "other_sources.interest_deposits", out, allow_null=os_int_null, confirmed_label="fact_status.interest/other_sources")
        for key in ("interest_refund", "dividends", "family_pension", "gifts_non_relative_total", "winnings"):
            _check_money(other_sources.get(key), f"other_sources.{key}", out)
        if "dividend_interest_expense" in other_sources:
            _check_money(other_sources["dividend_interest_expense"], "other_sources.dividend_interest_expense", out)
        if "has_unmodelled_receipts" in other_sources:
            hur = other_sources["has_unmodelled_receipts"]
            if not isinstance(hur, bool):
                _add(out, "WRONG_TYPE", "other_sources.has_unmodelled_receipts", "expected boolean", "R-RI-09")
            elif hur:
                _add(out, "UNMODELLED_RECEIPTS_PRESENT", "other_sources.has_unmodelled_receipts", "unmodelled receipts marked present", "R-RI-09", severity="WARNING")
        if fs["interest"] == "CONFIRMED" and fs["other_sources"] == "CONFIRMED":
            if sav is not None and os_sav is not None and os_sav != sav:
                _add(out, "INCONSISTENT_INTEREST", "other_sources.interest_savings", "must match interest.eligible_savings when confirmed", "R-RI-09")
            if fd is not None and nonq is not None and os_dep is not None and os_dep != (fd + nonq):
                _add(out, "INCONSISTENT_INTEREST", "other_sources.interest_deposits", "must equal interest.eligible_bank_fd + nonqualifying_deposit when confirmed", "R-RI-09")


def _validate_deductions(ded: Any, ded_status: str, out: list[Finding]) -> None:
    if not _keys(ded, ("80C", "80D", "80CCD_1B"), "deductions", out, optional=("chapter_via",)):
        return
    allow_null = ded_status == "UNKNOWN"
    s80c = _check_money(ded.get("80C"), "deductions.80C", out, allow_null=allow_null, confirmed_label="fact_status.deductions")
    _check_money(ded.get("80D"), "deductions.80D", out, allow_null=allow_null, confirmed_label="fact_status.deductions")
    s1b = _check_money(ded.get("80CCD_1B"), "deductions.80CCD_1B", out, allow_null=allow_null, confirmed_label="fact_status.deductions")
    if "chapter_via" not in ded:
        return
    cvia = ded["chapter_via"]
    if not _keys(cvia, ("claims",), "deductions.chapter_via", out, optional=("context",)):
        return
    claims = cvia.get("claims")
    if not isinstance(claims, dict):
        _add(out, "WRONG_TYPE", "deductions.chapter_via.claims", "expected object", "R-RI-10")
    else:
        for sec, body in sorted(claims.items()):
            if not isinstance(sec, str) or not _SECTION_RE.fullmatch(sec):
                _add(out, "BAD_KEY_NAME", f"deductions.chapter_via.claims.{sec}", "invalid Chapter VI-A key", "R-RI-10")
            elif not isinstance(body, dict):
                _add(out, "WRONG_TYPE", f"deductions.chapter_via.claims.{sec}", "expected object", "R-RI-10")
        if ded_status == "CONFIRMED":
            if "80CCD_1B" in claims and isinstance(claims["80CCD_1B"], dict) and "amount" in claims["80CCD_1B"]:
                amt = _check_money(claims["80CCD_1B"]["amount"], "deductions.chapter_via.claims.80CCD_1B.amount", out)
                if amt is not None and s1b is not None and amt != s1b:
                    _add(out, "INCONSISTENT_DEDUCTION", "deductions.chapter_via.claims.80CCD_1B.amount", "must match summary deductions.80CCD_1B when confirmed", "R-RI-10")
            if "80C" in claims and isinstance(claims["80C"], dict) and isinstance(claims["80C"].get("items"), list) and s80c is not None:
                item_sum = Decimal("0.00")
                ok = True
                for i, entry in enumerate(claims["80C"]["items"]):
                    if isinstance(entry, dict) and "amount" in entry:
                        val = _check_money(entry["amount"], f"deductions.chapter_via.claims.80C.items[{i}].amount", out)
                        if val is None:
                            ok = False
                        else:
                            item_sum += val
                if ok and item_sum != s80c:
                    _add(out, "INCONSISTENT_DEDUCTION", "deductions.chapter_via.claims.80C.items", "sum of 80C items must match deductions.80C", "R-RI-10")
    if "context" in cvia:
        ctx = cvia["context"]
        if _keys(ctx, (), "deductions.chapter_via.context", out, optional=("salary_basic_da", "employer_type")):
            if "salary_basic_da" in ctx:
                _check_money(ctx["salary_basic_da"], "deductions.chapter_via.context.salary_basic_da", out)
            if "employer_type" in ctx and ctx["employer_type"] not in EMPLOYER_TYPES:
                _add(out, "BAD_ENUM", "deductions.chapter_via.context.employer_type", f"must be one of {EMPLOYER_TYPES}", "R-RI-10")


def validate(doc: Any) -> list[Finding]:
    """Validate a RETURN_INPUT_V1 candidate document without mutating it."""
    _check_graph_bounds(doc)
    out: list[Finding] = []
    if not _keys(doc, _TOP_REQUIRED, "", out, optional=_TOP_OPTIONAL):
        out.sort(key=lambda r: tuple(r[k] for k in _FINDING_ORDER))
        return out

    if doc.get("return_input_version") != VERSION:
        _add(out, "BAD_VERSION", "return_input_version", f"expected '{VERSION}'", "R-RI-01")
    if doc.get("regime") not in REGIMES:
        _add(out, "BAD_ENUM", "regime", f"must be one of {REGIMES}", "R-RI-02")

    period_end = _validate_period(doc.get("period"), out)
    _validate_taxpayer(doc.get("taxpayer"), period_end, out)
    _validate_filing(doc.get("filing"), out)
    fs = _validate_fact_status(doc.get("fact_status"), out)
    _validate_salary(doc.get("salary_by_employer"), fs["salary"], out)
    _validate_house_properties(doc.get("house_properties"), out)
    _validate_interest_and_os(doc.get("interest"), doc.get("other_sources"), fs, out)
    _validate_deductions(doc.get("deductions"), fs["deductions"], out)

    exempt = doc.get("exempt_income_for_rate")
    if _keys(exempt, ("agricultural",), "exempt_income_for_rate", out):
        _check_money(exempt.get("agricultural"), "exempt_income_for_rate.agricultural", out)

    cred = doc.get("credits")
    if _keys(cred, ("tds", "tcs", "advance_tax", "self_assessment_tax"), "credits", out):
        allow_null = fs["credits"] == "UNKNOWN"
        for k in ("tds", "tcs", "advance_tax", "self_assessment_tax"):
            _check_money(cred.get(k), f"credits.{k}", out, allow_null=allow_null, confirmed_label="fact_status.credits")

    comp = doc.get("completeness")
    if _keys(comp, ("income_completeness", "deduction_inventory_complete"), "completeness", out):
        ic = comp.get("income_completeness")
        if ic not in FACT_STATES:
            _add(out, "BAD_ENUM", "completeness.income_completeness", f"must be one of {FACT_STATES}", "R-RI-04")
        elif ic == "UNKNOWN":
            _add(out, "INCOMPLETE_FACTS", "completeness.income_completeness", "income_completeness is UNKNOWN", "R-RI-04", severity="WARNING")
        dic = comp.get("deduction_inventory_complete")
        if not isinstance(dic, bool):
            _add(out, "WRONG_TYPE", "completeness.deduction_inventory_complete", "expected boolean", "R-RI-04")
        elif not dic:
            _add(out, "UNCONFIRMED_DEDUCTIONS", "completeness.deduction_inventory_complete", "deduction inventory incomplete", "R-RI-04", severity="WARNING")

    scr = doc.get("screening")
    if _keys(scr, SCREENING_FLAGS, "screening", out):
        for flag in SCREENING_FLAGS:
            val = scr.get(flag)
            if not isinstance(val, bool):
                _add(out, "WRONG_TYPE", f"screening.{flag}", "expected boolean", "R-RI-13")
            elif val:
                _add(out, "SCREENING_SCOPE_FLAG_SET", f"screening.{flag}", f"screening flag '{flag}' is true", "R-RI-13", severity="WARNING")

    if "unmodelled_income" in doc and doc["unmodelled_income"] is not None:
        ui = doc["unmodelled_income"]
        if _keys(ui, ("type", "amount"), "unmodelled_income", out):
            if not isinstance(ui.get("type"), str) or not ui["type"].strip():
                _add(out, "WRONG_TYPE", "unmodelled_income.type", "expected non-empty string", "R-RI-13")
            _check_money(ui.get("amount"), "unmodelled_income.amount", out)
            _add(out, "SCREENING_SCOPE_FLAG_SET", "unmodelled_income", "unmodelled_income item present", "R-RI-13", severity="WARNING")

    out.sort(key=lambda r: tuple(r[k] for k in _FINDING_ORDER))
    return out


def validate_json(raw: str | bytes) -> list[Finding]:
    """Parse JSON strictly and run RETURN_INPUT_V1 validation."""
    doc = parse_strict_json(raw)
    return validate(doc)


def compute(doc: Any) -> dict[str, Any]:
    """Standards Section 4 envelope: validates RETURN_INPUT_V1 without computing any tax."""
    if not isinstance(doc, dict):
        raise PackInputError("NOT_AN_OBJECT", "$", "RETURN_INPUT_V1 input must be a JSON object")
    findings = validate(doc)
    errors = [f for f in findings if f["severity"] == "ERROR"]
    warnings = [f for f in findings if f["severity"] == "WARNING"]

    derived: dict[str, Any] = {}
    if not errors:
        tmp_err: list[Finding] = []
        period_end = _validate_period(doc["period"], tmp_err)
        age_cat = _validate_taxpayer(doc["taxpayer"], period_end, tmp_err) if period_end else None
        sal_total = Decimal("0.00")
        for row in doc["salary_by_employer"]:
            if row["gross_salary_before_standard_deduction"] is not None:
                sal_total += Decimal(row["gross_salary_before_standard_deduction"])
        derived = {
            "period_end": period_end.isoformat() if period_end else None,
            "expected_age_category": age_cat,
            "employer_count": len(doc["salary_by_employer"]),
            "house_property_count": len(doc["house_properties"]),
            "total_gross_salary": f"{sal_total:.2f}",
            "any_screening_blocked": any(bool(v) for v in doc["screening"].values()) or doc["taxpayer"]["residency"] != "ROR",
            "incomplete_blocks": sorted(k for k, v in doc["fact_status"].items() if v == "UNKNOWN"),
            "belated_risk": doc["filing"]["return_type"] == "BELATED",
        }

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "valid": len(errors) == 0,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "derived": derived,
            "claims": {
                "filing_ready": False,
                "independent_ca_approved": False,
                "measured_scale_claim": False,
                "official_utility_verified": False,
                "public_release_authorized": False,
            },
        },
        "workings": [{"step": "W-RI-VALIDATE", "rule_id": "R-RI-01..14", "finding_count": len(findings)}],
        "warnings": warnings,
        "scope_blocked": None,
    }


def from_golden_case(case: Mapping[str, Any]) -> dict[str, Any]:
    """Map one taxdesk/golden_cases_v0.json entry deterministically into RETURN_INPUT_V1 shape."""
    if not isinstance(case, Mapping):
        raise PackInputError("NOT_AN_OBJECT", "$", "golden case must be a mapping")
    period = dict(case["period"])
    taxpayer = {
        "type": case["taxpayer_type"],
        "residency": case["residency"],
        "dob": case["dob"],
    }
    sal_rows = [
        {
            "id": str(row["id"]),
            "gross_salary_before_standard_deduction": row["gross_salary_before_standard_deduction"],
        }
        for row in case["salary_by_employer"]
    ]
    raw_int = dict(case["interest"])
    raw_fs = dict(case["fact_status"])
    int_status = raw_fs["interest"]

    if int_status == "UNKNOWN":
        os_sav = raw_int["eligible_savings"]
        os_dep = None
    else:
        os_sav = raw_int["eligible_savings"]
        fd = Decimal(raw_int["eligible_bank_fd"])
        nonq = Decimal(raw_int["nonqualifying_deposit"])
        os_dep = f"{fd + nonq:.2f}"

    raw_ded = dict(case["deductions"])
    out: dict[str, Any] = {
        "return_input_version": VERSION,
        "period": period,
        "taxpayer": taxpayer,
        "regime": case["regime"],
        "filing": {
            "return_type": "UNKNOWN",
            "filing_date": None,
            "due_date": None,
        },
        "salary_by_employer": sal_rows,
        "interest": {
            "eligible_savings": raw_int["eligible_savings"],
            "eligible_bank_fd": raw_int["eligible_bank_fd"],
            "nonqualifying_deposit": raw_int["nonqualifying_deposit"],
        },
        "house_properties": [],
        "other_sources": {
            "interest_savings": os_sav,
            "interest_deposits": os_dep,
            "interest_refund": "0.00",
            "dividends": "0.00",
            "family_pension": "0.00",
            "gifts_non_relative_total": "0.00",
            "winnings": "0.00",
        },
        "deductions": {
            "80C": raw_ded["80C"],
            "80D": raw_ded["80D"],
            "80CCD_1B": raw_ded["80CCD_1B"],
        },
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {
            "tds": None,
            "tcs": None,
            "advance_tax": None,
            "self_assessment_tax": None,
        },
        "fact_status": {
            "salary": raw_fs["salary"],
            "interest": raw_fs["interest"],
            "house_property": "CONFIRMED",
            "other_sources": raw_fs["interest"],
            "deductions": raw_fs["deductions"],
            "credits": "UNKNOWN",
        },
        "completeness": {
            "income_completeness": case["income_completeness"],
            "deduction_inventory_complete": bool(case["deduction_inventory_complete"]),
        },
        "screening": {k: bool(case["screening"][k]) for k in SCREENING_FLAGS},
    }
    if "unmodelled_income" in case and case["unmodelled_income"] is not None:
        ui = case["unmodelled_income"]
        out["unmodelled_income"] = {"type": str(ui["type"]), "amount": ui["amount"]}
    return out
