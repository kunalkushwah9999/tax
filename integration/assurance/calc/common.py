"""Shared Decimal utilities for the independent assurance calculator (stdlib only, no rulepack imports)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
import json
from pathlib import Path
from typing import Any

PARAMS_PATH = Path(__file__).resolve().parent.parent / "params" / "fy2526.json"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
ONE = Decimal("1")
HUNDRED = Decimal("100")

UNMODELLED_SCREENING_FLAGS = (
    "business_income",
    "capital_gains",
    "foreign_income",
    "foreign_assets",
    "foreign_signing_authority",
    "company_director",
    "unlisted_equity",
    "deferred_esop_tax",
    "tds_194N",
    "brought_forward_losses",
    "carry_forward_losses",
    "vda_income",
    "lottery_or_special_rate_income",
    "agricultural_income",
    "other_unmodelled_income_or_deduction",
)


def load_params(path: Path = PARAMS_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)


def dec(val: Any) -> Decimal:
    if isinstance(val, bool) or isinstance(val, float):
        raise ValueError(f"Non-decimal numeric input rejected: {val!r}")
    if val is None:
        return ZERO
    try:
        out = Decimal(str(val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal: {val!r}") from exc
    if not out.is_finite():
        raise ValueError("Non-finite decimal rejected")
    return out


def q2(val: Decimal) -> Decimal:
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_money(val: Decimal) -> str:
    return f"{q2(val):.2f}"


def round_nearest_10(val: Decimal, multiple: Decimal = Decimal("10")) -> Decimal:
    """Sections 288A and 288B: ignore paise first, then round >= 5 up, < 5 down."""
    if val <= ZERO:
        return ZERO
    rupees = val.to_integral_value(rounding=ROUND_DOWN)
    rem = rupees % multiple
    half = multiple / Decimal("2")
    if rem >= half:
        return q2(rupees + (multiple - rem))
    return q2(rupees - rem)


def age_category(dob_str: str, period: dict[str, Any], shared: dict[str, Any]) -> str:
    fy = str(period.get("income_fy") or "")
    if len(fy) != 7 or fy[4] != "-":
        raise ValueError("Invalid period.income_fy")
    start_year = int(fy[:4])
    fy_end = date(start_year + 1, int(shared["fy_end_month"]["value"]), int(shared["fy_end_day"]["value"]))
    dob = date.fromisoformat(dob_str)
    # CBDT Circular 28/2016: a person attains age N on the day preceding the Nth birthday.
    effective_ref = fy_end + timedelta(days=1)
    years = effective_ref.year - dob.year - ((effective_ref.month, effective_ref.day) < (dob.month, dob.day))
    if years >= int(shared["super_senior_age"]["value"]):
        return "SUPER_SENIOR"
    if years >= int(shared["senior_age"]["value"]):
        return "SENIOR"
    return "BELOW_60"


def check_common_scope(doc: dict[str, Any]) -> list[str]:
    """Return list of NOT_MODELLED reason codes when input falls outside independent scope."""
    reasons: list[str] = []
    period = doc.get("period") or {}
    if period.get("act") != "ITA_1961" or period.get("income_fy") != "2025-26" or period.get("assessment_year") != "2026-27":
        reasons.append("PERIOD_NOT_MODELLED")
    tp = doc.get("taxpayer") or {}
    if tp.get("type") != "INDIVIDUAL":
        reasons.append("TAXPAYER_TYPE_NOT_MODELLED")
    if tp.get("residency") != "ROR":
        reasons.append("RESIDENCY_NOT_MODELLED")
    comp = doc.get("completeness") or {}
    if comp.get("income_completeness") != "CONFIRMED":
        reasons.append("INCOME_INCOMPLETE")
    fs = doc.get("fact_status") or {}
    for head in ("salary", "interest", "house_property", "other_sources", "deductions"):
        if fs.get(head) != "CONFIRMED":
            reasons.append(f"FACT_UNKNOWN_{head.upper()}")
    scr = doc.get("screening") or {}
    for flag in UNMODELLED_SCREENING_FLAGS:
        if bool(scr.get(flag)):
            reasons.append(f"SCREENING_{flag.upper()}")
    if doc.get("unmodelled_income") is not None:
        reasons.append("UNMODELLED_INCOME_PRESENT")
    ex = doc.get("exempt_income_for_rate") or {}
    if dec(ex.get("agricultural")) > ZERO:
        reasons.append("AGRICULTURAL_INCOME_PRESENT")
    os_blk = doc.get("other_sources") or {}
    if os_blk.get("has_unmodelled_receipts"):
        reasons.append("OTHER_SOURCES_UNMODELLED")
    if dec(os_blk.get("winnings")) > ZERO:
        reasons.append("WINNINGS_NOT_MODELLED")
    deds = doc.get("deductions") or {}
    if deds.get("chapter_via"):
        reasons.append("CHAPTER_VIA_EXTENDED_NOT_MODELLED")
    return reasons


def compute_slab_tax(income: Decimal, slabs: list[dict[str, Any]]) -> Decimal:
    if income <= ZERO:
        return ZERO
    tax = ZERO
    for band in slabs:
        lo = dec(band["from"])
        hi = None if band["to"] is None else dec(band["to"])
        rate = dec(band["rate"])
        if income <= lo:
            break
        span = (income if hi is None else min(income, hi)) - lo
        if span > ZERO:
            tax += span * rate
    return q2(tax)


def _surcharge_rate_for(income: Decimal, tiers: list[dict[str, Any]]) -> tuple[Decimal, Decimal | None]:
    active_rate = ZERO
    active_threshold: Decimal | None = None
    for t in tiers:
        th = dec(t["threshold"])
        up = None if t["upper"] is None else dec(t["upper"])
        if income > th and (up is None or income <= up):
            active_rate = dec(t["rate"])
            active_threshold = th
            break
    return active_rate, active_threshold


def compute_surcharge_with_mr(
    income: Decimal,
    tax_after_rebate: Decimal,
    slabs: list[dict[str, Any]],
    tiers: list[dict[str, Any]],
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (rate, raw_surcharge, marginal_relief, net_surcharge)."""
    if tax_after_rebate <= ZERO:
        return ZERO, ZERO, ZERO, ZERO
    rate, threshold = _surcharge_rate_for(income, tiers)
    if rate <= ZERO or threshold is None:
        return ZERO, ZERO, ZERO, ZERO
    raw_sc = q2(tax_after_rebate * rate)
    raw_total = tax_after_rebate + raw_sc

    base_tax_at_t = compute_slab_tax(threshold, slabs)
    prev_rate, _prev_th = _surcharge_rate_for(threshold, tiers)
    base_total_at_t = base_tax_at_t + q2(base_tax_at_t * prev_rate)

    max_allowed = base_total_at_t + (income - threshold)
    mr = ZERO
    if raw_total > max_allowed:
        mr = q2(raw_total - max_allowed)
    net_sc = max(ZERO, q2(raw_sc - mr))
    return rate, raw_sc, mr, net_sc


