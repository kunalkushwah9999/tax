"""Pure stdlib COMPLIANCE_FY2526 reference model (DRAFT_UNAPPROVED).

Computes FY2025-26 (AY2026-27) ITA 1961 compliance interest (ss. 234A, 234B,
234C, 244A) and late fee (s. 234F) under Rule 119A rounding (fraction of a
month = full month; principal base floored down to multiple of Rs 100), using
exact Fraction / Decimal arithmetic with zero floats.
"""

from __future__ import annotations

import calendar
import copy
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
import json
from pathlib import Path
import re
from typing import Any


PACK_DIR = Path(__file__).resolve().parent
DEFAULT_PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
PACK_ID = "COMPLIANCE_FY2526"
PACK_VERSION = "0.1.0"

TOP_KEYS = frozenset(
    {
        "period",
        "act",
        "regime",
        "total_income",
        "assessed_tax",
        "tds",
        "tcs",
        "relief_89_90",
        "payments",
        "due_date",
        "filing_date",
        "taxpayer",
        "is_presumptive_44ad_or_44ada",
        "capital_gains_events",
        "mandatory_return_trigger",
        "refund_issue_date",
        "readings",
        "missing_tax_details",
    }
)
TAXPAYER_KEYS = frozenset({"taxpayer_type", "residency", "age_category", "has_business_profession"})
PAYMENT_KEYS = frozenset({"kind", "date", "amount"})
CG_EVENT_KEYS = frozenset({"date", "tax_attributable"})
READING_KEYS = frozenset({"RD-COMP-01", "RD-COMP-02"})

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


