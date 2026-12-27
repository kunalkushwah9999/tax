"""SALEXEMP_FY2526 salary head computation model M2 (Python stdlib only)."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Mapping

PACK_DIR = Path(__file__).resolve().parent
RULES_PATH = PACK_DIR / "rules.json"
PACK_ID = "SALEXEMP_FY2526"
PACK_VERSION = "0.2.0"

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

RE_MONEY = re.compile(r"^(0|[1-9][0-9]*)\.[0-9]{2}\Z")
RE_ID = re.compile(r"^[A-Za-z0-9_.-]+\Z")
RE_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")

TOP_REQUIRED = ("period", "act", "regime", "salary_by_employer")
EMP_REQUIRED = ("id", "gross_salary_before_standard_deduction")
EMP_OPTIONAL = (
    "professional_tax_paid",
    "hra_details",
    "has_unmodelled_exemptions_or_perquisites",
    "lta_details",
    "gratuity_details",
    "leave_encashment_details",
    "commuted_pension_details",
    "vrs_details",
    "form16_details",
    "employment_period",
)
HRA_REQUIRED = ("basic_plus_da", "hra_received", "rent_paid", "is_metro")
LTA_REQUIRED = (
    "lta_received",
    "actual_travel_fare_spent",
    "permissible_limit_fare",
    "within_india",
    "journey_count_in_block",
    "block_year_prior_claims_count",
)
LTA_OPTIONAL = ("block_label",)
GRATUITY_REQUIRED = (
    "gratuity_received",
    "employee_category",
    "completed_years_service",
    "excess_months_service",
    "last_drawn_salary_basic_da",
)
GRATUITY_OPTIONAL = ("prior_exempt_gratuity_claimed",)
GRATUITY_CATEGORIES = ("GOVERNMENT", "COVERED_POGA", "NOT_COVERED")
LEAVE_REQUIRED = (
    "leave_encashment_received",
    "is_government_employee",
    "on_retirement_or_separation",
    "completed_years_service",
    "unavailed_earned_leave_days",
    "ten_month_avg_salary",
)
LEAVE_OPTIONAL = ("prior_exempt_leave_encashment",)
PENSION_REQUIRED = (
    "commuted_pension_received",
    "full_commutable_pension_value",
    "is_government_employee",
    "receives_gratuity",
)
VRS_REQUIRED = ("vrs_compensation_received", "scheme_meets_rule_2ba", "prior_s10_10c_claimed")
FORM16_REQUIRED = ("salary_17_1", "perquisites_17_2", "profits_in_lieu_17_3", "tds_deducted")
FORM16_OPTIONAL = ("employer_category", "certificate_ref")
FORM16_CATEGORIES = ("GOVERNMENT", "PSU", "PRIVATE", "OTHER")
PERIOD_EMP_REQUIRED = ("from_date", "to_date")

CLAIMS_KEYS = (
    "approved",
    "filing_ready",
    "ca_reviewed",
    "production_ready",
    "independent_ca_approved",
    "measured_scale_claim",
    "official_utility_verified",
    "public_release_authorized",
)


class PackInputError(ValueError):
    """Raised when strict JSON parsing, input validation, or parameter lookup fails."""

    def __init__(self, code: str, path: str, message: str) -> None:
        super().__init__(f"{code} at {path}: {message}")
        self.code = code
        self.path = path
        self.message = message


def load_params(rules_path: Path = RULES_PATH) -> dict[str, Any]:
    """Load parameters from rules.json cleanly."""
    rules = json.loads(rules_path.read_text(encoding="utf-8"), parse_float=Decimal)
    return {name: spec["value"] for rule in rules for name, spec in rule["parameters"].items()}


PARAMS = load_params()


def _req_param(cfg: Mapping[str, Any], key: str) -> Any:
    """Fail closed with MISSING_PARAMETER when a legal/safety parameter is absent."""
    if not isinstance(cfg, Mapping) or key not in cfg or cfg[key] is None:
        raise PackInputError("MISSING_PARAMETER", f"$params.{key}", f"Missing required parameter {key!r}")
    return cfg[key]


def _q(val: Decimal) -> Decimal:
    out = val.quantize(CENT, rounding=ROUND_HALF_UP)
    return ZERO if out == ZERO else out


def _fmt(val: Decimal) -> str:
    return format(_q(val), "f")


def _reject_float(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"Float literal not allowed: {token!r}")


def _reject_const(token: str) -> Any:
    raise PackInputError("BAD_NUMBER", "$", f"Non-finite constant not allowed: {token!r}")


def _no_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise PackInputError("DUPLICATE_KEY", f"$.{k}", f"Duplicate key {k!r}")
        out[k] = v
    return out


def _check_depth(obj: Any, path: str, depth: int, max_depth: int, seen: set[int] | None = None) -> None:
    if depth > max_depth:
        raise PackInputError("BAD_JSON", path, f"Depth exceeds {max_depth}")
    if isinstance(obj, (bool, int, str)) or obj is None:
        return
    tracker = set() if seen is None else seen
    oid = id(obj)
    if oid in tracker:
        raise PackInputError("BAD_TYPE", path, "Cyclic container not allowed")
    tracker.add(oid)
    try:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if not isinstance(k, str):
                    raise PackInputError("BAD_JSON", path, "Keys must be strings")
                _check_depth(v, f"{path}.{k}", depth + 1, max_depth, tracker)
            return
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                _check_depth(item, f"{path}[{i}]", depth + 1, max_depth, tracker)
            return
        raise PackInputError("BAD_TYPE", path, f"Unsupported value type {type(obj).__name__}")
    finally:
        tracker.remove(oid)


def parse_strict_json(raw: str | bytes, cfg: dict[str, Any] | None = None) -> Any:
    """Parse strict UTF-8 JSON without BOM, floats, NaN, duplicates, or excessive depth."""
    p = PARAMS if cfg is None else cfg
    max_bytes = _req_param(p, "max_json_bytes")
    max_depth = _req_param(p, "max_json_depth")
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise PackInputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise PackInputError("BAD_JSON", "$", f"Invalid UTF-8: {exc}") from exc
        if text.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
    elif isinstance(raw, str):
        if raw.startswith("\ufeff"):
            raise PackInputError("BAD_JSON", "$", "UTF-8 BOM not allowed")
        if len(raw.encode("utf-8")) > max_bytes:
            raise PackInputError("BODY_TOO_LARGE", "$", "Payload exceeds max_json_bytes")
        text = raw
    else:
        raise PackInputError("BAD_TYPE", "$", "Expected JSON str or bytes")
    try:
        parsed = json.loads(
            text,
            parse_float=_reject_float,
            parse_constant=_reject_const,
            object_pairs_hook=_no_dup_keys,
        )
    except PackInputError:
        raise
    except json.JSONDecodeError as exc:
        raise PackInputError("BAD_JSON", "$", f"Malformed JSON: {exc.msg}") from exc
    _check_depth(parsed, "$", 1, max_depth)
    return parsed


def _check_keys(node: Any, req: tuple[str, ...], opt: tuple[str, ...], path: str) -> None:
    if not isinstance(node, dict):
        raise PackInputError("BAD_TYPE", path, "Expected object")
    allowed = set(req) | set(opt)
    for k in req:
        if k not in node:
            raise PackInputError("MISSING_FIELD", f"{path}.{k}", f"Missing {k!r}")
    for k in sorted(node):
        if k not in allowed:
            raise PackInputError("UNKNOWN_FIELD", f"{path}.{k}", f"Unknown field {k!r}")


def _parse_money(val: Any, path: str, max_chars: int) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, str) or len(val) > max_chars or not RE_MONEY.fullmatch(val):
        raise PackInputError("BAD_MONEY", path, "Money must be unsigned 2-decimal ASCII string")
    return Decimal(val)


def _parse_bool(val: Any, path: str) -> bool:
    if not isinstance(val, bool):
        raise PackInputError("BAD_TYPE", path, "Expected boolean")
    return val


def _parse_int(val: Any, path: str, low: int, high: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < low or val > high:
        raise PackInputError("BAD_INT", path, f"Expected integer between {low} and {high}")
    return val


def _parse_date(val: Any, path: str) -> date:
    if not isinstance(val, str) or not RE_DATE.fullmatch(val):
        raise PackInputError("BAD_DATE", path, "Expected strict YYYY-MM-DD date")
    try:
        return date.fromisoformat(val)
    except ValueError as exc:
        raise PackInputError("BAD_DATE", path, f"Invalid calendar date {val!r}") from exc


def _compute_hra_old(hra: dict[str, Any], gross: Decimal, ep: str, cfg: dict[str, Any], max_chars: int) -> tuple[Decimal, Decimal]:
    basic = _parse_money(hra["basic_plus_da"], f"{ep}.hra_details.basic_plus_da", max_chars)
    recv = _parse_money(hra["hra_received"], f"{ep}.hra_details.hra_received", max_chars)
    rent = _parse_money(hra["rent_paid"], f"{ep}.hra_details.rent_paid", max_chars)
    _parse_bool(hra["is_metro"], f"{ep}.hra_details.is_metro")
    if recv > gross:
        raise PackInputError("HRA_EXCEEDS_GROSS_SALARY", f"{ep}.hra_details.hra_received", "HRA received exceeds gross")
    if basic > gross:
        raise PackInputError("HRA_BASIC_EXCEEDS_GROSS", f"{ep}.hra_details.basic_plus_da", "Basic plus DA exceeds gross")
    if recv == ZERO or rent == ZERO or basic == ZERO:
        return ZERO, recv
    floor = _q(Decimal(str(_req_param(cfg, "hra_rent_floor_ratio"))) * basic)
    excess_rent = max(ZERO, rent - floor)
    ratio_key = "hra_metro_ratio" if hra["is_metro"] else "hra_non_metro_ratio"
    pct = Decimal(str(_req_param(cfg, ratio_key)))
    pct_cap = _q(pct * basic)
    return _q(min(recv, excess_rent, pct_cap)), recv


def _parse_lta(node: Any, gross: Decimal, ep: str, max_chars: int, max_id_len: int) -> dict[str, Any]:
    lp = f"{ep}.lta_details"
    _check_keys(node, LTA_REQUIRED, LTA_OPTIONAL, lp)
    recv = _parse_money(node["lta_received"], f"{lp}.lta_received", max_chars)
    actual = _parse_money(node["actual_travel_fare_spent"], f"{lp}.actual_travel_fare_spent", max_chars)
    limit = _parse_money(node["permissible_limit_fare"], f"{lp}.permissible_limit_fare", max_chars)
    within = _parse_bool(node["within_india"], f"{lp}.within_india")
    j_cnt = _parse_int(node["journey_count_in_block"], f"{lp}.journey_count_in_block", 0, 20)
    prior_cnt = _parse_int(node["block_year_prior_claims_count"], f"{lp}.block_year_prior_claims_count", 0, 20)
    if "block_label" in node and node["block_label"] is not None:
        lbl = node["block_label"]
        if not isinstance(lbl, str) or not lbl or len(lbl) > max_id_len:
            raise PackInputError("BAD_TYPE", f"{lp}.block_label", "Invalid block_label")
    if recv > gross:
        raise PackInputError("LTA_EXCEEDS_GROSS_SALARY", f"{lp}.lta_received", "LTA received exceeds gross")
    return {
        "recv": recv,
        "actual": actual,
        "limit": limit,
        "within": within,
        "journeys": j_cnt,
        "prior": prior_cnt,
    }


def _parse_gratuity(node: Any, gross: Decimal, ep: str, cfg: dict[str, Any], max_chars: int) -> dict[str, Any]:
    gp = f"{ep}.gratuity_details"
    _check_keys(node, GRATUITY_REQUIRED, GRATUITY_OPTIONAL, gp)
    recv = _parse_money(node["gratuity_received"], f"{gp}.gratuity_received", max_chars)
    cat = node["employee_category"]
    if not isinstance(cat, str) or cat not in GRATUITY_CATEGORIES:
        raise PackInputError("BAD_ENUM", f"{gp}.employee_category", "Must be GOVERNMENT, COVERED_POGA, or NOT_COVERED")
    yrs = _parse_int(node["completed_years_service"], f"{gp}.completed_years_service", 0, 70)
    mos = _parse_int(node["excess_months_service"], f"{gp}.excess_months_service", 0, 11)
    last_sal = _parse_money(node["last_drawn_salary_basic_da"], f"{gp}.last_drawn_salary_basic_da", max_chars)
    prior = _parse_money(node["prior_exempt_gratuity_claimed"], f"{gp}.prior_exempt_gratuity_claimed", max_chars) if "prior_exempt_gratuity_claimed" in node else ZERO
    if recv > gross:
        raise PackInputError("GRATUITY_EXCEEDS_GROSS_SALARY", f"{gp}.gratuity_received", "Gratuity received exceeds gross")

    if cat == "GOVERNMENT":
        raw_ex = recv
        is_govt = True
    elif cat == "COVERED_POGA":
        is_govt = False
        ru_months = _parse_int(_req_param(cfg, "gratuity_covered_round_up_months"), "$params", 0, 11)
        num = Decimal(str(_req_param(cfg, "gratuity_covered_numerator")))
        den = Decimal(str(_req_param(cfg, "gratuity_covered_denominator")))
        eff_yrs = Decimal(yrs + (1 if mos > ru_months else 0))
        formula_cap = _q(last_sal * eff_yrs * num / den)
        raw_ex = min(recv, formula_cap)
    else:
        is_govt = False
        num = Decimal(str(_req_param(cfg, "gratuity_non_covered_numerator")))
        den = Decimal(str(_req_param(cfg, "gratuity_non_covered_denominator")))
        formula_cap = _q(last_sal * Decimal(yrs) * num / den)
        raw_ex = min(recv, formula_cap)

    return {"recv": recv, "raw_ex": raw_ex, "is_govt": is_govt, "prior": prior, "cat": cat}


def _parse_leave_encashment(node: Any, gross: Decimal, ep: str, cfg: dict[str, Any], max_chars: int) -> dict[str, Any]:
    lp = f"{ep}.leave_encashment_details"
    _check_keys(node, LEAVE_REQUIRED, LEAVE_OPTIONAL, lp)
    recv = _parse_money(node["leave_encashment_received"], f"{lp}.leave_encashment_received", max_chars)
    is_govt = _parse_bool(node["is_government_employee"], f"{lp}.is_government_employee")
    on_ret = _parse_bool(node["on_retirement_or_separation"], f"{lp}.on_retirement_or_separation")
    yrs = _parse_int(node["completed_years_service"], f"{lp}.completed_years_service", 0, 70)
    MAX_INPUT_LEAVE_DAYS = 5000  # engineering limit, not law (D-RL1)
    days = _parse_int(node["unavailed_earned_leave_days"], f"{lp}.unavailed_earned_leave_days", 0, MAX_INPUT_LEAVE_DAYS)
    avg_sal = _parse_money(node["ten_month_avg_salary"], f"{lp}.ten_month_avg_salary", max_chars)
    prior = _parse_money(node["prior_exempt_leave_encashment"], f"{lp}.prior_exempt_leave_encashment", max_chars) if "prior_exempt_leave_encashment" in node else ZERO
    if recv > gross:
        raise PackInputError("LEAVE_ENCASHMENT_EXCEEDS_GROSS", f"{lp}.leave_encashment_received", "Leave encashment exceeds gross")

    if not on_ret:
        raw_ex = ZERO
    elif is_govt:
        raw_ex = recv
    else:
        months_cap = Decimal(str(_req_param(cfg, "leave_encashment_months_cap")))
        days_per_yr = _parse_int(_req_param(cfg, "leave_encashment_days_per_year"), "$params", 1, 366)
        eff_days = min(days, yrs * days_per_yr)
        cash_equiv = _q(Decimal(eff_days) * avg_sal / Decimal(days_per_yr))
        ten_months = _q(months_cap * avg_sal)
        raw_ex = min(recv, cash_equiv, ten_months)

    return {"recv": recv, "raw_ex": raw_ex, "is_govt": is_govt, "on_ret": on_ret, "prior": prior}


def _parse_commuted_pension(node: Any, gross: Decimal, ep: str, cfg: dict[str, Any], max_chars: int) -> dict[str, Any]:
    cp = f"{ep}.commuted_pension_details"
    _check_keys(node, PENSION_REQUIRED, (), cp)
    recv = _parse_money(node["commuted_pension_received"], f"{cp}.commuted_pension_received", max_chars)
    full_val = _parse_money(node["full_commutable_pension_value"], f"{cp}.full_commutable_pension_value", max_chars)
    is_govt = _parse_bool(node["is_government_employee"], f"{cp}.is_government_employee")
    with_grat = _parse_bool(node["receives_gratuity"], f"{cp}.receives_gratuity")
    if recv > gross:
        raise PackInputError("PENSION_EXCEEDS_GROSS_SALARY", f"{cp}.commuted_pension_received", "Commuted pension exceeds gross")
    if recv > full_val:
        raise PackInputError("INCONSISTENT_PENSION", f"{cp}.full_commutable_pension_value", "Commuted pension exceeds full commutable value")

    if is_govt:
        ex = recv
    else:
        n_key = "commuted_pension_with_gratuity_num" if with_grat else "commuted_pension_without_gratuity_num"
        d_key = "commuted_pension_with_gratuity_den" if with_grat else "commuted_pension_without_gratuity_den"
        num = Decimal(str(_req_param(cfg, n_key)))
        den = Decimal(str(_req_param(cfg, d_key)))
        ex = min(recv, _q(full_val * num / den))
    return {"recv": recv, "exempt": ex}


def _parse_vrs(node: Any, gross: Decimal, ep: str, max_chars: int) -> dict[str, Any]:
    vp = f"{ep}.vrs_details"
    _check_keys(node, VRS_REQUIRED, (), vp)
    recv = _parse_money(node["vrs_compensation_received"], f"{vp}.vrs_compensation_received", max_chars)
    meets_2ba = _parse_bool(node["scheme_meets_rule_2ba"], f"{vp}.scheme_meets_rule_2ba")
    prior_claimed = _parse_bool(node["prior_s10_10c_claimed"], f"{vp}.prior_s10_10c_claimed")
    if recv > gross:
        raise PackInputError("VRS_EXCEEDS_GROSS_SALARY", f"{vp}.vrs_compensation_received", "VRS compensation exceeds gross")
    raw_ex = recv if (meets_2ba and not prior_claimed) else ZERO
    return {"recv": recv, "raw_ex": raw_ex, "meets_2ba": meets_2ba, "prior_claimed": prior_claimed}


def _parse_form16(node: Any, gross: Decimal, ep: str, max_chars: int, max_id_len: int) -> dict[str, Any]:
    fp = f"{ep}.form16_details"
    _check_keys(node, FORM16_REQUIRED, FORM16_OPTIONAL, fp)
    s17_1 = _parse_money(node["salary_17_1"], f"{fp}.salary_17_1", max_chars)
    s17_2 = _parse_money(node["perquisites_17_2"], f"{fp}.perquisites_17_2", max_chars)
    s17_3 = _parse_money(node["profits_in_lieu_17_3"], f"{fp}.profits_in_lieu_17_3", max_chars)
    tds = _parse_money(node["tds_deducted"], f"{fp}.tds_deducted", max_chars)
    if s17_1 + s17_2 + s17_3 != gross:
        raise PackInputError("FORM16_GROSS_MISMATCH", fp, "Sum of s.17(1)+17(2)+17(3) must match gross_salary_before_standard_deduction")
    if "employer_category" in node and node["employer_category"] is not None:
        cat = node["employer_category"]
        if not isinstance(cat, str) or cat not in FORM16_CATEGORIES:
            raise PackInputError("BAD_ENUM", f"{fp}.employer_category", "Invalid employer_category")
    if "certificate_ref" in node and node["certificate_ref"] is not None:
        ref = node["certificate_ref"]
        if not isinstance(ref, str) or not ref or len(ref) > max_id_len or not RE_ID.fullmatch(ref):
            raise PackInputError("BAD_TYPE", f"{fp}.certificate_ref", "Invalid certificate_ref")
    return {"tds": tds}


def _parse_emp_period(node: Any, ep: str) -> tuple[date, date]:
    pp = f"{ep}.employment_period"
    _check_keys(node, PERIOD_EMP_REQUIRED, (), pp)
    f_dt = _parse_date(node["from_date"], f"{pp}.from_date")
    t_dt = _parse_date(node["to_date"], f"{pp}.to_date")
    if f_dt > t_dt:
        raise PackInputError("BAD_DATE_RANGE", pp, "from_date must not exceed to_date")
    return f_dt, t_dt


def _apply_cumulative_cap(raw_items: list[tuple[bool, Decimal]], ceiling: Decimal) -> list[Decimal]:
    """Allocate a taxpayer-wide ceiling in order across non-exempt-status employers."""
    rem = max(ZERO, ceiling)
    out: list[Decimal] = []
    for is_unlimited, raw_val in raw_items:
        if is_unlimited:
            out.append(raw_val)
        else:
            kept = _q(min(raw_val, rem))
            rem = max(ZERO, rem - kept)
            out.append(kept)
    return out


def _resolve_prior_claim(priors: list[Decimal], code: str, path: str) -> Decimal:
    nonzero = {p for p in priors if p > ZERO}
    if len(nonzero) > 1:
        raise PackInputError(code, path, "Conflicting non-zero prior exemption totals across employers")
    return next(iter(nonzero), ZERO)


def _envelope_error(code: str, path: str, message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "INPUT_REJECTED",
        "results": {
            "error": {"code": code, "path": path, "message": message},
            "claims": {k: False for k in CLAIMS_KEYS},
        },
        "workings": [],
        "warnings": [],
        "scope_blocked": [],
    }


def _envelope_blocked(code: str, reasons: list[dict[str, Any]], step: str, rule_id: str, text: str) -> dict[str, Any]:
    claims = {k: False for k in CLAIMS_KEYS}
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "results": None,
        "workings": [{"step": step, "rule_id": rule_id, "text": text, "values": {"blocked_count": str(len(reasons))}}],
        "warnings": [],
        "scope_blocked": {"code": code, "reasons": reasons, "claims": claims},
    }


def compute(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute salary head net income under requested regime(s)."""
    cfg = PARAMS if params is None else params
    max_depth = _req_param(cfg, "max_json_depth")
    max_chars = _req_param(cfg, "max_money_chars")
    supported_period = _req_param(cfg, "supported_period")
    supported_act = _req_param(cfg, "supported_act")
    regimes_cfg = _req_param(cfg, "regimes")
    max_employers = _req_param(cfg, "max_employers")
    max_id_len = _req_param(cfg, "max_id_len")
    fy_start = _parse_date(_req_param(cfg, "fy_start_date"), "$params.fy_start_date")
    fy_end = _parse_date(_req_param(cfg, "fy_end_date"), "$params.fy_end_date")

    if not isinstance(doc, dict):
        raise PackInputError("BAD_TYPE", "$", "Input must be an object")
    _check_depth(doc, "$", 1, max_depth)
    _check_keys(doc, TOP_REQUIRED, (), "$")

    if doc["period"] != supported_period:
        raise PackInputError("PERIOD_NOT_SUPPORTED", "$.period", f"Expected {supported_period!r}")
    if doc["act"] != supported_act:
        raise PackInputError("ACT_NOT_SUPPORTED", "$.act", f"Expected {supported_act!r}")

    reg_req = doc["regime"]
    if reg_req == "DUAL":
        regimes = tuple(regimes_cfg)
    elif isinstance(reg_req, str) and reg_req in regimes_cfg:
        regimes = (reg_req,)
    else:
        raise PackInputError("BAD_REGIME", "$.regime", "Regime must be NEW, OLD, or DUAL")

    emps = doc["salary_by_employer"]
    if not isinstance(emps, list) or len(emps) > max_employers:
        raise PackInputError("ARRAY_BOUNDS", "$.salary_by_employer", "salary_by_employer must be bounded list")

    parsed_emps: list[dict[str, Any]] = []
    seen_emp_ids: set[str] = set()
    blocked_reasons: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for idx, emp in enumerate(emps):
        ep = f"$.salary_by_employer[{idx}]"
        _check_keys(emp, EMP_REQUIRED, EMP_OPTIONAL, ep)
        eid = emp["id"]
        if not isinstance(eid, str) or not eid or len(eid) > max_id_len or not RE_ID.fullmatch(eid):
            raise PackInputError("BAD_EMPLOYER_ID", f"{ep}.id", "Invalid employer id")
        if eid in seen_emp_ids:
            raise PackInputError("DUPLICATE_EMPLOYER_ID", f"{ep}.id", f"Duplicate employer id {eid!r}")
        seen_emp_ids.add(eid)

        gross = _parse_money(emp["gross_salary_before_standard_deduction"], f"{ep}.gross_salary_before_standard_deduction", max_chars)
        pt = _parse_money(emp["professional_tax_paid"], f"{ep}.professional_tax_paid", max_chars) if "professional_tax_paid" in emp else ZERO

        unmod = emp.get("has_unmodelled_exemptions_or_perquisites", False)
        _parse_bool(unmod, f"{ep}.has_unmodelled_exemptions_or_perquisites")
        if unmod:
            blocked_reasons.append({"employer_id": eid, "code": "PERQUISITE_OR_EXEMPTION_NOT_MODELLED"})

        hra_old, hra_recv = ZERO, ZERO
        if "hra_details" in emp and emp["hra_details"] is not None:
            _check_keys(emp["hra_details"], HRA_REQUIRED, (), f"{ep}.hra_details")
            hra_old, hra_recv = _compute_hra_old(emp["hra_details"], gross, ep, cfg, max_chars)

        lta_info = _parse_lta(emp["lta_details"], gross, ep, max_chars, max_id_len) if ("lta_details" in emp and emp["lta_details"] is not None) else None
        grat_info = _parse_gratuity(emp["gratuity_details"], gross, ep, cfg, max_chars) if ("gratuity_details" in emp and emp["gratuity_details"] is not None) else None
        leave_info = _parse_leave_encashment(emp["leave_encashment_details"], gross, ep, cfg, max_chars) if ("leave_encashment_details" in emp and emp["leave_encashment_details"] is not None) else None
        cp_info = _parse_commuted_pension(emp["commuted_pension_details"], gross, ep, cfg, max_chars) if ("commuted_pension_details" in emp and emp["commuted_pension_details"] is not None) else None
        vrs_info = _parse_vrs(emp["vrs_details"], gross, ep, max_chars) if ("vrs_details" in emp and emp["vrs_details"] is not None) else None
        form16_info = _parse_form16(emp["form16_details"], gross, ep, max_chars, max_id_len) if ("form16_details" in emp and emp["form16_details"] is not None) else None
        emp_dates = _parse_emp_period(emp["employment_period"], ep) if ("employment_period" in emp and emp["employment_period"] is not None) else None

        receipts_sum = hra_recv + (lta_info["recv"] if lta_info else ZERO) + (grat_info["recv"] if grat_info else ZERO) + (leave_info["recv"] if leave_info else ZERO) + (cp_info["recv"] if cp_info else ZERO) + (vrs_info["recv"] if vrs_info else ZERO)
        if receipts_sum > gross:
            raise PackInputError("EXEMPT_RECEIPTS_EXCEED_GROSS", ep, "Combined salary exemption receipts exceed gross salary")

        parsed_emps.append(
            {
                "id": eid,
                "gross": gross,
                "pt": pt,
                "hra_old": hra_old,
                "lta": lta_info,
                "grat": grat_info,
                "leave": leave_info,
                "cp": cp_info,
                "vrs": vrs_info,
                "form16": form16_info,
                "dates": emp_dates,
            }
        )

    if blocked_reasons:
        return _envelope_blocked(
            "PERQUISITE_OR_EXEMPTION_NOT_MODELLED",
            blocked_reasons,
            "SAL-00",
            "R-SAL-02",
            "Unmodelled perquisites or exemptions",
        )

    # Check overlapping employment dates & multi-employer HRA warnings (finding, not error).
    fy_windows: list[tuple[str, date, date]] = []
    for e in parsed_emps:
        if e["dates"] is not None:
            f_dt, t_dt = e["dates"]
            if t_dt < fy_start or f_dt > fy_end:
                if e["gross"] > ZERO:
                    warnings.append({"code": "EMPLOYMENT_OUTSIDE_FY", "severity": "WARNING", "employer_id": e["id"], "message": "Employment period falls outside FY2025-26"})
            else:
                fy_windows.append((e["id"], max(f_dt, fy_start), min(t_dt, fy_end)))

    for i in range(len(fy_windows)):
        eid_a, s_a, e_a = fy_windows[i]
        for j in range(i + 1, len(fy_windows)):
            eid_b, s_b, e_b = fy_windows[j]
            if max(s_a, s_b) <= min(e_a, e_b):
                warnings.append({"code": "OVERLAPPING_EMPLOYMENT_DATES", "severity": "WARNING", "employer_ids": [eid_a, eid_b], "message": "Part-year or concurrent employers have overlapping dates within FY2025-26; verify per-employer exemptions"})

    hra_claim_emps = [e["id"] for e in parsed_emps if e["hra_old"] > ZERO]
    if len(hra_claim_emps) > 1:
        warnings.append({"code": "MULTI_EMPLOYER_HRA_CHECK", "severity": "WARNING", "employer_ids": hra_claim_emps, "message": "Multiple employers claimed HRA; verify rent payments do not double-count months"})

    # Resolve taxpayer-level LTA block check & potential split ambiguity.
    lta_max_journeys = _parse_int(_req_param(cfg, "lta_max_journeys_per_block"), "$params", 0, 10)
    lta_emps = [e for e in parsed_emps if e["lta"] is not None]
    lta_prior_max = max((e["lta"]["prior"] for e in lta_emps), default=0)
    if len({e["lta"]["prior"] for e in lta_emps}) > 1:
        raise PackInputError("INCONSISTENT_PRIOR_LTA", "$.salary_by_employer", "Conflicting prior LTA block counts across employers")
    rem_lta_slots = max(0, lta_max_journeys - lta_prior_max)
    claimed_lta_journeys = sum(e["lta"]["journeys"] for e in lta_emps if e["lta"]["within"] and e["lta"]["recv"] > ZERO)
    if claimed_lta_journeys > rem_lta_slots:
        if rem_lta_slots > 0:
            return _envelope_blocked(
                "LTA_BLOCK_SPLIT_REQUIRED",
                [{"code": "LTA_BLOCK_SPLIT_REQUIRED", "claimed_journeys": claimed_lta_journeys, "remaining_slots": rem_lta_slots}],
                "SAL-LTA-00",
                "R-SAL-05",
                "Cannot allocate lump-sum LTA across exceeded block journey count without per-journey split",
            )
        warnings.append({"code": "LTA_BLOCK_QUOTA_EXHAUSTED", "severity": "WARNING", "message": "Block-year LTA journey limit already exhausted by prior claims"})

    for e in parsed_emps:
        lta = e["lta"]
        if lta is None:
            e["lta_old"] = ZERO
        else:
            if lta["recv"] > ZERO:
                warnings.append({"code": "LTA_BLOCK_YEAR_CHECK_BY_USER", "severity": "WARNING", "employer_id": e["id"], "message": "Verify LTA prior journeys across the 4-calendar-year block (pack does not persist prior returns)"})
            if not lta["within"] or lta["journeys"] == 0 or rem_lta_slots == 0:
                e["lta_old"] = ZERO
            else:
                e["lta_old"] = _q(min(lta["recv"], lta["actual"], lta["limit"]))

    # Cumulative retirement ceilings across employers & prior years.
    grat_ceil = Decimal(str(_req_param(cfg, "gratuity_statutory_ceiling")))
    grat_priors = [e["grat"]["prior"] for e in parsed_emps if e["grat"] is not None]
    grat_prior = _resolve_prior_claim(grat_priors, "INCONSISTENT_PRIOR_GRATUITY", "$.salary_by_employer")
    grat_kept_list = _apply_cumulative_cap(
        [((e["grat"]["is_govt"], e["grat"]["raw_ex"]) if e["grat"] else (False, ZERO)) for e in parsed_emps],
        max(ZERO, grat_ceil - grat_prior),
    )

    leave_ceil = Decimal(str(_req_param(cfg, "leave_encashment_ceiling")))
    leave_priors = [e["leave"]["prior"] for e in parsed_emps if e["leave"] is not None]
    leave_prior = _resolve_prior_claim(leave_priors, "INCONSISTENT_PRIOR_LEAVE", "$.salary_by_employer")
    leave_kept_list = _apply_cumulative_cap(
        [((e["leave"]["is_govt"], e["leave"]["raw_ex"]) if e["leave"] else (False, ZERO)) for e in parsed_emps],
        max(ZERO, leave_ceil - leave_prior),
    )

    vrs_ceil = Decimal(str(_req_param(cfg, "vrs_statutory_ceiling")))
    vrs_kept_list = _apply_cumulative_cap(
        [((False, e["vrs"]["raw_ex"]) if e["vrs"] else (False, ZERO)) for e in parsed_emps],
        vrs_ceil,
    )

    for idx, e in enumerate(parsed_emps):
        e["grat_ex"] = grat_kept_list[idx]
        e["leave_ex"] = leave_kept_list[idx]
        e["cp_ex"] = e["cp"]["exempt"] if e["cp"] else ZERO
        e["vrs_ex"] = vrs_kept_list[idx]
        if e["leave"] is not None and not e["leave"]["on_ret"] and e["leave"]["recv"] > ZERO:
            warnings.append({"code": "LEAVE_ENCASHMENT_DURING_SERVICE_TAXABLE", "severity": "INFO", "employer_id": e["id"], "message": "Leave encashment received while in service is taxable under s.10(10AA)"})
        if e["vrs"] is not None and e["vrs"]["recv"] > ZERO and (not e["vrs"]["meets_2ba"] or e["vrs"]["prior_claimed"]):
            warnings.append({"code": "VRS_CONDITIONS_NOT_MET", "severity": "WARNING", "employer_id": e["id"], "message": "VRS exemption 0.00 because Rule 2BA or one-time lifetime check is false"})
        tot_ex_old = e["hra_old"] + e["lta_old"] + e["grat_ex"] + e["leave_ex"] + e["cp_ex"] + e["vrs_ex"]
        if tot_ex_old > e["gross"]:
            raise PackInputError("EXEMPTIONS_EXCEED_GROSS_SALARY", f"$.salary_by_employer[{idx}]", "Total exemptions exceed gross salary")

    total_gross = sum((e["gross"] for e in parsed_emps), ZERO)
    total_hra_old = sum((e["hra_old"] for e in parsed_emps), ZERO)
    total_lta_old = sum((e["lta_old"] for e in parsed_emps), ZERO)
    total_grat = sum((e["grat_ex"] for e in parsed_emps), ZERO)
    total_leave = sum((e["leave_ex"] for e in parsed_emps), ZERO)
    total_cp = sum((e["cp_ex"] for e in parsed_emps), ZERO)
    total_vrs = sum((e["vrs_ex"] for e in parsed_emps), ZERO)
    total_pt_paid = sum((e["pt"] for e in parsed_emps), ZERO)
    total_tds = sum((e["form16"]["tds"] for e in parsed_emps if e["form16"]), ZERO)

    # Read all regime flags explicitly so missing params fail closed on every code path.
    flags = {
        "NEW": {
            "hra": bool(_req_param(cfg, "hra_allowed_new")),
            "lta": bool(_req_param(cfg, "lta_allowed_new")),
            "gratuity": bool(_req_param(cfg, "gratuity_allowed_new")),
            "leave_encashment": bool(_req_param(cfg, "leave_encashment_allowed_new")),
            "commuted_pension": bool(_req_param(cfg, "commuted_pension_allowed_new")),
            "vrs": bool(_req_param(cfg, "vrs_allowed_new")),
            "professional_tax": bool(_req_param(cfg, "professional_tax_allowed_new")),
            "std_ded": Decimal(str(_req_param(cfg, "standard_deduction_new"))),
        },
        "OLD": {
            "hra": bool(_req_param(cfg, "hra_allowed_old")),
            "lta": bool(_req_param(cfg, "lta_allowed_old")),
            "gratuity": bool(_req_param(cfg, "gratuity_allowed_old")),
            "leave_encashment": bool(_req_param(cfg, "leave_encashment_allowed_old")),
            "commuted_pension": bool(_req_param(cfg, "commuted_pension_allowed_old")),
            "vrs": bool(_req_param(cfg, "vrs_allowed_old")),
            "professional_tax": bool(_req_param(cfg, "professional_tax_allowed_old")),
            "std_ded": Decimal(str(_req_param(cfg, "standard_deduction_old"))),
        },
    }
    pt_cap = Decimal(str(_req_param(cfg, "professional_tax_cap")))

    by_regime: dict[str, Any] = {}
    workings: list[dict[str, Any]] = []

    for reg in regimes:
        rf = flags[reg]
        hra_ex = total_hra_old if rf["hra"] else ZERO
        lta_ex = total_lta_old if rf["lta"] else ZERO
        grat_ex = total_grat if rf["gratuity"] else ZERO
        leave_ex = total_leave if rf["leave_encashment"] else ZERO
        cp_ex = total_cp if rf["commuted_pension"] else ZERO
        vrs_ex = total_vrs if rf["vrs"] else ZERO
        pt_allowed = min(total_pt_paid, pt_cap) if rf["professional_tax"] else ZERO
        std_cap = rf["std_ded"]

        total_s10 = _q(hra_ex + lta_ex + grat_ex + leave_ex + cp_ex + vrs_ex)
        gross_after_ex = _q(max(ZERO, total_gross - total_s10))
        std_ded = _q(min(gross_after_ex, std_cap))
        rem_after_std = _q(max(ZERO, gross_after_ex - std_ded))
        pt_ded = _q(min(rem_after_std, pt_allowed))
        net_sal = _q(max(ZERO, rem_after_std - pt_ded))

        if reg == "OLD" and total_hra_old > ZERO:
            warnings.append({"code": "HRA_EXEMPTION_RULE_2A_NEEDS_CA", "severity": "WARNING", "regime": reg, "message": "Rule 2A HRA exemption uses NEEDS_VERIFICATION parameters"})
        if reg == "OLD" and total_pt_paid > pt_cap:
            warnings.append({"code": "PROFESSIONAL_TAX_CLAMPED", "severity": "WARNING", "regime": reg, "message": "Professional tax capped at 2500.00"})
        if reg == "NEW" and (total_hra_old > ZERO or total_lta_old > ZERO or total_pt_paid > ZERO):
            warnings.append({"code": "NEW_REGIME_EXEMPTIONS_DISALLOWED", "severity": "INFO", "regime": reg, "message": "HRA, LTA, and professional tax are disallowed under NEW regime s.115BAC(1A)"})
        if gross_after_ex > ZERO and (std_cap + pt_allowed) > gross_after_ex:
            warnings.append({"code": "SALARY_DEDUCTIONS_CLAMPED_TO_ZERO", "severity": "INFO", "regime": reg, "message": "Section 16 deductions limited to gross salary after s.10 exemptions"})

        by_regime[reg] = {
            "gross_total": _fmt(total_gross),
            "hra_exempt": _fmt(hra_ex),
            "lta_exempt": _fmt(lta_ex),
            "gratuity_exempt": _fmt(grat_ex),
            "leave_encashment_exempt": _fmt(leave_ex),
            "commuted_pension_exempt": _fmt(cp_ex),
            "vrs_exempt": _fmt(vrs_ex),
            "total_s10_exempt": _fmt(total_s10),
            "gross_after_exemptions": _fmt(gross_after_ex),
            "standard_deduction": _fmt(std_ded),
            "professional_tax": _fmt(pt_ded),
            "salary_net": _fmt(net_sal),
            "heads": {"salary": {"net": _fmt(net_sal)}},
            "regime_availability": {
                "hra": rf["hra"],
                "lta": rf["lta"],
                "gratuity": rf["gratuity"],
                "leave_encashment": rf["leave_encashment"],
                "commuted_pension": rf["commuted_pension"],
                "vrs": rf["vrs"],
                "professional_tax": rf["professional_tax"],
                "standard_deduction_cap": _fmt(std_cap),
            },
        }
        workings.append(
            {
                "step": f"SAL-{reg}-01",
                "rule_id": "R-SAL-02",
                "text": f"{reg}: gross={_fmt(total_gross)}, s10_ex={_fmt(total_s10)} (hra={_fmt(hra_ex)}, lta={_fmt(lta_ex)}, grat={_fmt(grat_ex)}, leave={_fmt(leave_ex)}, cp={_fmt(cp_ex)}, vrs={_fmt(vrs_ex)}), std_ded={_fmt(std_ded)}, pt={_fmt(pt_ded)}, net={_fmt(net_sal)}",
                "values": {
                    "gross_total": _fmt(total_gross),
                    "hra_exempt": _fmt(hra_ex),
                    "lta_exempt": _fmt(lta_ex),
                    "gratuity_exempt": _fmt(grat_ex),
                    "leave_encashment_exempt": _fmt(leave_ex),
                    "commuted_pension_exempt": _fmt(cp_ex),
                    "vrs_exempt": _fmt(vrs_ex),
                    "total_s10_exempt": _fmt(total_s10),
                    "standard_deduction": _fmt(std_ded),
                    "professional_tax": _fmt(pt_ded),
                    "salary_net": _fmt(net_sal),
                },
            }
        )
        workings.append(
            {
                "step": f"SAL-{reg}-REGIME",
                "rule_id": "R-SAL-05..09",
                "text": (
                    f"{reg} eligibility: gratuity/leave/commuted_pension/vrs={'ALLOWED' if rf['gratuity'] else 'DISALLOWED'}; "
                    f"hra/lta/pt={'ALLOWED' if rf['hra'] else 'DISALLOWED_115BAC'}"
                ),
                "values": {k: str(v).lower() for k, v in rf.items() if isinstance(v, bool)},
            }
        )

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "results": {
            "regime_mode": reg_req,
            "employer_count": len(parsed_emps),
            "form16_tds_total": _fmt(total_tds),
            "by_regime": by_regime,
            "claims": {k: False for k in CLAIMS_KEYS},
        },
        "workings": workings,
        "warnings": warnings,
        "scope_blocked": [],
    }