def _pre_construction_fifth(prop: dict[str, Any], shared: dict[str, Any]) -> tuple[Decimal, str | None]:
    total = dec(prop.get("pre_construction_interest_total"))
    if total <= ZERO:
        return ZERO, None
    cye = prop.get("construction_year_end")
    if not cye or not isinstance(cye, str) or len(cye) != 7:
        return ZERO, "HP_PRE_CONSTRUCTION_YEAR_MISSING"
    end_start = int(cye[:4])
    # Deduction in 5 equal instalments starting with the year of completion (FY2025-26 start year = 2025).
    current_fy_start = 2025  # not money
    n_inst = int(shared["pre_construction_installments"]["value"])
    if end_start <= current_fy_start < end_start + n_inst:
        return q2(total / Decimal(n_inst)), None
    return ZERO, None


def compute_house_property_head(
    props: list[dict[str, Any]],
    *,
    is_new_regime: bool,
    shared: dict[str, Any],
    old_params: dict[str, Any] | None,
) -> tuple[Decimal, list[str]]:
    """Compute aggregate House Property income (signed) after inter-head loss cap."""
    reasons: list[str] = []
    if not props:
        return ZERO, reasons
    total_hp = ZERO
    std_rate = dec(shared["hp_std_deduction_rate"]["value"])
    for p in props:
        ptype = str(p.get("type") or "")
        share = dec(p.get("ownership_share_percent")) / HUNDRED
        if share <= ZERO or share > ONE:
            reasons.append("HP_INVALID_OWNERSHIP_SHARE")
            continue
        pre_i, pre_err = _pre_construction_fifth(p, shared)
        if pre_err:
            reasons.append(pre_err)
            continue
        curr_i = dec(p.get("interest_paid_current_year"))
        if ptype == "SELF_OCCUPIED":
            if is_new_regime:
                continue
            assert old_params is not None
            purpose = str(p.get("loan_purpose") or "ACQUISITION_OR_CONSTRUCTION")
            if purpose == "MIXED":
                reasons.append("HP_MIXED_LOAN_PURPOSE")
                continue
            if p.get("lender_certificate_available") is False:
                continue
            cap = (
                dec(old_params["hp_self_occupied_interest_repair"])
                if purpose == "REPAIR_RENEWAL_RECONSTRUCTION"
                else dec(old_params["hp_self_occupied_interest_acq"])
            )
            ded = min(cap, curr_i + pre_i)
            total_hp -= q2(ded * share)
        elif ptype in ("LET_OUT", "DEEMED_LET_OUT"):
            mval = dec(p.get("municipal_value"))
            frent = dec(p.get("fair_rent"))
            srent = dec(p.get("standard_rent"))
            expected = max(mval, frent)
            if srent > ZERO:
                expected = min(expected, srent)
            if ptype == "DEEMED_LET_OUT":
                gav = expected
            else:
                unreal = dec(p.get("unrealised_rent"))
                cond_met = p.get("unrealised_rent_conditions_met")
                if unreal > ZERO and cond_met is None:
                    reasons.append("HP_UNREALISED_RENT_CONDITION_UNKNOWN")
                    continue
                actual = max(ZERO, dec(p.get("rent_received_or_receivable")) - (unreal if cond_met is True else ZERO))
                vac = int(p.get("vacancy_months") or 0)
                if vac > 0 and actual < expected:
                    # Conservative check: mark vacancy > 0 when actual < expected for review.
                    reasons.append("HP_VACANCY_LOSS_REQUIRES_CHECK")
                    continue
                gav = max(expected, actual)
            nav = max(ZERO, gav - dec(p.get("municipal_taxes_paid")))
            std_ded = q2(nav * std_rate)
            arrears = dec(p.get("arrears_received"))
            net_arrears = arrears - q2(arrears * std_rate)
            prop_net = nav - std_ded - (curr_i + pre_i) + net_arrears
            total_hp += q2(prop_net * share)
        else:
            reasons.append("HP_UNKNOWN_TYPE")
    if reasons:
        return ZERO, reasons
    if total_hp < ZERO:
        if is_new_regime:
            return ZERO, []
        assert old_params is not None
        cap_loss = dec(old_params["hp_loss_interhead_cap"])
        return max(-cap_loss, q2(total_hp)), []
    return q2(total_hp), []