class ComplianceError(Exception):
    """Domain validation or parameter lookup failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_params(params_path: Path = DEFAULT_PARAMS_PATH) -> dict[str, Any]:
    """Load default FY2025-26 parameter bundle from disk."""
    with params_path.open("r", encoding="utf-8") as fh:
        return json.load(fh, parse_float=Decimal)


def _get_param(params_doc: Any, param_id: str) -> Any:
    if not isinstance(params_doc, dict) or not isinstance(params_doc.get("parameters"), dict):
        raise ComplianceError("MISSING_PARAMETER", f"Missing parameter bundle for {param_id}")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or "value" not in entry:
        raise ComplianceError("MISSING_PARAMETER", f"Missing required parameter: {param_id}")
    return entry["value"]


def _get_param_allowed(params_doc: Any, param_id: str) -> set[str]:
    _ = _get_param(params_doc, param_id)
    entry = params_doc["parameters"][param_id]
    allowed = entry.get("allowed_values")
    if not isinstance(allowed, list):
        raise ComplianceError("MISSING_PARAMETER", f"Missing allowed_values for {param_id}")
    return set(allowed)


def _dec_str(dec: Decimal) -> str:
    q = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q == Decimal("0.00"):
        return "0.00"
    return f"{q:.2f}"


def _frac_to_dec(f: Fraction) -> Decimal:
    sign = -1 if f < 0 else 1
    af = -f if sign < 0 else f
    scaled = af.numerator * 100
    quot, rem = divmod(scaled, af.denominator)
    if 2 * rem >= af.denominator:
        quot += 1
    return (Decimal(sign * quot) / Decimal(100)).quantize(Decimal("0.01"))


def _floor_to_step_frac(val: Fraction, step_rs: Fraction) -> Fraction:
    """Rule 119A downward truncation to whole multiples of step_rs (100 INR)."""
    if val <= 0:
        return Fraction(0)
    k = val // step_rs
    return k * step_rs


def _parse_money(value: Any, field: str, max_digits: int, max_abs: Fraction) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, str):
        raise ComplianceError("INVALID_MONEY_TYPE", f"Field '{field}' must be a decimal string.")
    if not value or len(value) > max_digits or not value.isascii():
        raise ComplianceError("INVALID_MONEY_FORMAT", f"Field '{field}' violates length/ASCII constraints.")
    if value == "-0.00" or value.startswith("-"):
        raise ComplianceError("NEGATIVE_OR_SIGNED_ZERO_MONEY", f"Field '{field}' cannot be negative or -0.00.")
    if not MONEY_RE.fullmatch(value):
        raise ComplianceError("INVALID_MONEY_FORMAT", f"Field '{field}' must match exact 2-decimal format.")
    try:
        dec = Decimal(value)
    except InvalidOperation as exc:
        raise ComplianceError("INVALID_MONEY_FORMAT", f"Invalid decimal in '{field}'.") from exc
    frac = Fraction(dec)
    if frac > max_abs:
        raise ComplianceError("AMOUNT_EXCEEDS_MAX", f"Field '{field}' exceeds maximum limit.")
    return frac


def _parse_rate(value: Any, param_id: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, str) or not value.isascii():
        raise ComplianceError("INVALID_RATE_PARAM", f"Invalid rate parameter: {param_id}")
    try:
        dec = Decimal(value)
    except InvalidOperation as exc:
        raise ComplianceError("INVALID_RATE_PARAM", f"Invalid rate decimal in {param_id}") from exc
    frac = Fraction(dec)
    if frac < 0:
        raise ComplianceError("INVALID_RATE_PARAM", f"Negative rate in {param_id}")
    return frac


def _parse_date(value: Any, field: str) -> date:
    if not isinstance(value, str) or not value.isascii() or not ISO_DATE_RE.fullmatch(value):
        raise ComplianceError("INVALID_DATE", f"Field '{field}' must be YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ComplianceError("INVALID_DATE", f"Calendar date invalid in '{field}': {value}") from exc


def _add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    mo = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(y, mo)[1])
    return date(y, mo, day)


def _rule_119a_months(base_excl: date, target_incl: date) -> int:
    """Exact Rule 119A count of months or parts of months strictly after base_excl up to target_incl."""
    if target_incl <= base_excl:
        return 0
    months = (target_incl.year - base_excl.year) * 12 + (target_incl.month - base_excl.month)
    if _add_months(base_excl, months) < target_incl:
        months += 1
    return max(1, months)


def _blocked(reasons: list[str], message: str) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "draft_label": "DRAFT_UNAPPROVED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "reason_codes": list(reasons),
        "warnings": [],
        "error": message,
        "order_dependent": False,
        "alternative_total": {},
        "claims": dict(CLAIMS_FALSE),
        "results": None,
    }


def _check_depth(node: Any, max_depth: int, depth: int = 1) -> None:
    if depth > max_depth:
        raise ComplianceError("JSON_DEPTH_EXCEEDED", "Payload exceeds max JSON depth.")
    if isinstance(node, dict):
        for v in node.values():
            _check_depth(v, max_depth, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _check_depth(item, max_depth, depth + 1)


def _reject_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ComplianceError("DUPLICATE_KEY", f"Duplicate JSON key: {k}")
        out[k] = v
    return out


def _reject_float(_val: str) -> Any:
    raise ComplianceError("FLOAT_NOT_ALLOWED", "JSON float literals are forbidden.")


def _reject_const(_val: str) -> Any:
    raise ComplianceError("NON_FINITE_NUMBER", "NaN/Infinity literals forbidden.")


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Compute ss. 234A, 234B, 234C, 234F, and 244A compliance amounts."""
    try:
        pdoc = load_params() if params is None else params
        exp_period = _get_param(pdoc, "P_EXPECTED_PERIOD")
        exp_act = _get_param(pdoc, "P_EXPECTED_ACT")
        allowed_regimes = set(_get_param(pdoc, "P_ALLOWED_REGIMES"))
        ay_start = _parse_date(_get_param(pdoc, "L_AY_START_DATE"), "L_AY_START_DATE")
        fy_end = _parse_date(_get_param(pdoc, "L_FY_END_DATE"), "L_FY_END_DATE")
        base_step = Fraction(Decimal(_get_param(pdoc, "L_RULE_119A_BASE_STEP")))
        r234a = _parse_rate(_get_param(pdoc, "L_234A_MONTHLY_RATE"), "L_234A_MONTHLY_RATE")
        r234b = _parse_rate(_get_param(pdoc, "L_234B_MONTHLY_RATE"), "L_234B_MONTHLY_RATE")
        b_safe_ratio = _parse_rate(_get_param(pdoc, "L_234B_SAFE_THRESHOLD_RATIO"), "L_234B_SAFE_THRESHOLD_RATIO")
        adv_min_liab = Fraction(Decimal(_get_param(pdoc, "L_ADVANCE_TAX_MIN_LIABILITY")))
        r234c = _parse_rate(_get_param(pdoc, "L_234C_MONTHLY_RATE"), "L_234C_MONTHLY_RATE")
        sched_std = _get_param(pdoc, "L_234C_SCHEDULE_STANDARD")
        sched_pres = _get_param(pdoc, "L_234C_SCHEDULE_PRESUMPTIVE")
        fee_low_lim = Fraction(Decimal(_get_param(pdoc, "L_234F_FEE_LOW_INCOME_LIMIT")))
        fee_low = Fraction(Decimal(_get_param(pdoc, "L_234F_FEE_LOW_AMOUNT")))
        fee_high = Fraction(Decimal(_get_param(pdoc, "L_234F_FEE_HIGH_AMOUNT")))
        bel_map = _get_param(pdoc, "L_BASIC_EXEMPTION_BY_REGIME_AGE")
        r244a = _parse_rate(_get_param(pdoc, "L_244A_MONTHLY_RATE"), "L_244A_MONTHLY_RATE")
        min_ref_ratio = _parse_rate(_get_param(pdoc, "L_244A_MIN_REFUND_RATIO"), "L_244A_MIN_REFUND_RATIO")
        def_rd01 = _get_param(pdoc, "RD-COMP-01")
        def_rd02 = _get_param(pdoc, "RD-COMP-02")
        max_abs = Fraction(Decimal(_get_param(pdoc, "P_MAX_ABS_AMOUNT")))
        max_digits = _get_param(pdoc, "P_MAX_DIGIT_CHARS")
        _ = _get_param(pdoc, "P_MONEY_QUANTUM")
        _ = _get_param(pdoc, "P_MAX_INPUT_BYTES")
        _ = _get_param(pdoc, "P_MAX_JSON_DEPTH")
    except ComplianceError as exc:
        return _blocked([exc.code], exc.message)
    except Exception as exc:
        return _blocked(["INVALID_PARAMETER_SCHEMA"], f"Parameter schema failure: {exc}")

    if not isinstance(doc, dict):
        return _blocked(["ROOT_MUST_BE_OBJECT"], "Input must be a JSON object.")

    extra = sorted(set(doc.keys()) - TOP_KEYS)
    if extra:
        return _blocked(["UNKNOWN_KEYS"], f"Unknown input keys: {', '.join(extra)}")

    if doc.get("missing_tax_details") is True:
        return _blocked(["UPSTREAM_TAX_INPUT_MISSING"], "Assessed tax details missing.")

    for req in ("period", "act", "regime", "total_income", "assessed_tax", "tds", "tcs", "payments", "due_date", "filing_date"):
        if req not in doc:
            return _blocked(["MISSING_REQUIRED_FIELD"], f"Missing required field: {req}")

    if doc.get("period") != exp_period:
        return _blocked(["UNSUPPORTED_PERIOD"], f"Expected period {exp_period}.")
    if doc.get("act") != exp_act:
        return _blocked(["UNSUPPORTED_ACT"], f"Expected act {exp_act}.")
    regime = doc.get("regime")
    if not isinstance(regime, str) or regime not in allowed_regimes:
        return _blocked(["INVALID_REGIME"], f"Regime must be in {sorted(allowed_regimes)}.")

    # Taxpayer profile
    tp_residency = "ROR"
    tp_age = "BELOW_60"
    tp_has_biz = False
    if doc.get("taxpayer") is not None:
        tp = doc["taxpayer"]
        if not isinstance(tp, dict):
            return _blocked(["INVALID_TAXPAYER"], "taxpayer must be an object.")
        ext_tp = sorted(set(tp.keys()) - TAXPAYER_KEYS)
        if ext_tp:
            return _blocked(["UNKNOWN_TAXPAYER_KEYS"], f"Unknown taxpayer keys: {', '.join(ext_tp)}")
        if tp.get("taxpayer_type", "INDIVIDUAL") != "INDIVIDUAL":
            return _blocked(["UNSUPPORTED_TAXPAYER_TYPE"], "INDIVIDUAL only.")
        tp_residency = tp.get("residency", "ROR")
        if tp_residency not in ("ROR", "RNOR", "NON_RESIDENT"):
            return _blocked(["INVALID_RESIDENCY"], "Invalid residency.")
        tp_age = tp.get("age_category", "BELOW_60")
        if tp_age not in ("BELOW_60", "SENIOR", "SUPER_SENIOR"):
            return _blocked(["INVALID_AGE_CATEGORY"], "Invalid age category.")
        has_b = tp.get("has_business_profession", False)
        if not isinstance(has_b, bool):
            return _blocked(["INVALID_TAXPAYER"], "has_business_profession must be boolean.")
        tp_has_biz = has_b

    try:
        total_income = _parse_money(doc["total_income"], "total_income", max_digits, max_abs)
        assessed_tax = _parse_money(doc["assessed_tax"], "assessed_tax", max_digits, max_abs)
        tds = _parse_money(doc["tds"], "tds", max_digits, max_abs)
        tcs = _parse_money(doc["tcs"], "tcs", max_digits, max_abs)
        relief_89 = _parse_money(doc.get("relief_89_90", "0.00"), "relief_89_90", max_digits, max_abs)
        due_date = _parse_date(doc["due_date"], "due_date")
        filing_date = _parse_date(doc["filing_date"], "filing_date")

        refund_issue_date: date | None = None
        if doc.get("refund_issue_date") is not None:
            refund_issue_date = _parse_date(doc["refund_issue_date"], "refund_issue_date")

        raw_pays = doc["payments"]
        if not isinstance(raw_pays, list):
            return _blocked(["INVALID_PAYMENTS"], "payments must be a list.")
        payments: list[tuple[date, str, Fraction]] = []
        for idx, item in enumerate(raw_pays):
            if not isinstance(item, dict):
                return _blocked(["INVALID_PAYMENT_ENTRY"], f"payments[{idx}] must be object.")
            ext_p = sorted(set(item.keys()) - PAYMENT_KEYS)
            if ext_p or any(k not in item for k in ("kind", "date", "amount")):
                return _blocked(["INVALID_PAYMENT_ENTRY"], f"payments[{idx}] must have kind, date, amount.")
            kind = item["kind"]
            if kind not in ("ADVANCE_TAX", "SELF_ASSESSMENT"):
                return _blocked(["INVALID_PAYMENT_KIND"], f"Unknown payment kind: {kind}")
            pdate = _parse_date(item["date"], f"payments[{idx}].date")
            pamt = _parse_money(item["amount"], f"payments[{idx}].amount", max_digits, max_abs)
            payments.append((pdate, kind, pamt))
        payments.sort(key=lambda x: (x[0], x[1], x[2]))

        cg_events: list[tuple[date, Fraction]] = []
        if doc.get("capital_gains_events") is not None:
            raw_cgs = doc["capital_gains_events"]
            if not isinstance(raw_cgs, list):
                return _blocked(["INVALID_CG_EVENTS"], "capital_gains_events must be a list.")
            for idx, ev in enumerate(raw_cgs):
                if not isinstance(ev, dict):
                    return _blocked(["INVALID_CG_EVENTS"], f"capital_gains_events[{idx}] must be object.")
                ext_c = sorted(set(ev.keys()) - CG_EVENT_KEYS)
                if ext_c or "date" not in ev or "tax_attributable" not in ev:
                    return _blocked(["INVALID_CG_EVENTS"], "CG event needs date and tax_attributable.")
                edate = _parse_date(ev["date"], f"capital_gains_events[{idx}].date")
                eamt = _parse_money(ev["tax_attributable"], f"capital_gains_events[{idx}].tax_attributable", max_digits, max_abs)
                cg_events.append((edate, eamt))
            cg_events.sort()
    except ComplianceError as exc:
        return _blocked([exc.code], exc.message)

    is_pres = doc.get("is_presumptive_44ad_or_44ada", False)
    mand_trigger = doc.get("mandatory_return_trigger", False)
    if not isinstance(is_pres, bool) or not isinstance(mand_trigger, bool):
        return _blocked(["INVALID_BOOLEAN_FLAG"], "Flags must be booleans.")

    # Resolve readings
    merged_readings = {"RD-COMP-01": def_rd01, "RD-COMP-02": def_rd02}
    for src in (doc.get("readings"), readings):
        if src is not None:
            if not isinstance(src, dict):
                return _blocked(["INVALID_READINGS"], "readings must be an object.")
            ext_r = sorted(set(src.keys()) - READING_KEYS)
            if ext_r:
                return _blocked(["UNKNOWN_READING_KEY"], f"Unknown reading keys: {', '.join(ext_r)}")
            for rk, rv in src.items():
                if not isinstance(rv, str):
                    return _blocked(["INVALID_READING_VALUE"], "Reading value must be string.")
                merged_readings[rk] = rv

    try:
        if merged_readings["RD-COMP-01"] not in _get_param_allowed(pdoc, "RD-COMP-01"):
            return _blocked(["INVALID_READING_VALUE"], "Unsupported RD-COMP-01.")
        if merged_readings["RD-COMP-02"] not in _get_param_allowed(pdoc, "RD-COMP-02"):
            return _blocked(["INVALID_READING_VALUE"], "Unsupported RD-COMP-02.")
    except ComplianceError as exc:
        return _blocked([exc.code], exc.message)

    # Core derived metrics
    net_after_tds = max(Fraction(0), assessed_tax - tds - tcs - relief_89)
    total_adv_fy = sum((amt for d, k, amt in payments if k == "ADVANCE_TAX" and d <= fy_end), Fraction(0))
    total_sat = sum((amt for _d, k, amt in payments if k == "SELF_ASSESSMENT"), Fraction(0))
    total_all_payments = tds + tcs + relief_89 + sum((amt for _d, _k, amt in payments), Fraction(0))

    senior_exempt = tp_residency == "ROR" and tp_age in ("SENIOR", "SUPER_SENIOR") and not tp_has_biz
    adv_liable = (not senior_exempt) and (net_after_tds >= adv_min_liab)

    # 1. Section 234A
    def _calc_234a(mode_01: str) -> tuple[Fraction, int, Fraction]:
        if filing_date <= due_date:
            return Fraction(0), 0, Fraction(0)
        adv_and_tds = tds + tcs + relief_89 + sum((amt for d, k, amt in payments if k == "ADVANCE_TAX" and d <= fy_end), Fraction(0))
        sat_by_due = sum((amt for d, k, amt in payments if k == "SELF_ASSESSMENT" and d <= due_date), Fraction(0))
        if mode_01 == "REDUCE_ONLY_SAT_BY_DUE_DATE":
            principal = max(Fraction(0), assessed_tax - adv_and_tds - sat_by_due)
            months = _rule_119a_months(due_date, filing_date)
            base_100 = _floor_to_step_frac(principal, base_step)
            return base_100 * r234a * months, months, base_100
        # STOP_CLOCK_ON_SAT_DATE (SC Prannoy Roy): step intervals over SAT dates between due_date and filing_date
        post_due_sats = sorted([(d, amt) for d, k, amt in payments if k == "SELF_ASSESSMENT" and due_date < d < filing_date])
        unpaid = max(Fraction(0), assessed_tax - adv_and_tds - sat_by_due)
        total_int = Fraction(0)
        cursor_excl = due_date
        first_base = _floor_to_step_frac(unpaid, base_step)
        for sdate, samt in post_due_sats:
            if unpaid <= 0:
                break
            m_seg = _rule_119a_months(cursor_excl, sdate)
            seg_base = _floor_to_step_frac(unpaid, base_step)
            total_int += seg_base * r234a * m_seg
            unpaid = max(Fraction(0), unpaid - samt)
            # Subsequent months start after end of sdate's counted anniversary window
            cursor_excl = _add_months(cursor_excl, m_seg)
        if unpaid > 0 and filing_date > cursor_excl:
            m_tail = _rule_119a_months(cursor_excl, filing_date)
            total_int += _floor_to_step_frac(unpaid, base_step) * r234a * m_tail
        return total_int, _rule_119a_months(due_date, filing_date), first_base

    # 2. Section 234B
    def _calc_234b() -> tuple[Fraction, int, Fraction]:
        if not adv_liable or net_after_tds <= 0:
            return Fraction(0), 0, Fraction(0)
        if total_adv_fy >= net_after_tds * b_safe_ratio:
            return Fraction(0), 0, Fraction(0)
        base_start_excl = ay_start - timedelta(days=1)
        end_dt = filing_date
        if end_dt <= base_start_excl:
            return Fraction(0), 0, Fraction(0)
        shortfall = max(Fraction(0), net_after_tds - total_adv_fy)
        initial_base = _floor_to_step_frac(shortfall, base_step)
        sat_post_mar = sorted([(d, amt) for d, k, amt in payments if k == "SELF_ASSESSMENT" and ay_start <= d < end_dt])
        if not sat_post_mar:
            months = _rule_119a_months(base_start_excl, end_dt)
            return initial_base * r234b * months, months, initial_base

        total_int = Fraction(0)
        cursor_excl = base_start_excl
        cur_shortfall = shortfall
        for sdate, samt in sat_post_mar:
            if cur_shortfall <= 0:
                break
            if sdate > cursor_excl:
                m_seg = _rule_119a_months(cursor_excl, sdate)
                total_int += _floor_to_step_frac(cur_shortfall, base_step) * r234b * m_seg
                cursor_excl = _add_months(cursor_excl, m_seg)
            cur_shortfall = max(Fraction(0), cur_shortfall - samt)
        if cur_shortfall > 0 and end_dt > cursor_excl:
            m_tail = _rule_119a_months(cursor_excl, end_dt)
            total_int += _floor_to_step_frac(cur_shortfall, base_step) * r234b * m_tail
        return total_int, _rule_119a_months(base_start_excl, end_dt), initial_base

    # 3. Section 234C (standard or presumptive schedule + optional First Proviso CG event relaxation)
    def _calc_234c() -> tuple[Fraction, list[dict[str, Any]]]:
        if not adv_liable or net_after_tds <= 0:
            return Fraction(0), []
        sched = sched_pres if is_pres else sched_std
        total_cg_tax = sum((amt for _d, amt in cg_events), Fraction(0))
        cg_tax_paid_by_mar31 = max(Fraction(0), total_adv_fy - max(Fraction(0), net_after_tds - total_cg_tax))
        proviso_eligible = bool(cg_events) and (cg_tax_paid_by_mar31 >= total_cg_tax)

        total_int = Fraction(0)
        breakdown: list[dict[str, Any]] = []
        for idx, row in enumerate(sched):
            inst_date = _parse_date(row["due_date"], f"schedule[{idx}].due_date")
            target_r = Fraction(Decimal(row["cum_target_ratio"]))
            safe_r = Fraction(Decimal(row["safe_harbor_ratio"]))
            months = int(row["months"])
            # Under s.234C(1) First Proviso, CG events occurring STRICTLY after inst_date are excluded from that installment's base
            later_cg_tax = sum((amt for ev_d, amt in cg_events if ev_d > inst_date), Fraction(0)) if proviso_eligible else Fraction(0)
            liab_for_inst = max(Fraction(0), net_after_tds - later_cg_tax)

            paid_by_inst = sum((amt for pd, k, amt in payments if k == "ADVANCE_TAX" and pd <= inst_date), Fraction(0))
            required_target = liab_for_inst * target_r
            required_safe = liab_for_inst * safe_r
            if paid_by_inst >= required_safe:
                shortfall = Fraction(0)
            else:
                shortfall = max(Fraction(0), required_target - paid_by_inst)
            base_100 = _floor_to_step_frac(shortfall, base_step)
            inst_int = base_100 * r234c * months
            total_int += inst_int
            breakdown.append(
                {
                    "due_date": row["due_date"],
                    "months": months,
                    "target_ratio": row["cum_target_ratio"],
                    "safe_harbor_ratio": row["safe_harbor_ratio"],
                    "paid_cumulative": _dec_str(_frac_to_dec(paid_by_inst)),
                    "shortfall_raw": _dec_str(_frac_to_dec(shortfall)),
                    "base_rounded_100": _dec_str(_frac_to_dec(base_100)),
                    "interest": _dec_str(_frac_to_dec(inst_int)),
                }
            )
        return total_int, breakdown

    # 4. Section 234F
    def _calc_234f(mode_02: str) -> Fraction:
        if filing_date <= due_date:
            return Fraction(0)
        bel_str = bel_map[regime][tp_age]
        bel = Fraction(Decimal(bel_str))
        if mode_02 == "EXEMPT_BELOW_BASIC_EXEMPTION" and total_income <= bel and not mand_trigger:
            return Fraction(0)
        return fee_low if total_income <= fee_low_lim else fee_high

    # 5. Section 244A Refund Interest
    def _calc_244a() -> tuple[Fraction, int, str]:
        excess_refund = max(Fraction(0), total_all_payments - assessed_tax)
        if excess_refund <= 0:
            return Fraction(0), 0, "NO_REFUND"
        if refund_issue_date is None:
            return Fraction(0), 0, "REFUND_ISSUE_DATE_NOT_SUPPLIED"
        if assessed_tax > 0 and excess_refund < assessed_tax * min_ref_ratio:
            return Fraction(0), 0, "REFUND_BELOW_10_PERCENT_THRESHOLD"
        start_excl = (ay_start - timedelta(days=1)) if filing_date <= due_date else (filing_date - timedelta(days=1))
        if refund_issue_date <= start_excl:
            return Fraction(0), 0, "REFUND_ISSUED_BEFORE_START"
        m244 = _rule_119a_months(start_excl, refund_issue_date)
        base_100 = _floor_to_step_frac(excess_refund, base_step)
        return base_100 * r244a * m244, m244, "CALCULATED"

    rd01 = merged_readings["RD-COMP-01"]
    rd02 = merged_readings["RD-COMP-02"]

    int_234a, m_234a, base_234a = _calc_234a(rd01)
    int_234b, m_234b, base_234b = _calc_234b()
    int_234c, c_breakdown = _calc_234c()
    fee_234f = _calc_234f(rd02)
    int_244a, m_244a, ref_note = _calc_244a()

    total_comp = int_234a + int_234b + int_234c + fee_234f

    # ADR-011 alternatives
    alt_totals: dict[str, str] = {}
    warnings: list[str] = []
    other_01 = "STOP_CLOCK_ON_SAT_DATE" if rd01 == "REDUCE_ONLY_SAT_BY_DUE_DATE" else "REDUCE_ONLY_SAT_BY_DUE_DATE"
    alt_234a, _, _ = _calc_234a(other_01)
    if _frac_to_dec(alt_234a) != _frac_to_dec(int_234a):
        alt_totals[f"COMPLIANCE:RD-COMP-01={other_01}"] = _dec_str(_frac_to_dec(alt_234a + int_234b + int_234c + fee_234f))
        warnings.append("ORDER_DEPENDENT: s.234A SAT paid between due_date and filing_date evaluated under RD-COMP-01.")

    other_02 = "CHARGE_ON_VOLUNTARY_FILING" if rd02 == "EXEMPT_BELOW_BASIC_EXEMPTION" else "EXEMPT_BELOW_BASIC_EXEMPTION"
    alt_234f = _calc_234f(other_02)
    if _frac_to_dec(alt_234f) != _frac_to_dec(fee_234f):
        alt_totals[f"COMPLIANCE:RD-COMP-02={other_02}"] = _dec_str(_frac_to_dec(int_234a + int_234b + int_234c + alt_234f))
        warnings.append("ORDER_DEPENDENT: Late filing below basic exemption threshold evaluated under RD-COMP-02.")

    reason_codes = ["COMPLIANCE_COMPUTED"]
    if senior_exempt:
        reason_codes.append("SENIOR_CITIZEN_207_EXEMPT")
    elif not adv_liable:
        reason_codes.append("BELOW_10000_ADVANCE_TAX_EXEMPT")
    if filing_date <= due_date:
        reason_codes.append("FILED_ON_OR_BEFORE_DUE_DATE")
    else:
        reason_codes.append("BELATED_FILING_234A_234F_APPLICABLE")
    if ref_note == "REFUND_ISSUE_DATE_NOT_SUPPLIED":
        reason_codes.append("REFUND_ISSUE_DATE_NOT_SUPPLIED")
    if alt_totals:
        reason_codes.append("ORDER_DEPENDENT")

    net_balance_before_comp = assessed_tax - total_all_payments
    total_payable_with_comp = max(Fraction(0), net_balance_before_comp) + total_comp - (min(Fraction(0), -net_balance_before_comp) if net_balance_before_comp < 0 else Fraction(0))
    # Net amount still due from taxpayer if net_balance + total_comp > 0, else 0.00
    gross_due = assessed_tax + total_comp - total_all_payments
    net_due_dec = _frac_to_dec(max(Fraction(0), gross_due))
    net_refund_dec = _frac_to_dec(max(Fraction(0), -gross_due + int_244a))

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "draft_label": "DRAFT_UNAPPROVED",
        "period": exp_period,
        "act": exp_act,
        "regime": regime,
        "reason_codes": reason_codes,
        "warnings": warnings,
        "order_dependent": bool(alt_totals),
        "alternative_total": alt_totals,
        "readings_used": merged_readings,
        "claims": dict(CLAIMS_FALSE),
        "results": {
            "net_tax_after_tds_tcs": _dec_str(_frac_to_dec(net_after_tds)),
            "advance_tax_paid_fy": _dec_str(_frac_to_dec(total_adv_fy)),
            "self_assessment_tax_paid": _dec_str(_frac_to_dec(total_sat)),
            "advance_tax_applicable": adv_liable,
            "senior_citizen_207_exempt": senior_exempt,
            "months_234a": m_234a,
            "base_234a_rounded_100": _dec_str(_frac_to_dec(base_234a)),
            "interest_234a": _dec_str(_frac_to_dec(int_234a)),
            "months_234b": m_234b,
            "base_234b_rounded_100": _dec_str(_frac_to_dec(base_234b)),
            "interest_234b": _dec_str(_frac_to_dec(int_234b)),
            "interest_234c": _dec_str(_frac_to_dec(int_234c)),
            "schedule_234c_breakdown": c_breakdown,
            "fee_234f": _dec_str(_frac_to_dec(fee_234f)),
            "total_interest_and_fee": _dec_str(_frac_to_dec(total_comp)),
            "months_244a": m_244a,
            "interest_244a": _dec_str(_frac_to_dec(int_244a)),
            "refund_244a_status": ref_note,
            "total_payable_with_compliance": _dec_str(net_due_dec),
            "net_refund_with_interest": _dec_str(net_refund_dec),
            "workings": [
                {"step": "234A", "months": m_234a, "base_100": _dec_str(_frac_to_dec(base_234a)), "interest": _dec_str(_frac_to_dec(int_234a))},
                {"step": "234B", "applicable": adv_liable, "months": m_234b, "base_100": _dec_str(_frac_to_dec(base_234b)), "interest": _dec_str(_frac_to_dec(int_234b))},
                {"step": "234C", "applicable": adv_liable, "interest": _dec_str(_frac_to_dec(int_234c)), "installments": c_breakdown},
                {"step": "234F", "fee": _dec_str(_frac_to_dec(fee_234f))},
                {"step": "244A", "months": m_244a, "interest": _dec_str(_frac_to_dec(int_244a)), "note": ref_note},
            ],
        },
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Alias for run()."""
    return run(doc, params=params, readings=readings)


def run_json(raw_json: str, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Strictly parse JSON string before calling run()."""
    try:
        pdoc = load_params() if params is None else params
        max_bytes = _get_param(pdoc, "P_MAX_INPUT_BYTES")
        max_depth = _get_param(pdoc, "P_MAX_JSON_DEPTH")
    except ComplianceError as exc:
        return _blocked([exc.code], exc.message)

    if not isinstance(raw_json, str) or not raw_json.strip():
        return _blocked(["EMPTY_OR_NON_STRING_JSON"], "JSON payload must be non-empty string.")
    if len(raw_json.encode("utf-8")) > max_bytes:
        return _blocked(["PAYLOAD_TOO_LARGE"], "JSON exceeds P_MAX_INPUT_BYTES.")

    try:
        parsed = json.loads(
            raw_json,
            object_pairs_hook=_reject_dups,
            parse_float=_reject_float,
            parse_constant=_reject_const,
        )
        _check_depth(parsed, max_depth)
    except ComplianceError as exc:
        return _blocked([exc.code], exc.message)
    except json.JSONDecodeError as exc:
        return _blocked(["INVALID_JSON"], f"Malformed JSON: {exc.msg}")

    return run(parsed, params=pdoc, readings=readings)


