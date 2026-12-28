"""Linear FY 2025-26 Old Tax Regime independent calculator (WP A04)."""
from __future__ import annotations

from typing import Any

from .common import (
    ZERO,
    age_category,
    check_common_scope,
    compute_house_property_head,
    compute_other_sources_head,
    compute_slab_tax,
    compute_surcharge_with_mr,
    dec,
    fmt_money,
    q2,
    round_nearest_10,
)


def compute_old_regime(doc: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Compute FY 2025-26 / AY 2026-27 tax under Old Tax Regime via one linear statutory path."""
    reasons = check_common_scope(doc)
    old_p = params["old_regime"]
    sh = params["shared"]
    mult = dec(sh["round_multiple"]["value"])

    deds = doc.get("deductions") or {}
    for dk in ("80C", "80D", "80CCD_1B"):
        if deds.get(dk) is None:
            reasons.append(f"DEDUCTION_{dk}_UNKNOWN")

    age_cat = "BELOW_60"
    try:
        age_cat = age_category(str((doc.get("taxpayer") or {}).get("dob") or ""), doc.get("period") or {}, sh)
    except Exception:
        reasons.append("INVALID_DOB_OR_PERIOD")

    emps = doc.get("salary_by_employer") or []
    gross_sal = ZERO
    sal_exempt = ZERO
    prof_tax = ZERO
    nps_cap = ZERO
    emp_nps_tot = ZERO
    for emp in emps:
        if emp.get("gross_salary_before_standard_deduction") is None:
            reasons.append("SALARY_AMOUNT_UNKNOWN")
            continue
        gs = dec(emp.get("gross_salary_before_standard_deduction"))
        gross_sal += gs
        bda = dec(emp.get("basic_plus_da"))
        hra = dec(emp.get("hra_received"))
        rent = dec(emp.get("rent_paid"))
        if hra > ZERO and rent > ZERO:
            if bda <= ZERO:
                reasons.append("HRA_BASIC_DA_MISSING")
                continue
            metro = bool(emp.get("metro_city"))
            pct = dec(sh["hra_metro_rate"]["value"]) if metro else dec(sh["hra_non_metro_rate"]["value"])
            rent_excess = max(ZERO, rent - q2(bda * dec(sh["hra_rent_excess_rate"]["value"])))
            sal_exempt += min(hra, rent_excess, q2(bda * pct))
        sal_exempt += dec(emp.get("lta_claimed")) + dec(emp.get("other_exemptions"))
        prof_tax += dec(emp.get("professional_tax"))
        enps = dec(emp.get("employer_nps_80ccd2"))
        if enps > ZERO:
            if bda <= ZERO:
                reasons.append("NPS_80CCD2_BASIC_DA_MISSING")
                continue
            etype = str(emp.get("employer_type") or "PRIVATE")
            rate = dec(old_p["nps_80ccd2_rate_govt"]) if etype == "CENTRAL_STATE_GOVT" else dec(old_p["nps_80ccd2_rate_other"])
            emp_nps_tot += enps
            nps_cap += q2(bda * rate)

    hp_inc, hp_reasons = compute_house_property_head(
        doc.get("house_properties") or [], is_new_regime=False, shared=sh, old_params=old_p
    )
    reasons.extend(hp_reasons)

    os_inc, sav_int, fd_int, os_reasons = compute_other_sources_head(
        doc, fp_cap=dec(old_p["family_pension_deduction_cap"]), shared=sh
    )
    reasons.extend(os_reasons)

    if reasons:
        return {"regime": "OLD", "status": "NOT_MODELLED", "reasons": sorted(set(reasons))}

    sal_after_ex = max(ZERO, q2(gross_sal - sal_exempt))
    std_ded = min(dec(old_p["standard_deduction"]), sal_after_ex)
    net_salary = max(ZERO, q2(sal_after_ex - std_ded - prof_tax))
    gti = max(ZERO, q2(net_salary + hp_inc + os_inc))

    d_80c = min(dec(deds.get("80C")), dec(old_p["ded_80c_max"]))
    d_80ccd1b = min(dec(deds.get("80CCD_1B")), dec(old_p["ded_80ccd1b_max"]))
    d_80d_cap = dec(old_p["ded_80d_max_senior"]) if age_cat in ("SENIOR", "SUPER_SENIOR") else dec(old_p["ded_80d_max_below60"])
    d_80d = min(dec(deds.get("80D")), d_80d_cap)
    d_80tta_ttb = (
        min(sav_int + fd_int, dec(old_p["ded_80ttb_max"]))
        if age_cat in ("SENIOR", "SUPER_SENIOR")
        else min(sav_int, dec(old_p["ded_80tta_max"]))
    )
    d_80ccd2 = min(emp_nps_tot, nps_cap)
    total_ded = min(gti, q2(d_80c + d_80ccd1b + d_80d + d_80tta_ttb + d_80ccd2))

    unrounded_ti = max(ZERO, q2(gti - total_ded))
    rounded_ti = round_nearest_10(unrounded_ti, mult)

    slabs = old_p["slabs_by_age"][age_cat]
    slab_tax = compute_slab_tax(rounded_ti, slabs)

    rebate_lim = dec(old_p["rebate_87a_limit"])
    rebate_max = dec(old_p["rebate_87a_max"])
    rebate = min(slab_tax, rebate_max) if rounded_ti <= rebate_lim else ZERO
    tax_after_rebate = max(ZERO, q2(slab_tax - rebate))

    sc_rate, sc_raw, sc_mr, sc_net = compute_surcharge_with_mr(
        rounded_ti, tax_after_rebate, slabs, old_p["surcharge_tiers"]
    )
    tax_before_cess = q2(tax_after_rebate + sc_net)
    cess = q2(tax_before_cess * dec(sh["cess_rate"]["value"]))
    total_unrounded = q2(tax_before_cess + cess)
    total_rounded = round_nearest_10(total_unrounded, mult)

    return {
        "regime": "OLD",
        "status": "MODELLED",
        "age_category": age_cat,
        "reasons": [],
        "salary_gross": fmt_money(gross_sal),
        "salary_exemptions": fmt_money(sal_exempt),
        "professional_tax": fmt_money(prof_tax),
        "standard_deduction": fmt_money(std_ded),
        "salary_net": fmt_money(net_salary),
        "house_property": fmt_money(hp_inc),
        "other_sources": fmt_money(os_inc),
        "gross_total_income": fmt_money(gti),
        "deductions_total": fmt_money(total_ded),
        "deduction_80c": fmt_money(d_80c),
        "deduction_80ccd1b": fmt_money(d_80ccd1b),
        "deduction_80d": fmt_money(d_80d),
        "deduction_80tta_ttb": fmt_money(d_80tta_ttb),
        "deduction_80ccd2": fmt_money(d_80ccd2),
        "unrounded_total_income": fmt_money(unrounded_ti),
        "rounded_total_income": fmt_money(rounded_ti),
        "slab_tax": fmt_money(slab_tax),
        "rebate_87a": fmt_money(rebate),
        "rebate_marginal_relief": "0.00",
        "surcharge_rate": f"{sc_rate:.2f}",
        "surcharge_raw": fmt_money(sc_raw),
        "surcharge_marginal_relief": fmt_money(sc_mr),
        "surcharge_net": fmt_money(sc_net),
        "cess": fmt_money(cess),
        "annual_tax_before_credits": fmt_money(total_rounded),
    }
