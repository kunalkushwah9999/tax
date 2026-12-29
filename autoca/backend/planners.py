"""Taxpayer planners & exports: Advance Tax Schedule, CTC Restructure Optimizer, Dynamic Doc Checklist, Draft ITR Schedule JSON."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .export_html import fmt_inr

ZERO = Decimal("0.00")


def _d(v: Any) -> Decimal:
    if v in (None, ""):
        return ZERO
    if isinstance(v, bool):
        raise ValueError(f"Boolean is not a valid monetary value: {v!r}")
    s = str(v).replace(",", "").strip()
    if s == "":
        return ZERO
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal amount: {v!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite decimal amount rejected: {v!r}")
    return d


def _m(v: Decimal) -> str:
    q = v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{ZERO if q == ZERO else q:.2f}"


def build_advance_tax_schedule(req: dict[str, Any], eng_res: dict[str, Any]) -> dict[str, Any]:
    """Generate exact zero-interest quarterly advance tax installments for the active regime."""
    by_reg = eng_res.get("by_regime") or {}
    cheaper = eng_res.get("comparison", {}).get("cheaper_regime")
    reg = by_reg.get("OLD" if cheaper == "OLD" else "NEW") or by_reg.get("NEW") or by_reg.get("OLD") or {}
    age_cat = eng_res.get("age_category", "BELOW_60")
    biz = req.get("business") or {}
    has_any_biz = any(_d(biz.get(k)) != ZERO for k in ("ad_digital_turnover", "ad_cash_turnover", "ada_gross_receipts", "fno_net_profit", "regular_net_profit", "speculative_net_profit"))
    only_presumptive = (
        (_d(biz.get("ad_digital_turnover")) > ZERO or _d(biz.get("ad_cash_turnover")) > ZERO or _d(biz.get("ada_gross_receipts")) > ZERO)
        and _d(biz.get("fno_net_profit")) == ZERO
        and _d(biz.get("regular_net_profit")) == ZERO
        and _d(biz.get("speculative_net_profit")) == ZERO
    )
    yr = 2026 if eng_res.get("period") == "TY2026-27" else 2025
    nxt = yr + 1

    total_tax = _d(reg.get("total_tax"))
    tds_tcs = _d((req.get("credits") or {}).get("tds")) + _d((req.get("credits") or {}).get("tcs"))
    net_due = max(ZERO, total_tax - tds_tcs)

    is_resident = str(eng_res.get("residency") or "ROR").upper() in ("ROR", "RNOR")
    if is_resident and age_cat in ("SENIOR", "SUPER_SENIOR") and not has_any_biz:
        return {
            "applicable": False,
            "reason": "Resident senior citizen (60+) without business/profession income is exempt from advance tax u/s 207(2).",
            "assessed_tax": _m(net_due),
            "installments": [],
        }
    if net_due < Decimal("10000.00"):
        return {
            "applicable": False,
            "reason": f"Estimated net tax after TDS ({fmt_inr(_m(net_due))}) is below ₹10,000.00 threshold u/s 208.",
            "assessed_tax": _m(net_due),
            "installments": [],
        }

    paid_q1 = _d((req.get("credits") or {}).get("advance_q1"))
    paid_q2 = _d((req.get("credits") or {}).get("advance_q2"))
    paid_q3 = _d((req.get("credits") or {}).get("advance_q3"))
    paid_q4 = _d((req.get("credits") or {}).get("advance_q4"))
    if paid_q1 == paid_q2 == paid_q3 == paid_q4 == ZERO:
        paid_q4 = _d((req.get("credits") or {}).get("advance_tax"))

    if only_presumptive:
        cg_in = req.get("capital_gains") or {}
        has_cg = any(_d(cg_in.get(k)) != ZERO for k in ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112_no_index", "vda_proceeds"))
        rule_txt = "Presumptive 44AD/44ADA: 100% due in one installment by 15 March."
        if has_cg:
            rule_txt += " Note: capital gains follow actual realization dates (s.234C proviso) — verify non-presumptive installments separately."
        return {
            "applicable": True,
            "rule": rule_txt,
            "assessed_tax": _m(net_due),
            "installments": [
                {
                    "quarter": "Single (Q4)",
                    "due_date": f"{nxt}-03-15",
                    "cumulative_pct": 100,
                    "target_cumulative": _m(net_due),
                    "paid_so_far": _m(paid_q1 + paid_q2 + paid_q3 + paid_q4),
                    "balance_to_pay": _m(max(ZERO, net_due - (paid_q1 + paid_q2 + paid_q3 + paid_q4))),
                }
            ],
        }

    specs = [
        ("Q1", f"{yr}-06-15", 15, Decimal("0.15"), paid_q1),
        ("Q2", f"{yr}-09-15", 45, Decimal("0.45"), paid_q1 + paid_q2),
        ("Q3", f"{yr}-12-15", 75, Decimal("0.75"), paid_q1 + paid_q2 + paid_q3),
        ("Q4", f"{nxt}-03-15", 100, Decimal("1.00"), paid_q1 + paid_q2 + paid_q3 + paid_q4),
    ]
    rows = []
    for label, due, pct, frac, paid_cum in specs:
        tgt = (net_due * frac).quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))
        rows.append(
            {
                "quarter": label,
                "due_date": due,
                "cumulative_pct": pct,
                "target_cumulative": _m(tgt),
                "paid_so_far": _m(paid_cum),
                "balance_to_pay": _m(max(ZERO, tgt - paid_cum)),
            }
        )
    return {
        "applicable": True,
        "rule": "Standard schedule (15% / 45% / 75% / 100%) to prevent s.234B & s.234C interest.",
        "assessed_tax": _m(net_due),
        "installments": rows,
    }


def optimize_ctc_structure(gross_ctc: Decimal, metro_city: bool, rent_paid_annual: Decimal, pool: Any) -> dict[str, Any]:
    """Solve optimal Basic+DA, HRA, and Employer NPS (14% s.80CCD(2)) split for a given annual CTC."""
    if gross_ctc <= ZERO:
        return {"ok": False, "reason": "Enter positive gross CTC"}

    # Compare naive CTC (100% taxable salary) vs restructured CTC (50% basic, 14% employer NPS, optimal HRA)
    naive = pool.compute({"regime": "BOTH", "employers": [{"gross_salary": _m(gross_ctc), "basic_plus_da": _m(gross_ctc * Decimal("0.5"))}]})
    basic = (gross_ctc * Decimal("0.50")).quantize(Decimal("0.01"))
    emp_nps_14 = (basic * Decimal("0.14")).quantize(Decimal("0.01"))
    # Keep cash taxable salary + employer NPS inside total CTC budget
    remaining_ctc = max(ZERO, gross_ctc - emp_nps_14)
    hra_target = min(remaining_ctc - basic, (basic * (Decimal("0.50") if metro_city else Decimal("0.40"))).quantize(Decimal("0.01")))
    hra_target = max(ZERO, hra_target)

    opt_res = pool.compute(
        {
            "regime": "BOTH",
            "employers": [
                {
                    "gross_salary": _m(remaining_ctc),
                    "basic_plus_da": _m(basic),
                    "hra_received": _m(hra_target),
                    "rent_paid": _m(rent_paid_annual),
                    "metro_city": metro_city,
                    "employer_nps_80ccd2": _m(emp_nps_14),
                }
            ],
        }
    )
    if not naive.get("ok") or not opt_res.get("ok"):
        return {"ok": False, "reason": "CTC parameters out of engine range"}
    naive_best = min(_d(naive["by_regime"]["NEW"]["total_tax"]), _d(naive["by_regime"]["OLD"]["total_tax"]))
    opt_new = _d(opt_res["by_regime"]["NEW"]["total_tax"])
    opt_old = _d(opt_res["by_regime"]["OLD"]["total_tax"])
    opt_best = min(opt_new, opt_old)
    best_reg = "NEW" if opt_new <= opt_old else "OLD"
    return {
        "ok": True,
        "gross_ctc": _m(gross_ctc),
        "recommended_regime": best_reg,
        "suggested_basic_da": _m(basic),
        "suggested_employer_nps_14pct": _m(emp_nps_14),
        "suggested_hra_component": _m(hra_target),
        "tax_before_restructuring": _m(naive_best),
        "tax_after_restructuring": _m(opt_best),
        "annual_tax_saved": _m(max(ZERO, naive_best - opt_best)),
        "est_annual_inhand_after_tax_nps": _m(max(ZERO, gross_ctc - emp_nps_14 - opt_best)),
        "note": "Illustrative CTC restructuring model (excludes employee PF/gratuity carve-outs; confirm HR policy).",
    }


def estimate_itru_140b(
    additional_tax_payable: Decimal,
    additional_interest: Decimal,
    months_after_ay_end: int,
    *,
    is_reducing_liability_or_refund: bool = False,
) -> dict[str, Any]:
    """Estimate Updated Return (ITR-U u/s 139(8A) / s.140B, Finance Act 2025 48-month window)."""
    if not additional_tax_payable.is_finite() or not additional_interest.is_finite():
        raise ValueError("ITR-U additional tax and interest must be finite decimal amounts")
    if is_reducing_liability_or_refund or additional_tax_payable < ZERO or additional_interest < ZERO:
        return {
            "eligible": False,
            "reason": "ITR-U cannot be filed to reduce tax liability, claim/increase a refund, or report a net loss u/s 139(8A).",
            "additional_tax_pct": 0,
            "total_payable": "0.00",
        }
    if months_after_ay_end < 0:
        return {
            "eligible": False,
            "reason": "Months after Assessment Year end must be >= 0 (if within revised/belated window, file u/s 139(4)/139(5) first).",
            "additional_tax_pct": 0,
            "total_payable": "0.00",
        }
    if months_after_ay_end > 48:
        return {
            "eligible": False,
            "reason": "Beyond 48-month statutory ITR-U filing window from the end of the relevant Assessment Year.",
            "additional_tax_pct": 0,
            "total_payable": "0.00",
        }
    if months_after_ay_end <= 12:
        pct = 25
        band = "0–12 months"
    elif months_after_ay_end <= 24:
        pct = 50
        band = "12–24 months"
    elif months_after_ay_end <= 36:
        pct = 60
        band = "24–36 months (Finance Act 2025)"
    else:
        pct = 70
        band = "36–48 months (Finance Act 2025)"

    base_tax = max(ZERO, additional_tax_payable)
    base_int = max(ZERO, additional_interest)
    aggregate = base_tax + base_int
    addl_tax = (aggregate * Decimal(pct) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (aggregate + addl_tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "eligible": True,
        "window_band": band,
        "months_after_ay_end": months_after_ay_end,
        "base_tax": _m(base_tax),
        "base_interest": _m(base_int),
        "aggregate_tax_plus_interest": _m(aggregate),
        "additional_tax_pct": pct,
        "additional_tax_140b": _m(addl_tax),
        "total_payable": _m(total),
        "status": "DRAFT_ESTIMATE",
        "note": "Pay full tax + interest + s.140B additional tax before uploading Form ITR-U. Excludes prior penalties/prosecution checks (consult CA for pending s.148/143(2)/132 proceedings).",
    }


def generate_document_checklist(req: dict[str, Any], eng_res: dict[str, Any]) -> list[dict[str, str]]:
    """Dynamically build exact required proofs checklist from active taxpayer schedules."""
    items: list[dict[str, str]] = [
        {"doc": "PAN & Aadhaar Card (linked)", "section": "KYC / e-Verify", "priority": "MANDATORY"},
        {"doc": "AIS, TIS & Form 26AS PDF", "section": "Pre-fill Recon", "priority": "MANDATORY"},
    ]
    emps = req.get("employers") or []
    if emps:
        items.append({"doc": "Form 16 (Part A + Part B) from every employer", "section": "s.15–17 / TDS", "priority": "MANDATORY"})
        total_rent = sum((_d(e.get("rent_paid")) for e in emps), ZERO)
        if any(_d(e.get("hra_received")) > ZERO for e in emps) and total_rent > ZERO:
            need_pan = total_rent > Decimal("100000.00")
            items.append({
                "doc": "Rent Receipts / Agreement" + (" + Landlord PAN (rent > ₹1L)" if need_pan else ""),
                "section": "s.10(13A) HRA",
                "priority": "OLD_REGIME",
            })
        if total_rent > Decimal("600000.00"):
            items.append({
                "doc": "Form 26QC (2% TDS on rent > ₹50,000/mo u/s 194-IB) + Form 16C",
                "section": "s.194-IB",
                "priority": "MANDATORY",
            })
        if any(_d(e.get("employer_nps_80ccd2")) > ZERO for e in emps):
            items.append({"doc": "Employer NPS Tier-1 Contribution Statement", "section": "s.80CCD(2)", "priority": "RECOMMENDED"})

    hps = req.get("house_properties") or []
    if hps:
        items.append({"doc": "Home Loan Interest & Principal Certificate (s.24(b)/80C)", "section": "Schedule HP", "priority": "MANDATORY"})
        if any(h.get("type") == "LET_OUT" for h in hps):
            items.append({"doc": "Rental Agreement & Municipal Tax Receipts", "section": "Schedule HP", "priority": "MANDATORY"})

    cg = req.get("capital_gains") or {}
    if any(_d(cg.get(k)) != ZERO for k in ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112_no_index")):
        items.append({"doc": "Broker Tax P&L CSV + CAMS/KFintech CAS Statement", "section": "Schedule CG", "priority": "MANDATORY"})
    if _d(cg.get("vda_proceeds")) > ZERO or _d(cg.get("vda_cost")) > ZERO:
        items.append({"doc": "Crypto Exchange P&L & TDS 194S Statement", "section": "s.115BBH / VDA", "priority": "MANDATORY"})
    if cg.get("pre_2024_properties"):
        items.append({"doc": "Sale Deed, Purchase Deed, Stamp Receipts & 54EC/CGAS Proofs", "section": "s.112 / s.54", "priority": "MANDATORY"})

    biz = req.get("business") or {}
    if any(_d(biz.get(k)) != ZERO for k in ("ad_digital_turnover", "ad_cash_turnover", "ada_gross_receipts", "fno_net_profit", "regular_net_profit")):
        items.append({"doc": "Bank Statements (all business accounts) & Sales Register", "section": "44AD / 44ADA / BP", "priority": "MANDATORY"})
    if any((eng_res.get("by_regime", {}).get(r) or {}).get("audit_44ab_required") for r in ("NEW", "OLD")):
        items.append({"doc": "Form 3CA/3CB-3CD Signed Tax Audit Report (CA DSC + UDIN)", "section": "s.44AB", "priority": "CA_MANDATORY"})

    os_in = req.get("other_sources") or {}
    if _d(os_in.get("interest_savings")) > ZERO or _d(os_in.get("interest_deposits")) > ZERO:
        items.append({"doc": "Bank Interest Certificates (Savings + FD/RD)", "section": "Schedule OS", "priority": "RECOMMENDED"})

    ded = req.get("deductions") or {}
    if _d(ded.get("80C")) > ZERO:
        items.append({"doc": "80C Proofs (ELSS, PPF, LIC, EPF, Tuition, Home Principal)", "section": "s.80C", "priority": "OLD_REGIME"})
    if _d(ded.get("80D")) > ZERO or _d(ded.get("80D_parents")) > ZERO:
        items.append({"doc": "Health Insurance Policy Receipts (non-cash payment)", "section": "s.80D", "priority": "OLD_REGIME"})
    if _d(ded.get("80CCD_1B")) > ZERO:
        items.append({"doc": "PRAN Statement — NPS Tier-1 Voluntary Contribution", "section": "s.80CCD(1B)", "priority": "OLD_REGIME"})
    if _d(ded.get("80EEB")) > ZERO:
        items.append({"doc": "EV Loan Sanction Letter & Interest Certificate (2019–2023 loan)", "section": "s.80EEB", "priority": "OLD_REGIME"})
    if (req.get("complexity") or {}).get("foreign_assets_or_income"):
        items.append({"doc": "Overseas Broker/RSU/Bank Closing Balance Statements + Form 67", "section": "Schedule FA / FSI", "priority": "CA_MANDATORY"})
    cr = req.get("credits") or {}
    if _d(cr.get("relief_89_1")) > ZERO:
        items.append({"doc": "Form 10E (salary arrears relief u/s 89(1), filed online before ITR)", "section": "s.89(1)", "priority": "MANDATORY"})
    if _d(cr.get("ftc_form67")) > ZERO:
        items.append({"doc": "Form 67 + Foreign Tax Paid Certificate (s.90/91 FTC)", "section": "s.90/91 FTC", "priority": "MANDATORY"})
    if _d(cr.get("tcs")) > ZERO:
        items.append({"doc": "Form 27D / LRS Foreign Remittance TCS Certificate", "section": "s.206C(1G)", "priority": "RECOMMENDED"})
    return items


def build_draft_itr_schedule_json(req: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """Structured schedule-mapped draft computation JSON (explicitly NOT an official ITD upload file)."""
    eng = bundle["engine_result"]
    cheaper = eng.get("comparison", {}).get("cheaper_regime")
    reg_key = "OLD" if cheaper == "OLD" else "NEW"
    r = (eng.get("by_regime") or {}).get(reg_key) or (eng.get("by_regime") or {}).get("NEW") or {}
    return {
        "schema_status": "DRAFT_NOT_OFFICIAL_ITD_SCHEMA",
        "warning": "Structured computation mapping ONLY. Do NOT upload directly to eportal.incometax.gov.in; official CBDT/ERI JSON schema adapters require separate certification.",
        "claims": {"approved": False, "filing_ready": False, "official_utility_verified": False},
        "meta": {
            "act": eng.get("act"),
            "period": eng.get("period"),
            "assessment_year": eng.get("assessment_year"),
            "recommended_form": eng.get("itr_form"),
            "regime_mapped": reg_key,
            "filing_type": eng.get("filing_type"),
            "ca_routing_tier": bundle.get("ca_escalation", {}).get("tier"),
        },
        "PartA_GEN1": {
            "residency": eng.get("residency"),
            "age_category": eng.get("age_category"),
            "filing_date": (req.get("filing") or {}).get("filing_date"),
            "due_date": (req.get("filing") or {}).get("due_date"),
        },
        "Schedule_S": {
            "gross_salary": r.get("gross_salary"),
            "perquisites_17_2": r.get("perquisites"),
            "hra_exempt_10_13A": r.get("hra_exempt"),
            "standard_deduction_16_ia": r.get("standard_deduction"),
            "professional_tax_16_iii": r.get("professional_tax"),
            "net_salary": r.get("salary_net"),
        },
        "Schedule_HP": {
            "hp_net_raw": r.get("hp_net_raw"),
            "hp_taxable": r.get("hp_taxable"),
            "hp_loss_cf_out": r.get("hp_cf_out"),
        },
        "Schedule_BP": {
            "presumptive_44AD": r.get("biz_44ad"),
            "presumptive_44ADA": r.get("biz_44ada"),
            "regular_and_fno_net": r.get("biz_regular"),
            "speculative_net": r.get("biz_speculative"),
            "audit_44AB_required": r.get("audit_44ab_required"),
            "form_10IEA_required": r.get("form_10iea_required"),
        },
        "Schedule_CG": {
            "stcg_normal": r.get("cg_stcg_normal"),
            "stcg_111A_20pct": r.get("cg_stcg_111a"),
            "ltcg_112A_gross": r.get("cg_ltcg_112a_raw"),
            "ltcg_112A_taxable_above_1_25L": r.get("cg_ltcg_112a_taxable"),
            "ltcg_112_no_index_12_5pct": r.get("cg_ltcg_112_no_index"),
            "ltcg_112_indexed_20pct": r.get("cg_ltcg_112_indexed"),
            "vda_115BBH_30pct": r.get("cg_vda_115bbh"),
            "stcl_cf_out": r.get("cg_stcl_cf_out"),
            "ltcl_cf_out": r.get("cg_ltcl_cf_out"),
        },
        "Schedule_OS": {
            "other_sources_normal": r.get("os_normal"),
            "dividends_15pct_sc_cap": r.get("dividends"),
            "family_pension_deduction": r.get("family_pension_deduction"),
            "winnings_115BB_30pct": r.get("os_winnings_115bb"),
            "online_games_115BBJ_30pct": r.get("os_online_games_115bbj"),
        },
        "Schedule_VIA": r.get("deductions_breakdown", {}),
        "PartB_TI": {
            "gross_total_income": r.get("gross_total_income"),
            "chapter_via_deductions": r.get("chapter_via_deductions"),
            "total_income_rounded_288A": r.get("total_income_rounded"),
        },
        "PartB_TTI": {
            "slab_tax": r.get("slab_tax"),
            "special_rate_tax": r.get("special_rate_tax"),
            "rebate_87A": r.get("rebate_87a"),
            "marginal_relief_87A": r.get("marginal_relief_87a"),
            "surcharge": r.get("surcharge"),
            "cess_4pct": r.get("cess"),
            "total_tax_288B": r.get("total_tax"),
            "interest_234A": r.get("interest_234a"),
            "interest_234B": r.get("interest_234b"),
            "interest_234C": r.get("interest_234c"),
            "fee_234F": r.get("fee_234f"),
            "refund_interest_244A": r.get("refund_interest_244a"),
            "taxes_paid": r.get("taxes_paid"),
            "net_tax_payable": r.get("net_tax_payable"),
            "refund_due": r.get("refund_due"),
        },
    }