def from_return_input(return_input: dict[str, Any], tax_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 + upstream LIABILITY summary into COMPLIANCE_FY2526 input."""
    if not isinstance(return_input, dict):
        raise ComplianceError("INVALID_RETURN_INPUT", "return_input must be a dict.")
    raw_p = return_input.get("period", {})
    inc_fy = raw_p.get("income_fy", "2025-26") if isinstance(raw_p, dict) else "2025-26"
    period = inc_fy if str(inc_fy).startswith("FY") else f"FY{inc_fy}"
    act = raw_p.get("act", "ITA_1961") if isinstance(raw_p, dict) else "ITA_1961"
    tp = return_input.get("taxpayer", {})
    filing = return_input.get("filing", {})
    credits = return_input.get("credits", {})
    if not isinstance(tax_summary, dict):
        return {
            "period": period,
            "act": act,
            "regime": return_input.get("regime", "NEW"),
            "total_income": "0.00",
            "assessed_tax": "0.00",
            "tds": credits.get("tds", "0.00"),
            "tcs": credits.get("tcs", "0.00"),
            "payments": [],
            "due_date": filing.get("due_date", "2026-07-31"),
            "filing_date": filing.get("filing_date", "2026-07-31"),
            "missing_tax_details": True,
        }
    return {
        "period": period,
        "act": act,
        "regime": return_input.get("regime", "NEW"),
        "taxpayer": {
            "taxpayer_type": tp.get("type", "INDIVIDUAL"),
            "residency": tp.get("residency", "ROR"),
            "age_category": tax_summary.get("age_category", "BELOW_60"),
            "has_business_profession": tax_summary.get("has_business_profession", False),
        },
        "total_income": tax_summary.get("total_income", "0.00"),
        "assessed_tax": tax_summary.get("assessed_tax", "0.00"),
        "tds": credits.get("tds", "0.00"),
        "tcs": credits.get("tcs", "0.00"),
        "payments": copy.deepcopy(tax_summary.get("payments", [])),
        "due_date": filing.get("due_date", "2026-07-31"),
        "filing_date": filing.get("filing_date", "2026-07-31"),
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """ICI 0.1 has no compliance interest fields; return template_ici untouched or metadata fragment."""
    if template_ici is not None:
        return copy.deepcopy(template_ici)
    res = result.get("results") or {}
    return {
        "pack_id": PACK_ID,
        "status": result.get("status", "SCOPE_BLOCKED"),
        "total_interest_and_fee": res.get("total_interest_and_fee", "0.00"),
        "interest_244a": res.get("interest_244a", "0.00"),
        "claims": copy.deepcopy(result.get("claims", CLAIMS_FALSE)),
    }