def compute_other_sources_head(
    doc: dict[str, Any],
    *,
    fp_cap: Decimal,
    shared: dict[str, Any],
) -> tuple[Decimal, Decimal, Decimal, list[str]]:
    """Return (other_sources_total, eligible_savings, eligible_fd, reasons)."""
    reasons: list[str] = []
    intr = doc.get("interest") or {}
    os_blk = doc.get("other_sources") or {}
    for k in ("eligible_savings", "eligible_bank_fd", "nonqualifying_deposit"):
        if intr.get(k) is None:
            reasons.append(f"INTEREST_{k.upper()}_UNKNOWN")
    if os_blk.get("interest_savings") is None or os_blk.get("interest_deposits") is None:
        reasons.append("OTHER_SOURCES_INTEREST_UNKNOWN")
    if reasons:
        return ZERO, ZERO, ZERO, reasons

    i_sav = dec(intr.get("eligible_savings"))
    i_fd = dec(intr.get("eligible_bank_fd"))
    i_nq = dec(intr.get("nonqualifying_deposit"))
    o_sav = dec(os_blk.get("interest_savings"))
    o_dep = dec(os_blk.get("interest_deposits"))

    # Use explicit max when both blocks carry non-zero matching totals vs sum only when disjoint;
    # flag ambiguity if both blocks are non-zero and disagree.
    if i_sav > ZERO and o_sav > ZERO and i_sav != o_sav:
        reasons.append("AMBIGUOUS_SAVINGS_INTEREST_DUPLICATE")
    if (i_fd + i_nq) > ZERO and o_dep > ZERO and (i_fd + i_nq) != o_dep:
        reasons.append("AMBIGUOUS_DEPOSIT_INTEREST_DUPLICATE")
    if reasons:
        return ZERO, ZERO, ZERO, reasons

    sav = max(i_sav, o_sav)
    fd_tot = i_fd if (i_fd + i_nq) > ZERO else o_dep
    nq_tot = i_nq if (i_fd + i_nq) > ZERO else ZERO
    refund_int = dec(os_blk.get("interest_refund"))
    div = dec(os_blk.get("dividends"))
    div_exp = dec(os_blk.get("dividend_interest_expense"))
    div_cap = q2(div * dec(shared["dividend_interest_expense_cap_rate"]["value"]))
    net_div = max(ZERO, div - min(div_exp, div_cap))

    fp = dec(os_blk.get("family_pension"))
    fp_ded = ZERO
    if fp > ZERO:
        num = Decimal(shared["family_pension_fraction_num"]["value"])
        den = Decimal(shared["family_pension_fraction_den"]["value"])
        fp_ded = min(fp_cap, q2(fp * num / den))
    net_fp = max(ZERO, fp - fp_ded)

    gifts = dec(os_blk.get("gifts_non_relative_total"))
    taxable_gifts = gifts if gifts > dec(shared["gift_aggregate_threshold"]["value"]) else ZERO

    total_os = q2(sav + fd_tot + nq_tot + refund_int + net_div + net_fp + taxable_gifts)
    return total_os, sav, fd_tot, []
