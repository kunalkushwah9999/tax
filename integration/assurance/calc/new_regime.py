"""Linear FY 2025-26 New Tax Regime (s.115BAC(1A)) independent calculator (WP A04)."""
from __future__ import annotations

from typing import Any

from .common import (
    ZERO,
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


def compute_new_regime(doc: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Compute FY 2025-26 / AY 2026-27 tax under s.115BAC(1A) via one linear statutory path."""
    reasons = check_common_scope(doc)
    nr = params["new_regime"]
    sh = params["shared"]
    mult = dec(sh["round_multiple"]["value"])

    emps = doc.get("salary_by_employer") or []
    gross_sal = ZERO
    basic_da = ZERO
    emp_nps = ZERO
    for emp in emps:
        if emp.get("gross_salary_before_standard_deduction") is None:
            reasons.append("SALARY_AMOUNT_UNKNOWN")
            continue
        gross_sal += dec(emp.get("gross_salary_before_standard_deduction"))
        basic_da += dec(emp.get("basic_plus_da"))
        emp_nps += dec(emp.get("employer_nps_80ccd2"))
    if emp_nps > ZERO and basic_da <= ZERO:
        reasons.append("NPS_80CCD2_BASIC_DA_MISSING")

    hp_inc, hp_reasons = compute_house_property_head(
        doc.get("house_properties") or [], is_new_regime=True, shared=sh, old_params=None
    )
    reasons.extend(hp_reasons)

    os_inc, _sav, _fd, os_reasons = compute_other_sources_head(
        doc, fp_cap=dec(nr["family_pension_deduction_cap"]), shared=sh
    )
    reasons.extend(os_reasons)

    if reasons:
        return {"regime": "NEW", "status": "NOT_MODELLED", "reasons": sorted(set(reasons))}

    std_ded = min(dec(nr["standard_deduction"]), max(ZERO, gross_sal))
    net_salary = max(ZERO, q2(gross_sal - std_ded))
    gti = max(ZERO, q2(net_salary + hp_inc + os_inc))

    nps_ded = ZERO
    if emp_nps > ZERO:
        nps_ded = min(emp_nps, q2(basic_da * dec(nr["nps_80ccd2_rate_other"])))
    total_ded = min(gti, q2(nps_ded))

    unrounded_ti = max(ZERO, q2(gti - total_ded))
    rounded_ti = round_nearest_10(unrounded_ti, mult)

    slabs = nr["slabs"]
    slab_tax = compute_slab_tax(rounded_ti, slabs)

    rebate_lim = dec(nr["rebate_87a_limit"])
    rebate_max = dec(nr["rebate_87a_max"])
    rebate = ZERO
    rebate_mr = ZERO
    if rounded_ti <= rebate_lim:
        rebate = min(slab_tax, rebate_max)
        tax_after_rebate = max(ZERO, q2(slab_tax - rebate))
    else:
        excess = q2(rounded_ti - rebate_lim)
        if slab_tax > excess:
            rebate_mr = q2(slab_tax - excess)
        tax_after_rebate = max(ZERO, q2(slab_tax - rebate_mr))

    sc_rate, sc_raw, sc_mr, sc_net = compute_surcharge_with_mr(
        rounded_ti, tax_after_rebate, slabs, nr["surcharge_tiers"]
    )
    tax_before_cess = q2(tax_after_rebate + sc_net)
    cess = q2(tax_before_cess * dec(sh["cess_rate"]["value"]))
    total_unrounded = q2(tax_before_cess + cess)
    total_rounded = round_nearest_10(total_unrounded, mult)

    return {
        "regime": "NEW",
        "status": "MODELLED",
        "reasons": [],
        "salary_gross": fmt_money(gross_sal),
        "standard_deduction": fmt_money(std_ded),
        "salary_net": fmt_money(net_salary),
        "house_property": fmt_money(hp_inc),
        "other_sources": fmt_money(os_inc),
        "gross_total_income": fmt_money(gti),
        "deductions_total": fmt_money(total_ded),
        "deduction_80ccd2": fmt_money(nps_ded),
        "unrounded_total_income": fmt_money(unrounded_ti),
        "rounded_total_income": fmt_money(rounded_ti),
        "slab_tax": fmt_money(slab_tax),
        "rebate_87a": fmt_money(rebate),
        "rebate_marginal_relief": fmt_money(rebate_mr),
        "surcharge_rate": f"{sc_rate:.2f}",
        "surcharge_raw": fmt_money(sc_raw),
        "surcharge_marginal_relief": fmt_money(sc_mr),
        "surcharge_net": fmt_money(sc_net),
        "cess": fmt_money(cess),
        "annual_tax_before_credits": fmt_money(total_rounded),
    }
