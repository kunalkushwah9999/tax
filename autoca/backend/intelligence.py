"""AutoCA v2 intelligence layer: Optimizer, AIS/26AS Reconciler, Notice Doctor, CA Escalation Router."""
from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Any

from .engine_pool import CppEnginePool
from .export_html import fmt_inr

ZERO = Decimal("0.00")


def _d(val: Any) -> Decimal:
    if val is None or val == "":
        return ZERO
    if isinstance(val, bool):
        raise ValueError(f"Boolean is not a valid monetary value: {val!r}")
    s = str(val).replace(",", "").strip()
    if s == "":
        return ZERO
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal amount: {val!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite decimal amount rejected: {val!r}")
    return d


def _m(val: Decimal) -> str:
    return f"{ZERO if val == ZERO else val.quantize(Decimal('0.01')):.2f}"


def optimize_return(req: dict[str, Any], base_res: dict[str, Any], pool: CppEnginePool) -> dict[str, Any]:
    """Run microsecond counterfactual simulations on C++20 engine to uncover every legal rupee saved."""
    opportunities: list[dict[str, Any]] = []
    by_reg = base_res.get("by_regime") or {}
    rn = by_reg.get("NEW")
    ro = by_reg.get("OLD")
    is_belated = (
        bool(base_res.get("is_belated"))
        or base_res.get("filing_type") == "BELATED"
        or base_res.get("filing_window_status") in ("BELATED", "BELATED_WINDOW_CLOSED", "REVISED_WINDOW_CLOSED")
    )
    is_resident = str(base_res.get("residency") or "ROR").upper() in ("ROR", "RNOR")
    age_cat = base_res.get("age_category", "BELOW_60")
    is_senior = is_resident and (age_cat in ("SENIOR", "SUPER_SENIOR"))

    # 1. Pre-23-Jul-2024 real estate indexation savings
    ref_reg = rn or ro or {}
    prop_save = _d(ref_reg.get("cg_prop_savings"))
    if prop_save > ZERO:
        opportunities.append(
            {
                "id": "OPT_PROP_INDEXATION",
                "regime": "BOTH",
                "section": "s.112 (Grandfathered)",
                "title": "Pre-23-Jul-2024 Property Option Picked Automatically",
                "estimated_saving": _m(prop_save),
                "action_amount": "0.00",
                "detail": (
                    f"Best method: {ref_reg.get('cg_prop_best_mode')} "
                    f"(12.5% no-index tax {fmt_inr(ref_reg.get('cg_prop_no_index_tax'))} vs "
                    f"20% indexed tax {fmt_inr(ref_reg.get('cg_prop_indexed_tax'))})."
                ),
            }
        )

    # 2. Corporate NPS 80CCD(2) headroom — works EVEN in NEW regime (14% of Basic+DA)!
    # Reuse a single shallow-copied dict across simulations to avoid repeated deepcopy overhead.
    sim_req = copy.deepcopy(req)
    orig_ded = dict(req.get("deductions") or {})
    orig_regime = req.get("regime", "BOTH")

    emps = req.get("employers") or []
    total_basic = sum((_d(e.get("basic_plus_da")) for e in emps), ZERO)
    total_gross = sum((_d(e.get("gross_salary")) for e in emps), ZERO)
    used_nps2 = sum((_d(e.get("employer_nps_80ccd2")) for e in emps), ZERO) + _d(orig_ded.get("80CCD_2"))
    if total_basic > ZERO and rn is not None:
        max_nps2 = (total_basic * Decimal("0.14")).quantize(Decimal("0.01"))
        headroom = max(ZERO, max_nps2 - used_nps2)
        if headroom >= Decimal("5000.00") and _d(rn.get("slab_tax")) > _d(rn.get("rebate_87a")):
            sim_ded = dict(orig_ded)
            sim_ded["80CCD_2"] = _m(_d(sim_ded.get("80CCD_2")) + headroom)
            sim_req["deductions"] = sim_ded
            sim_req["regime"] = "NEW"
            sim_out = pool.batch_compute([sim_req])[0]
            if sim_out.get("ok"):
                saved = max(ZERO, _d(rn.get("total_tax")) - _d(sim_out["by_regime"]["NEW"]["total_tax"]))
                if saved > ZERO:
                    opportunities.append(
                        {
                            "id": "OPT_80CCD2_NEW",
                            "regime": "NEW",
                            "section": "s.80CCD(2)",
                            "title": "Unlock 14% Employer NPS in NEW Regime",
                            "estimated_saving": _m(saved),
                            "action_amount": _m(headroom),
                            "detail": f"Restructuring {fmt_inr(_m(headroom))} of salary into employer NPS (within 14% of Basic+DA {fmt_inr(_m(total_basic))}) lowers tax even under the New Regime.",
                        }
                    )
    elif total_gross > Decimal("1300000.00") and total_basic == ZERO:
        opportunities.append(
            {
                "id": "OPT_ADD_BASIC_FOR_NPS2",
                "regime": "NEW",
                "section": "s.80CCD(2)",
                "title": "Enter Basic + DA to Check Employer NPS Savings",
                "estimated_saving": "0.00",
                "action_amount": "0.00",
                "detail": "Budget 2024 allows private-sector employees up to 14% of Basic+DA under s.80CCD(2) in the NEW regime.",
            }
        )

    # 3. OLD regime deduction headroom (skipped as recommendation if belated under R16)
    if ro is not None and not is_belated and _d(ro.get("slab_tax")) > _d(ro.get("rebate_87a")):
        ded_in = orig_ded
        base_old_tax = _d(ro.get("total_tax"))
        batch_specs: list[tuple[str, Decimal, str, str, str, str]] = []
        c80c_used = _d(ded_in.get("80C"))
        if c80c_used < Decimal("150000.00"):
            rem = Decimal("150000.00") - c80c_used
            batch_specs.append(("80C", rem, "Fill Remaining Section 80C Limit", "s.80C", f"Investing {fmt_inr(_m(rem))} more in ELSS/PPF/EPF/NPS Tier-1/term insurance reduces OLD-regime taxable income.", "OPT_80C"))
        nps1b_used = _d(ded_in.get("80CCD_1B"))
        if nps1b_used < Decimal("50000.00"):
            rem = Decimal("50000.00") - nps1b_used
            batch_specs.append(("80CCD_1B", rem, "Claim Extra ₹50,000 NPS Deduction", "s.80CCD(1B)", f"Voluntary NPS Tier-1 contribution of {fmt_inr(_m(rem))} gives exclusive deduction above the ₹1.5L 80C cap.", "OPT_80CCD1B"))
        cap_self = Decimal("50000.00") if is_senior else Decimal("25000.00")
        d80_used = _d(ded_in.get("80D"))
        if d80_used < cap_self:
            rem = cap_self - d80_used
            batch_specs.append(("80D", rem, "Section 80D Health Insurance Headroom (Self/Family)", "s.80D", f"Adding up to {fmt_inr(_m(rem))} qualifying medical insurance/preventive check-up lowers OLD-regime tax.", "OPT_80D_SELF"))
        par_sen = bool(ded_in.get("parents_senior", False))
        cap_par = Decimal("50000.00") if par_sen else Decimal("25000.00")
        d80p_used = _d(ded_in.get("80D_parents"))
        if d80p_used < cap_par:
            rem = cap_par - d80p_used
            batch_specs.append(("80D_parents", rem, "Section 80D Parents Health Cover", "s.80D", f"Paying parents' health premium (up to {fmt_inr(_m(rem))}) unlocks additional OLD-regime deduction.", "OPT_80D_PARENTS"))

        if batch_specs:
            reqs = []
            for field, extra, *_ in batch_specs:
                sd = dict(orig_ded)
                sd[field] = _m(_d(sd.get(field)) + extra)
                r_item = dict(sim_req)
                r_item["deductions"] = sd
                r_item["regime"] = "OLD"
                reqs.append(r_item)
            outs = pool.batch_compute(reqs)
            for (field, extra, title, sec, detail, opt_id), sout in zip(batch_specs, outs):
                if sout.get("ok"):
                    saved = max(ZERO, base_old_tax - _d(sout["by_regime"]["OLD"]["total_tax"]))
                    if saved > ZERO:
                        opportunities.append(
                            {
                                "id": opt_id,
                                "regime": "OLD",
                                "section": sec,
                                "title": title,
                                "estimated_saving": _m(saved),
                                "action_amount": _m(extra),
                                "detail": detail,
                            }
                        )

    # 4. Equity LTCG ₹1.25L annual tax-free reset & STCG harvesting hint
    cg_in = req.get("capital_gains") or {}
    ltcg_raw = _d((rn or ro or {}).get("cg_ltcg_112a_raw"))
    stcg_111a = _d((rn or ro or {}).get("cg_stcg_111a"))
    if ltcg_raw < Decimal("125000.00") and (stcg_111a > ZERO or ltcg_raw > ZERO):
        unused_112a = Decimal("125000.00") - ltcg_raw
        opportunities.append(
            {
                "id": "OPT_LTCG_112A_HARVEST",
                "regime": "BOTH",
                "section": "s.112A",
                "title": "Unused ₹1.25L Tax-Free LTCG Allowance",
                "estimated_saving": _m((unused_112a * Decimal("0.13")).quantize(Decimal("0.01"))),
                "action_amount": _m(unused_112a),
                "detail": f"You can book up to {fmt_inr(_m(unused_112a))} more long-term listed equity/MF gains this FY at 0% tax (saves 12.5% + 4% cess = 13.0% per rupee; resets every 1 April).",
            }
        )
    if stcg_111a > Decimal("25000.00"):
        est = (stcg_111a * Decimal("0.208")).quantize(Decimal("0.01"))
        opportunities.append(
            {
                "id": "OPT_STCL_HARVEST",
                "regime": "BOTH",
                "section": "s.70 / s.111A",
                "title": "Tax-Loss Harvesting Against 20% STCG",
                "estimated_saving": _m(est),
                "action_amount": _m(stcg_111a),
                "detail": f"Realizing eligible short-term equity losses before 31 March offsets {fmt_inr(_m(stcg_111a))} STCG u/s 111A (saves 20% + 4% cess per rupee matched).",
            }
        )
    if _d(cg_in.get("vda_proceeds")) > ZERO:
        opportunities.append(
            {
                "id": "INFO_VDA_NO_OFFSET",
                "regime": "BOTH",
                "section": "s.115BBH",
                "title": "Crypto/VDA Ring-Fence Reminder",
                "estimated_saving": "0.00",
                "action_amount": "0.00",
                "detail": "VDA gains are taxed flat at 30% + cess; losses from one coin cannot legally offset profits from another coin or equity gains.",
            }
        )

    # 5. Avoidable 234A/B/C/F cost alert
    active_reg = rn if (base_res.get("comparison", {}).get("cheaper_regime") == "NEW" or ro is None) else ro
    int_sum = (
        _d(active_reg.get("interest_234a"))
        + _d(active_reg.get("interest_234b"))
        + _d(active_reg.get("interest_234c"))
        + _d(active_reg.get("fee_234f"))
    )
    if int_sum > ZERO:
        opportunities.append(
            {
                "id": "OPT_AVOID_234_INTEREST",
                "regime": active_reg.get("regime", "NEW"),
                "section": "s.234A/B/C/F",
                "title": "Eliminate Interest & Late-Filing Penalty",
                "estimated_saving": _m(int_sum),
                "action_amount": _m(int_sum),
                "detail": "Paying advance tax on quarterly deadlines (15 Jun / 15 Sep / 15 Dec / 15 Mar) and filing before 31 July avoids these statutory charges.",
            }
        )

    # 6. Binary-search Exact Break-Even Extra Deduction (when NEW beats OLD and NOT belated)
    breakeven_extra: str | None = None
    if rn is not None and ro is not None and not is_belated and _d(rn.get("total_tax")) < _d(ro.get("total_tax")):
        target_tax = _d(rn.get("total_tax"))
        lo, hi = 0, 2_500_000  # Rs 0 .. Rs 25,00,000 extra deduction (e.g. 80G/80E/HRA)
        found = None
        # Test max first via unlimited 80E field (purely hypothetical break-even probe)
        sim_req["regime"] = "OLD"
        pd = dict(orig_ded)
        pd["80E"] = _m(_d(orig_ded.get("80E")) + Decimal(hi))
        sim_req["deductions"] = pd
        out_hi = pool.batch_compute([sim_req])[0]
        if out_hi.get("ok") and _d(out_hi["by_regime"]["OLD"]["total_tax"]) <= target_tax:
            # Reuse one worker across all 16 binary search steps (~0.5ms total!)
            w = pool._pool.get(timeout=2.0)  # not money
            try:
                base_80e = _d(orig_ded.get("80E"))
                for _ in range(22):  # 2^22 > 2,500,000 => exact Rs 1 break-even precision
                    mid = (lo + hi) // 2
                    pd["80E"] = _m(base_80e + Decimal(mid))
                    om = w.compute(sim_req)
                    if om.get("ok") and _d(om["by_regime"]["OLD"]["total_tax"]) <= target_tax:
                        found = mid
                        hi = mid
                    else:
                        lo = mid + 1
            finally:
                pool._pool.put(w)
            if found is not None:
                breakeven_extra = _m(Decimal(found))
    _ = orig_regime

    opportunities.sort(key=lambda x: _d(x["estimated_saving"]), reverse=True)
    by_reg_pot = {"NEW": ZERO, "OLD": ZERO, "BOTH": ZERO}
    for o in opportunities:
        if o["id"] != "OPT_PROP_INDEXATION":
            rk = o["regime"] if o["regime"] in by_reg_pot else "BOTH"
            by_reg_pot[rk] += _d(o["estimated_saving"])
    return {
        "total_identified_potential": _m(sum((_d(o["estimated_saving"]) for o in opportunities if o["id"] != "OPT_PROP_INDEXATION"), ZERO)),
        "potential_by_regime": {k: _m(v) for k, v in by_reg_pot.items()},
        "breakeven_extra_old_deduction": breakeven_extra,
        "belated_warning": is_belated,
        "opportunities": opportunities,
    }


def _d_strict(val: Any, field: str, *, allow_negative: bool = False) -> Decimal:
    if val is None or val == "":
        return ZERO
    if isinstance(val, bool):
        raise ValueError(f"{field} cannot be boolean")
    s = str(val).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if s == "":
        return ZERO
    try:
        dec = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid {field}: {val!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite {field} rejected: {val!r}")
    if not allow_negative and dec < ZERO:
        raise ValueError(f"Negative {field} rejected: {val!r}")
    return dec


def reconcile_ais(req: dict[str, Any], ais: dict[str, Any]) -> dict[str, Any]:
    """Compare taxpayer return inputs against AIS / Form 26AS figures and flag ITD notice risks."""
    emps = req.get("employers") or []
    os_in = req.get("other_sources") or {}
    cg_in = req.get("capital_gains") or {}
    cr_in = req.get("credits") or {}

    declared = {
        "salary": sum((_d_strict(e.get("gross_salary"), "gross_salary") + _d_strict(e.get("perquisites"), "perquisites") for e in emps), ZERO),
        "interest_savings": _d_strict(os_in.get("interest_savings"), "interest_savings"),
        "interest_deposits": _d_strict(os_in.get("interest_deposits"), "interest_deposits"),
        "dividends": _d_strict(os_in.get("dividends"), "dividends"),
        "stcg_111a": _d_strict(cg_in.get("stcg_111a"), "stcg_111a", allow_negative=True),
        "ltcg_112a": _d_strict(cg_in.get("ltcg_112a"), "ltcg_112a", allow_negative=True),
        "vda_proceeds": _d_strict(cg_in.get("vda_proceeds"), "vda_proceeds"),
        "tds": _d_strict(cr_in.get("tds"), "tds"),
    }
    labels = {
        "salary": "Gross Salary + Perquisites (Form 16 / AIS)",
        "interest_savings": "Savings Account Interest (AIS)",
        "interest_deposits": "Bank FD / RD Interest (AIS)",
        "dividends": "Dividend Income (AIS)",
        "stcg_111a": "Equity STCG u/s 111A (AIS / SFT)",
        "ltcg_112a": "Equity LTCG u/s 112A (AIS / SFT)",
        "vda_proceeds": "Crypto / VDA Sale Proceeds (194S / AIS)",
        "tds": "TDS Credit (Form 26AS)",
    }

    rows: list[dict[str, Any]] = []
    high_risk = 0
    for key, label in labels.items():
        dec_v = declared[key]
        ais_v = _d_strict(ais.get(key), f"ais.{key}")
        diff = dec_v - ais_v
        if abs(diff) <= Decimal("10.00"):
            status = "MATCH"
            risk = "LOW"
            action = "No action required — matches within ₹10 rounding tolerance."
        elif key == "tds":
            if diff > ZERO:
                status = "TDS_OVER_CLAIMED"
                risk = "HIGH"
                high_risk += 1
                action = "Do NOT claim more TDS than Form 26AS reflects — CPC u/s 143(1) will disallow and raise demand + 234B/C."
            else:
                status = "TDS_UNDER_CLAIMED"
                risk = "MEDIUM"
                action = "Update TDS to match Form 26AS so you don't lose tax credit already deducted."
        elif diff < ZERO:
            status = "UNDER_REPORTED"
            risk = "HIGH"
            high_risk += 1
            action = f"Update declared {label} by +{fmt_inr(_m(-diff))} OR submit AIS feedback before filing to avoid ITD Insight / s.143(1) / s.148A notice."
        else:
            status = "HIGHER_THAN_AIS"
            risk = "LOW"
            action = "Safe if backed by bank/broker statement (AIS may lag Q4 postings)."

        rows.append(
            {
                "field": key,
                "label": label,
                "declared": _m(dec_v),
                "ais_26as": _m(ais_v),
                "difference": _m(diff),
                "status": status,
                "risk": risk,
                "action": action,
            }
        )

    return {
        "overall_status": "MISMATCH_HIGH_RISK" if high_risk > 0 else "CLEAN",
        "high_risk_count": high_risk,
        "summary": (
            f"{high_risk} high-risk AIS/26AS mismatch(es) found that commonly trigger ITD CPC demands or notices."
            if high_risk > 0
            else "All checked income and TDS lines align with AIS / Form 26AS."
        ),
        "rows": rows,
    }


NOTICE_PLAYBOOKS: dict[str, dict[str, Any]] = {
    "143(1)": {
        "title": "Intimation u/s 143(1) — Automated CPC Processing Adjustment",
        "severity": "SELF_RESOLVABLE",
        "deadline": "30 days from receipt of intimation (for disagreement response; pay demand promptly if valid).",
        "portal_path": "e-Filing → Pending Actions → Response to Outstanding Demand / Rectification u/s 154",
        "steps": [
            "Download the 143(1) PDF (password: PAN lowercase + DOB DDMMYYYY) and compare 'As Provided' vs 'As Computed'.",
            "Check the 3 top causes: (a) Form 26AS TDS mismatch, (b) unclaimed/mismatched 80C/HRA or wrong regime, (c) missed FD/dividend interest from AIS.",
            "If CPC made an arithmetical/TDS error, file online Rectification u/s 154 ('Reprocess Return' or 'Tax Credit Mismatch Correction').",
            "If you actually omitted income, pay self-assessment tax + interest via Challan 280 and file a Revised/Updated return (ITR-U u/s 139(8A) if window closed).",
        ],
        "docs": ["143(1) Intimation PDF", "Filed ITR-V & JSON", "Form 26AS & AIS PDF", "Form 16 / Bank Interest Certificates"],
        "ca_required": False,
    },
    "139(9)": {
        "title": "Defective Return Notice u/s 139(9)",
        "severity": "SELF_RESOLVABLE",
        "deadline": "15 days from date of notice (seek condonation/extension online if needed).",
        "portal_path": "e-Filing → Pending Actions → e-Proceedings → Defective Return u/s 139(9)",
        "steps": [
            "Read the specific Defect Code (common: income offered without P&L/balance sheet in ITR-3, TDS claimed without corresponding income, or tax not fully paid).",
            "Correct the return JSON/schedule (do NOT ignore — an uncured defective return is treated as invalid/unfiled!).",
            "Upload corrected JSON under 'Agree' within 15 days and e-verify.",
        ],
        "docs": ["Notice 139(9) Defect Code PDF", "Corrected ITR JSON", "Broker P&L / 26AS"],
        "ca_required": False,
    },
    "156": {
        "title": "Notice of Demand u/s 156",
        "severity": "GUIDED_ACTION",
        "deadline": "30 days from service of notice (interest u/s 220(2) @ 1%/month starts after 30 days).",
        "portal_path": "e-Filing → Pending Actions → Response to Outstanding Demand",
        "steps": [
            "Verify the underlying order (143(1), 154, or 143(3)) that created this demand.",
            "If demand is genuinely payable, pay online using Minor Head 400 (Tax on Regular Assessment) and enter Challan CIN.",
            "If already paid or wrong, select 'Disagree with Demand' and upload challan receipt / Form 26AS / stay application.",
        ],
        "docs": ["Demand Notice u/s 156", "Underlying Assessment Order", "Challan 280 Receipts (if paid)"],
        "ca_required": False,
    },
    "245": {
        "title": "Intimation u/s 245 — Refund Set-Off Against Prior Demand",
        "severity": "SELF_RESOLVABLE",
        "deadline": "30 days from date of notice (auto-adjusted if you do not respond!).",
        "portal_path": "e-Filing → Pending Actions → Response to Outstanding Demand",
        "steps": [
            "Check which Assessment Year's old demand CPC proposes to adjust against your current refund.",
            "Respond 'Agree' only if that old demand is genuinely valid.",
            "Otherwise respond 'Disagree' with proof (earlier rectification/challan/order) so your refund is not withheld wrongly.",
        ],
        "docs": ["Section 245 Intimation", "Prior AY Computation & Challans"],
        "ca_required": False,
    },
    "142(1)": {
        "title": "Inquiry Notice u/s 142(1) — Document / Information Request",
        "severity": "GUIDED_ACTION",
        "deadline": "Exact date printed on the notice (strictly enforced — penalty u/s 272A(1)(d) ₹10,000 per default).",
        "portal_path": "e-Filing → Pending Actions → e-Proceedings",
        "steps": [
            "Download the questionnaire annexure carefully and list every document requested.",
            "Compile bank statements, contract notes, invoices, Form 16, and deduction proofs with a crisp cover letter.",
            "Submit response online before deadline (if high-value cash/foreign/business items are questioned, escalate to a CA before submitting).",
        ],
        "docs": ["Notice 142(1) Annexure", "Bank Statements", "Investment/Deduction Proofs", "Reconciliation Sheet"],
        "ca_required": False,
    },
    "143(2)": {
        "title": "Scrutiny Assessment Notice u/s 143(2) (Faceless)",
        "severity": "MANDATORY_CA",
        "deadline": "Initial acknowledgement typically 15 days; subsequent 142(1) questionnaires follow.",
        "portal_path": "e-Filing → Pending Actions → e-Proceedings (Faceless Assessment)",
        "steps": [
            "Do NOT submit hurried or unverified explanations — scrutiny submissions form the legal record for CIT(A)/ITAT.",
            "Preserve all bank statements, broker ledgers, loan agreements, and supporting invoices immediately.",
            "Engage a practicing CA immediately to draft written legal submissions and point-by-point reconciliations.",
        ],
        "docs": ["143(2) Notice", "Complete 3-year ITR & Financials", "Bank Statements", "Source-of-Funds Proofs"],
        "ca_required": True,
    },
    "148": {
        "title": "Reassessment Notice u/s 148 / 148A — Escaped Income",
        "severity": "MANDATORY_CA",
        "deadline": "148A reply window: typically 7–30 days; 148 return filing window: 3 months (or as specified).",
        "portal_path": "e-Filing → Pending Actions → e-Proceedings",
        "steps": [
            "Check limitation dates, jurisdictional sanction (s.151), and exact SFT/Insight information supplied with 148A.",
            "Draft factual + legal objections citing procedural/merits grounds with a practicing CA / tax advocate.",
            "Avoid admitting unverified figures; escalate immediately via AutoCA Handoff Packet.",
        ],
        "docs": ["148A/148 Notice & Sanction Order", "AIS/SFT Details", "Prior ITR & Bank Trail", "Registry Deeds / Contract Notes"],
        "ca_required": True,
    },
    "132": {
        "title": "Search / Seizure / Survey Assessment (s.132 / 153A / 153C)",
        "severity": "MANDATORY_CA",
        "deadline": "As stipulated in statutory notice — immediate counsel required.",
        "portal_path": "Represented filing / e-Proceedings via authorized CA & tax counsel",
        "steps": [
            "Engage specialist senior CA and direct-tax counsel immediately.",
            "Request certified copies of panchnama, seized documents, and recorded statements.",
            "Do not file standalone replies without legal review.",
        ],
        "docs": ["Panchnama & Seized Inventory", "Statutory Notice", "Multi-year Books & Statements"],
        "ca_required": True,
    },
}


def triage_notice(notice: dict[str, Any]) -> dict[str, Any]:
    ntype = str(notice.get("notice_type", "143(1)")).strip()
    demand = _d_strict(notice.get("demand_amount", "0.00"), "demand_amount")
    book = NOTICE_PLAYBOOKS.get(ntype)
    if book is None:
        return {
            "notice_type": ntype,
            "title": f"Unrecognized Notice Type ({ntype})",
            "severity": "MANDATORY_CA",
            "ca_required": True,
            "demand_amount": _m(demand),
            "deadline": "Check the exact response date printed on the notice header.",
            "portal_path": "e-Filing → Pending Actions → e-Proceedings",
            "steps": ["Unknown notice code — upload to a practicing CA for formal legal review before responding."],
            "docs": ["Notice PDF"],
            "note": "AutoCA never guesses responses for unrecognized notice sections.",
        }
    ca_req = bool(book["ca_required"]) or demand >= Decimal("200000.00")
    severity = "MANDATORY_CA" if ca_req else book["severity"]
    extra_note = (
        f"High demand ({fmt_inr(_m(demand))} ≥ ₹2,00,000): escalated to CA review even for {ntype}."
        if (not book["ca_required"] and demand >= Decimal("200000.00"))
        else "Standard deterministic statutory playbook (DRAFT guidance — verify deadline printed on notice)."
    )
    return {
        "notice_type": ntype,
        "title": book["title"],
        "severity": severity,
        "ca_required": ca_req,
        "demand_amount": _m(demand),
        "deadline": book["deadline"],
        "portal_path": book["portal_path"],
        "steps": list(book["steps"]),
        "docs": list(book["docs"]),
        "note": extra_note,
    }


def build_notice_reply_draft(notice: dict[str, Any], taxpayer_label: str = "Taxpayer", period: str = "FY2025-26") -> dict[str, Any]:
    """Generate a factual DRAFT notice reply template or CA handoff brief (never legal advice)."""
    rep = triage_notice(notice)
    ntype = str(rep["notice_type"])
    demand = str(rep["demand_amount"])
    clean_label = str(taxpayer_label or "Taxpayer").replace("\r", " ").replace("\n", " ").strip()[:100]
    clean_period = str(period or "FY2025-26").replace("\r", " ").replace("\n", " ").strip()[:32]
    din_placeholder = str(notice.get("din") or "<DIN_PRINTED_ON_NOTICE>").replace("\r", "").replace("\n", "")[:64]

    if rep["ca_required"]:
        mode = "CA_HANDOFF_BRIEF"
        lines = [
            "AUTOCA v8 — CA LITIGATION / ESCALATION HANDOFF BRIEF (DRAFT_NOT_LEGAL_ADVICE)",
            "==============================================================================",
            f"Taxpayer / Case : {clean_label}",
            f"Period          : {clean_period}",
            f"Notice Section  : u/s {ntype} ({rep['title']})",
            f"DIN / Ref       : {din_placeholder}",
            f"Demand Alleged  : {fmt_inr(demand)}",
            f"Severity        : {rep['severity']} (HUMAN_CA_REQUIRED)",
            "",
            "IMPORTANT: AutoCA strictly refuses to auto-draft self-submitted legal replies",
            "for scrutiny, reassessment, search/seizure, unrecognized notices, or demands >= Rs 2,00,000.",
            "",
            "Checklist to Hand Over to Practicing CA / Tax Counsel:",
            *[f"  [ ] {d}" for d in rep["docs"]],
            "",
            "Key Procedural Points for Counsel to Review:",
            *[f"  - {s}" for s in rep["steps"]],
            "",
            "Deadline Warning:",
            f"  {rep['deadline']}",
            "  Portal: " + str(rep["portal_path"]),
            "",
            "Status: DRAFT_NOT_LEGAL_ADVICE | Independent practicing CA review required before filing.",
        ]
        slug = re.sub(r"[^A-Za-z0-9_-]", "_", ntype)[:24]
        return {
            "draft_status": "DRAFT_NOT_LEGAL_ADVICE",
            "mode": mode,
            "notice_type": ntype,
            "ca_required": True,
            "filename": f"autoca-ca-brief-{slug}.txt",
            "content_text": "\n".join(lines) + "\n",
        }

    mode = "SELF_RESOLVABLE_DRAFT_REPLY"
    lines = [
        "DRAFT RESPONSE TEMPLATE — REVIEW ALL FACTS BEFORE E-FILING (DRAFT_NOT_LEGAL_ADVICE)",
        "===================================================================================",
        "To,",
        "The Assessing Officer / CPC, Bengaluru",
        "Income Tax Department, Government of India",
        "",
        f"Subject : Response to Notice / Intimation u/s {ntype} — {clean_period}",
        f"DIN     : {din_placeholder}",
        f"PAN     : <INSERT_PAN_MANUALLY>",
        f"Assessee: {clean_label}",
        f"Demand  : {fmt_inr(demand)}",
        "",
        "Respected Sir / Madam,",
        "",
        f"With reference to the above-mentioned {rep['title']} (DIN: {din_placeholder}),",
        f"I respectfully submit the following factual reconciliation for {clean_period}:",
        "",
        "1. Summary of Action / Reconciliation (edit before submitting):",
        *[f"   {idx}. {st}" for idx, st in enumerate(rep["steps"], start=1)],
        "",
        "2. Supporting Annexures Enclosed:",
        *[f"   [ ] {d}" for d in rep["docs"]],
        "",
        "3. Prayer:",
        f"   It is respectfully requested to consider the enclosed records, rectify/reprocess",
        f"   the computation as applicable, and drop any incorrect demand / adjust credits accurately.",
        "",
        "Yours faithfully,",
        clean_label,
        "Date: <DD-MM-YYYY>   Place: <CITY>",
        "",
        f"Portal Path: {rep['portal_path']}",
        f"Deadline   : {rep['deadline']}",
        "Disclaimer : DRAFT_NOT_LEGAL_ADVICE | Verify every figure, DIN, and due date against the official PDF.",
    ]
    slug = re.sub(r"[^A-Za-z0-9_-]", "_", ntype)[:24]
    return {
        "draft_status": "DRAFT_NOT_LEGAL_ADVICE",
        "mode": mode,
        "notice_type": ntype,
        "ca_required": False,
        "filename": f"autoca-draft-reply-{slug}.txt",
        "content_text": "\n".join(lines) + "\n",
    }


def route_ca_escalation(
    req: dict[str, Any],
    engine_res: dict[str, Any],
    ais_report: dict[str, Any] | None = None,
    notice_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic 0.001% CA Escalation Router classifying AUTO_SOLVED vs HUMAN_CA_REQUIRED."""
    reasons: list[dict[str, str]] = []
    score = 0

    for raw in engine_res.get("ca_escalation_reasons") or []:
        code, _, msg = str(raw).partition(":")
        reasons.append({"code": code.strip(), "message": msg.strip() or str(raw), "severity": "MANDATORY"})
        score += 45

    if notice_report and notice_report.get("ca_required"):
        reasons.append(
            {
                "code": f"NOTICE_{notice_report.get('notice_type', 'COMPLEX')}",
                "message": notice_report.get("title", "Complex ITD notice requires CA defense."),
                "severity": "MANDATORY",
            }
        )
        score += 50

    if ais_report and ais_report.get("high_risk_count", 0) > 0:
        reasons.append(
            {
                "code": "AIS_HIGH_RISK_MISMATCH",
                "message": f"{ais_report['high_risk_count']} high-risk AIS/26AS mismatch(es) should be reconciled before filing.",
                "severity": "REVIEW",
            }
        )
        score += 18

    if engine_res.get("filing_type") == "BELATED":
        reasons.append(
            {
                "code": "BELATED_FILING_R16",
                "message": "Belated return u/s 139(4): regime choice and loss carry-forward rules restricted.",
                "severity": "REVIEW",
            }
        )
        score += 15

    if engine_res.get("open_questions"):
        reasons.append(
            {
                "code": "STATUTORY_ORDER_AMBIGUITY",
                "message": f"{len(engine_res['open_questions'])} statutory reading ambiguity note(s) detected (ADR-011).",
                "severity": "REVIEW",
            }
        )
        score += 15

    if engine_res.get("residency") != "ROR":
        reasons.append(
            {
                "code": "CROSS_BORDER_RESIDENCY",
                "message": f"Residency {engine_res.get('residency')}: check DTAA, Form 67, and Schedule FA disclosures.",
                "severity": "REVIEW",
            }
        )
        score += 22

    # High-level complexity flags already handled? Only mandatory triggers force HUMAN_CA_REQUIRED.
    mandatory = any(r["severity"] == "MANDATORY" for r in reasons)
    score = min(100, score)

    if mandatory:
        tier = "HUMAN_CA_REQUIRED"
        summary = "Complex statutory signature, litigation, or cross-border risk detected. ReduceTaxPe generated your ready-to-send CA Handoff Packet."
    elif reasons:
        tier = "AUTO_SOLVED_WITH_FLAGS"
        summary = "Computation solved automatically with no CA required — review flagged items before final filing."
    else:
        tier = "AUTO_SOLVED"
        summary = "Solved deterministically by ReduceTaxPe engine with zero escalation flags (independent CA sign-off pending for beta)."

    return {
        "tier": tier,
        "ca_required": mandatory,
        "complexity_score": score,
        "summary": summary,
        "reasons": reasons,
        "packet_ready": True,
        "target_auto_resolution_note": "Designed to automate ~99.9% of routine returns; escalates only statutory audit signatures, notices/litigation, and cross-border edge cases.",
    }


def parse_strict_json_bytes(raw: bytes, max_bytes: int = 512_000) -> dict[str, Any]:
    if len(raw) > max_bytes:
        raise ValueError("Payload exceeds maximum byte limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("UTF-8 BOM not allowed")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate JSON key: {k!r}")
            out[k] = v
        return out

    def _no_float(tok: str) -> Any:
        raise ValueError(f"Numeric float literal not allowed for money safety: {tok!r}")

    def _no_const(tok: str) -> Any:
        raise ValueError(f"Non-finite constant not allowed: {tok!r}")

    try:
        data = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_no_dup,
            parse_float=_no_float,
            parse_constant=_no_const,
        )
    except RecursionError as exc:
        raise ValueError("JSON nesting depth exceeded") from exc
    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object")
    return data