def run(doc: Any, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Never raises on user input or missing parameters: converts PackInputError into INPUT_REJECTED."""
    try:
        return compute(doc, params=params)
    except PackInputError as exc:
        return _envelope_error(exc.code, exc.path, exc.message)


def run_json(raw: str | bytes, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse strict JSON and execute SALEXEMP_FY2526."""
    try:
        parsed = parse_strict_json(raw, cfg=params)
    except PackInputError as exc:
        return _envelope_error(exc.code, exc.path, exc.message)
    return run(parsed, params=params)


def from_return_input(return_input: dict[str, Any]) -> dict[str, Any]:
    """Adapt a RETURN_INPUT_V1 document to SALEXEMP_FY2526 input schema (pure, no I/O)."""
    if not isinstance(return_input, dict) or "period" not in return_input or "salary_by_employer" not in return_input:
        raise PackInputError("BAD_TYPE", "$", "Expected RETURN_INPUT_V1 dict")
    period = return_input["period"]
    fy = period.get("income_fy")
    period_str = f"FY{fy}" if isinstance(fy, str) and fy else ""
    reg_raw = return_input.get("regime", "NEW")
    sal_unknown = return_input.get("fact_status", {}).get("salary") == "UNKNOWN"
    rows: list[dict[str, Any]] = []
    for emp in return_input["salary_by_employer"]:
        gross = emp.get("gross_salary_before_standard_deduction")
        row: dict[str, Any] = {
            "id": emp["id"],
            "gross_salary_before_standard_deduction": "0.00" if gross is None else gross,
        }
        pt = emp.get("professional_tax")
        if pt is not None and Decimal(str(pt)) > ZERO:
            row["professional_tax_paid"] = pt
        hra_r = emp.get("hra_received") or "0.00"
        rent_p = emp.get("rent_paid") or "0.00"
        basic_da = emp.get("basic_plus_da") or "0.00"
        if Decimal(str(hra_r)) > ZERO or Decimal(str(rent_p)) > ZERO:
            row["hra_details"] = {
                "basic_plus_da": basic_da,
                "hra_received": hra_r,
                "rent_paid": rent_p,
                "is_metro": bool(emp.get("metro_city", False)),
            }
        lta_c = Decimal(str(emp.get("lta_claimed") or "0.00"))
        other_ex = Decimal(str(emp.get("other_exemptions") or "0.00"))
        if sal_unknown or gross is None or lta_c > ZERO or other_ex > ZERO:
            row["has_unmodelled_exemptions_or_perquisites"] = True
        rows.append(row)
    return {
        "period": period_str,
        "act": period.get("act", ""),
        "regime": "DUAL" if reg_raw == "BOTH" else reg_raw,
        "salary_by_employer": rows,
    }


def _age_category_from_return(return_input: dict[str, Any], cfg: dict[str, Any] | None = None) -> str:
    p = PARAMS if cfg is None else cfg
    dob = date.fromisoformat(return_input["taxpayer"]["dob"])
    fy_start = int(return_input["period"]["income_fy"].split("-")[0])
    period_end = date(fy_start + 1, int(_req_param(p, "fy_end_month")), int(_req_param(p, "fy_end_day")))
    ref_day = period_end + timedelta(days=1)
    age = ref_day.year - dob.year - ((ref_day.month, ref_day.day) < (dob.month, dob.day))
    if age >= int(_req_param(p, "super_senior_age_threshold")):
        return "SUPER_SENIOR"
    if age >= int(_req_param(p, "senior_age_threshold")):
        return "SENIOR"
    return "BELOW_60"


def _empty_ici_block(salary_net: str) -> dict[str, Any]:
    return {
        "heads": {
            "salary": {"net": salary_net},
            "house_property": {"net": "0.00"},
            "business_profession": {"net": "0.00", "speculative_net": "0.00"},
            "capital_gains": {"normal_rate": "0.00", "special": []},
            "other_sources": {"normal_rate": "0.00", "special": []},
        },
        "set_off": {"applied": {}, "carry_forward_out": {}},
        "deductions": {"chapter_via_allowed": "0.00", "by_section": {}},
        "exempt_income_for_rate": {"agricultural": "0.00"},
    }


def to_ici_part(result: dict[str, Any], return_input: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build ICI 0.1.0 salary head fragment, or full ICI 0.1 document when return_input is supplied."""
    if not isinstance(result, dict) or result.get("status") != "CALCULATED_UNAPPROVED":
        raise PackInputError("RESULT_NOT_CALCULATED", "$.status", "Cannot convert non-calculated result to ICI 0.1")
    res = result["results"]
    mode = res["regime_mode"]
    by_reg = res["by_regime"]

    if return_input is None:
        if mode == "DUAL":
            return {"by_regime": {reg: {"heads": by_reg[reg]["heads"]} for reg in ("NEW", "OLD")}}
        return {"regime": mode, "heads": by_reg[mode]["heads"]}

    cfg = PARAMS if params is None else params
    tp = return_input["taxpayer"]
    cr = return_input["credits"]
    base: dict[str, Any] = {
        "ici_version": "0.1",
        "period": dict(return_input["period"]),
        "taxpayer": {
            "type": tp["type"],
            "residency": tp["residency"],
            "dob": tp["dob"],
            "age_category": _age_category_from_return(return_input, cfg),
        },
        "credits": {
            "tds": cr["tds"] or "0.00",
            "tcs": cr["tcs"] or "0.00",
            "advance_tax": cr["advance_tax"] or "0.00",
            "self_assessment_tax": cr["self_assessment_tax"] or "0.00",
        },
    }
    if mode == "DUAL":
        base["by_regime"] = {
            reg: _empty_ici_block(by_reg[reg]["heads"]["salary"]["net"])
            for reg in ("NEW", "OLD")
        }
    else:
        base["regime"] = mode
        base.update(_empty_ici_block(by_reg[mode]["heads"]["salary"]["net"]))
    return base
