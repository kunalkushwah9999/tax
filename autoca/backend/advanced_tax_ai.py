"""Deterministic Indian Tax Critical-Thinking & Multi-Year Planning Advisor (Phase 31).

Pure statutory rules + exact Decimal arithmetic + C++20 simulations (zero LLM, zero invented rules):
  - 3-year s.115BAC(6) Form 10-IEA regime lock-in optimizer (business/professional taxpayers)
  - s.112A Rs 1.25L tax-free gain harvesting + s.70/s.74 tax-loss harvesting (blocks VDA 115BBH)
  - Form 15G / 15H & s.197 lower/nil TDS certificate eligibility checker
  - s.56(2)(x) gift taxation classifier (Rs 50,000 all-or-nothing cliff trap!)
  - s.64(1A) / 64(1)(iv) / 64(2) family & HUF clubbing trap detector
  - 12-rule pre-filing ITD scrutiny / s.143(1) / s.148A / s.270A red-flag risk engine

Honesty guarantee: never fabricates CA approvals, filing readiness, or tax advice guarantees.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .engine_pool import CppEnginePool, CppEngineRegistry
from .importers import GRANDFATHER_DATE, _is_long_term_holding, _parse_date

ZERO = Decimal("0.00")
EXEMPT_GIFT_OCCASIONS = frozenset({"RELATIVE", "MARRIAGE", "WILL", "INHERITANCE", "LOCAL_AUTHORITY", "CHARITABLE_12AB"})
LTCG_112A_EXEMPT = Decimal("125000.00")


def _d(raw: Any, field: str, *, allow_negative: bool = False) -> Decimal:
    if raw in (None, ""):
        return ZERO
    if isinstance(raw, bool):
        raise ValueError(f"{field} cannot be boolean")
    s = str(raw).replace(",", "").strip()
    if s == "":
        return ZERO
    try:
        dec = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal for {field}: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal rejected for {field}")
    if not allow_negative and dec < ZERO:
        raise ValueError(f"Negative decimal rejected for {field}")
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _m(v: Decimal) -> str:
    q = v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{ZERO if q == ZERO else q:.2f}"


def plan_3yr_regime_lockin_10iea(cfg: dict[str, Any], pool: CppEnginePool) -> dict[str, Any]:
    """Simulate 3-year s.115BAC(6) Form 10-IEA once-in-a-lifetime opt-out/re-entry trajectories."""
    years = cfg.get("years")
    if not isinstance(years, list) or len(years) != 3:
        raise ValueError("regime_3yr_plan.years must contain exactly 3 year objects")
    dob = str(cfg.get("dob") or "1990-01-01")
    residency = str(cfg.get("residency") or "ROR")
    has_biz = bool(cfg.get("has_business_income", True))

    reqs = []
    for idx, yr in enumerate(years):
        if not isinstance(yr, dict):
            raise ValueError(f"years[{idx}] must be an object")
        profit = _d(yr.get("business_profit"), f"years[{idx}].business_profit")
        sal = _d(yr.get("salary"), f"years[{idx}].salary")
        d80c = _d(yr.get("deductions_80c"), f"years[{idx}].deductions_80c")
        d80d = _d(yr.get("deductions_80d"), f"years[{idx}].deductions_80d")
        reqs.append({
            "taxpayer": {"dob": dob, "residency": residency},
            "regime": "BOTH",
            "employers": [{"gross_salary": _m(sal)}] if sal > ZERO else [],
            "business": {"regular_net_profit": _m(profit)} if (has_biz and profit > ZERO) else {},
            "deductions": {"80C": _m(d80c), "80D": _m(d80d)},
        })
    outs = pool.batch_compute(reqs)
    yr_new = [_d(o["by_regime"]["NEW"]["total_tax"], "tax") for o in outs]
    yr_old = [_d(o["by_regime"]["OLD"]["total_tax"], "tax") for o in outs]

    # Business taxpayers can opt out to OLD via Form 10-IEA, and re-enter NEW only ONCE (permanently locked!)
    paths = [
        {"path": "STAY_NEW_ALL_3Y", "choices": ["NEW", "NEW", "NEW"], "total_tax_3y": yr_new[0] + yr_new[1] + yr_new[2], "lock_in_triggered": False},
        {"path": "OLD_ALL_3Y", "choices": ["OLD", "OLD", "OLD"], "total_tax_3y": yr_old[0] + yr_old[1] + yr_old[2], "lock_in_triggered": False},
        {"path": "OLD_Y1_THEN_LOCK_NEW", "choices": ["OLD", "NEW", "NEW"], "total_tax_3y": yr_old[0] + yr_new[1] + yr_new[2], "lock_in_triggered": has_biz},
        {"path": "OLD_Y1_Y2_THEN_LOCK_NEW", "choices": ["OLD", "OLD", "NEW"], "total_tax_3y": yr_old[0] + yr_old[1] + yr_new[2], "lock_in_triggered": has_biz},
    ]
    if not has_biz:
        # Salaried/non-business can switch freely every year!
        opt_choices = ["OLD" if yr_old[i] < yr_new[i] else "NEW" for i in range(3)]
        opt_tot = sum(min(yr_old[i], yr_new[i]) for i in range(3))
        paths.append({"path": "FREE_YEARLY_OPTIMAL", "choices": opt_choices, "total_tax_3y": opt_tot, "lock_in_triggered": False})

    best = min(paths, key=lambda x: x["total_tax_3y"])
    stay_new = paths[0]["total_tax_3y"]
    return {
        "has_business_income": has_biz,
        "form_10iea_trap_active": has_biz,
        "yearly_comparison": [
            {"year": i + 1, "new_tax": _m(yr_new[i]), "old_tax": _m(yr_old[i])}
            for i in range(3)
        ],
        "paths": [
            {**p, "total_tax_3y": _m(p["total_tax_3y"])}
            for p in paths
        ],
        "recommended_path": best["path"],
        "recommended_choices": best["choices"],
        "estimated_3y_savings_vs_stay_new": _m(max(ZERO, stay_new - best["total_tax_3y"])),
        "warning": (
            "s.115BAC(6): Once a business/professional taxpayer switches from OLD back to NEW, they CANNOT opt back into OLD in future years while business income continues."
            if has_biz else "Non-business taxpayer may pick OLD vs NEW independently each year (timely s.139(1) filing)."
        ),
    }


def optimize_tax_loss_and_112a_harvesting(
    lots: list[dict[str, Any]],
    realized_stcg_111a: Any = "0.00",
    realized_ltcg_112a: Any = "0.00",
    realized_ltcg_112: Any = "0.00",
    *,
    as_of_date: str = "2026-03-20",
) -> dict[str, Any]:
    """Compute tax-free s.112A gain harvesting (Rs 1.25L) and optimal s.70/74 loss harvesting (blocks VDA)."""
    if not isinstance(lots, list):
        raise ValueError("unrealized_lots must be a JSON array")
    ref_dt = _parse_date(as_of_date) or date(2026, 3, 20)
    r_stcg = _d(realized_stcg_111a, "realized_stcg_111a", allow_negative=True)
    r_112a = _d(realized_ltcg_112a, "realized_ltcg_112a", allow_negative=True)
    r_112 = _d(realized_ltcg_112, "realized_ltcg_112", allow_negative=True)
    headroom_112a = LTCG_112A_EXEMPT if r_112a <= ZERO else max(ZERO, LTCG_112A_EXEMPT - r_112a)

    gain_112a_lots: list[dict[str, Any]] = []
    stcl_lots: list[dict[str, Any]] = []
    ltcl_lots: list[dict[str, Any]] = []
    blocked_vda: list[str] = []

    for idx, row in enumerate(lots[:500]):
        if not isinstance(row, dict):
            raise ValueError(f"unrealized_lots[{idx}] must be an object")
        sym = str(row.get("symbol") or f"LOT_{idx + 1}").strip().upper()[:40]
        at = str(row.get("asset_type") or "EQUITY").strip().upper()
        if at in ("CRYPTO", "VDA", "VIRTUAL_DIGITAL_ASSET"):
            blocked_vda.append(sym)
            continue
        b_dt = _parse_date(row.get("buy_date"))
        qty = _d(row.get("quantity"), f"lot[{idx}].quantity")
        cost_u = _d(row.get("cost_per_share"), f"lot[{idx}].cost_per_share")
        cmp_u = _d(row.get("current_price"), f"lot[{idx}].current_price")
        fmv_u = _d(row.get("fmv_2018_per_share", "0"), f"lot[{idx}].fmv_2018_per_share")
        is_eq = at in ("EQUITY", "EQUITY_MF", "LISTED_EQUITY", "STOCK")
        stt_paid = bool(row.get("stt_paid", True))
        is_lt = _is_long_term_holding(b_dt, ref_dt, 12 if is_eq else 24)
        eff_cost = qty * cost_u
        sale_val = qty * cmp_u
        if is_eq and stt_paid and is_lt and b_dt is not None and b_dt <= GRANDFATHER_DATE and fmv_u > ZERO:
            eff_cost = max(eff_cost, min(qty * fmv_u, sale_val))
        pnl = (sale_val - eff_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if is_eq and stt_paid and is_lt and pnl > ZERO:
            gain_112a_lots.append({"symbol": sym, "gain": pnl})
        elif not is_lt and pnl < ZERO:
            stcl_lots.append({"symbol": sym, "loss": -pnl})
        elif is_lt and pnl < ZERO:
            ltcl_lots.append({"symbol": sym, "loss": -pnl})

    # 1. Free 112A gain harvesting (saves 12.5% * 1.04 = 13.0% on harvested <= headroom)
    rem_hr = headroom_112a
    harvest_gains: list[dict[str, str]] = []
    gain_harvested = ZERO
    for gl in sorted(gain_112a_lots, key=lambda x: x["gain"], reverse=True):
        if rem_hr <= ZERO:
            break
        take = min(gl["gain"], rem_hr)
        rem_hr -= take
        gain_harvested += take
        harvest_gains.append({"symbol": gl["symbol"], "harvest_gain": _m(take), "future_tax_saved_est": _m(take * Decimal("0.13"))})

    # 2. Optimal STCL harvesting: hit 20% STCG first (20.8% incl. cess), then taxable LTCG (13.0%)!
    rem_stcg = r_stcg
    rem_taxable_ltcg = max(ZERO, r_112a - LTCG_112A_EXEMPT) + r_112
    loss_actions: list[dict[str, str]] = []
    tax_saved_loss = ZERO
    for sl in sorted(stcl_lots, key=lambda x: x["loss"], reverse=True):
        avail = sl["loss"]
        if rem_stcg > ZERO:
            u = min(avail, rem_stcg)
            rem_stcg -= u
            avail -= u
            sav = u * Decimal("0.208")
            tax_saved_loss += sav
            loss_actions.append({"symbol": sl["symbol"], "type": "STCL_VS_111A_STCG", "loss_used": _m(u), "tax_saved_est": _m(sav)})
        if avail > ZERO and rem_taxable_ltcg > ZERO:
            u = min(avail, rem_taxable_ltcg)
            rem_taxable_ltcg -= u
            avail -= u
            sav = u * Decimal("0.13")
            tax_saved_loss += sav
            loss_actions.append({"symbol": sl["symbol"], "type": "STCL_VS_LTCG", "loss_used": _m(u), "tax_saved_est": _m(sav)})

    # 3. LTCL harvesting: ONLY against taxable LTCG (s.74)
    for ll in sorted(ltcl_lots, key=lambda x: x["loss"], reverse=True):
        if rem_taxable_ltcg <= ZERO:
            break
        u = min(ll["loss"], rem_taxable_ltcg)
        rem_taxable_ltcg -= u
        sav = u * Decimal("0.13")
        tax_saved_loss += sav
        loss_actions.append({"symbol": ll["symbol"], "type": "LTCL_VS_LTCG", "loss_used": _m(u), "tax_saved_est": _m(sav)})

    return {
        "as_of_date": ref_dt.isoformat(),
        "ltcg_112a_headroom_available": _m(headroom_112a),
        "tax_free_112a_gain_harvested": _m(gain_harvested),
        "gain_harvest_actions": harvest_gains,
        "loss_harvest_actions": loss_actions,
        "estimated_tax_saved_loss_harvest": _m(tax_saved_loss),
        "estimated_future_tax_saved_gain_harvest": _m(gain_harvested * Decimal("0.13")),
        "blocked_vda_no_harvest_115bbh": blocked_vda,
        "warning": "Account for STT/brokerage/stamp duty before executing trades; s.115BBH bars crypto loss harvesting.",
    }


def classify_gifts_56_2_x(gifts: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact s.56(2)(x) aggregate Rs 50,000 cliff trap (if > Rs 50k, ENTIRE amount taxable!)."""
    if not isinstance(gifts, list):
        raise ValueError("gifts must be a JSON array")
    exempt_tot = ZERO
    non_exempt_tot = ZERO
    rows: list[dict[str, Any]] = []
    for idx, g in enumerate(gifts[:200]):
        if not isinstance(g, dict):
            raise ValueError(f"gifts[{idx}] must be an object")
        amt = _d(g.get("amount"), f"gifts[{idx}].amount")
        occ = str(g.get("occasion") or "OTHER").strip().upper()
        exempt = occ in EXEMPT_GIFT_OCCASIONS
        if exempt:
            exempt_tot += amt
        else:
            non_exempt_tot += amt
        rows.append({"occasion": occ, "amount": _m(amt), "exempt": exempt})
    taxable = non_exempt_tot if non_exempt_tot > Decimal("50000.00") else ZERO
    return {
        "section": "s.56(2)(x)",
        "exempt_total": _m(exempt_tot),
        "non_exempt_total": _m(non_exempt_tot),
        "cliff_50k_breached": non_exempt_tot > Decimal("50000.00"),
        "taxable_gift_income": _m(taxable),
        "note": "Under s.56(2)(x), once aggregate non-exempt gifts exceed Rs 50,000 in a FY, the ENTIRE sum is taxable (not just the excess).",
        "items": rows,
    }


def check_clubbing_64_traps(family: dict[str, Any], regime: str = "NEW") -> dict[str, Any]:
    """Detect s.64(1A) minor-child, s.64(1)(iv) spouse transfer, and s.64(2) HUF gift clubbing traps."""
    reg = str(regime or "NEW").strip().upper()
    flags: list[dict[str, str]] = []
    clubbed_add = ZERO
    minor_list = family.get("minor_child_incomes")
    if isinstance(minor_list, list) and minor_list:
        taxable_minor = ZERO
        exemp = ZERO
        for idx, mv in enumerate(minor_list):
            inc_i = _d(mv, f"minor_child_incomes[{idx}]")
            ex_i = min(inc_i, Decimal("1500.00")) if reg == "OLD" else ZERO
            exemp += ex_i
            taxable_minor += max(ZERO, inc_i - ex_i)
        if taxable_minor > ZERO or exemp > ZERO:
            clubbed_add += taxable_minor
            flags.append({
                "code": "S64_1A_MINOR_CLUBBING",
                "section": "s.64(1A) / s.10(32)",
                "detail": f"Club Rs {_m(taxable_minor)} in higher-earning parent's hands (Rs {_m(exemp)} per-child s.10(32) exemption in {reg} regime).",
            })
    else:
        minor_count = int(family.get("minor_children_with_income") or 0)
        if minor_count < 0 or isinstance(family.get("minor_children_with_income"), bool):
            raise ValueError("minor_children_with_income must be a non-negative integer")
        minor_inc = _d(family.get("minor_total_passive_income"), "minor_total_passive_income")
        if minor_count > 0 and minor_inc > ZERO:
            exemp = Decimal("1500.00") * Decimal(minor_count) if reg == "OLD" else ZERO
            taxable_minor = max(ZERO, minor_inc - exemp)
            clubbed_add += taxable_minor
            flags.append({
                "code": "S64_1A_MINOR_CLUBBING",
                "section": "s.64(1A) / s.10(32)",
                "detail": f"Club Rs {_m(taxable_minor)} in higher-earning parent's hands (Rs {_m(exemp)} exemption in {reg} regime).",
            })
    if family.get("spouse_asset_transfer_without_consideration") is True:
        flags.append({
            "code": "S64_1_IV_SPOUSE_CLUBBING",
            "section": "s.64(1)(iv)",
            "detail": "Income from assets transferred to spouse without adequate consideration is clubbed back with transferor.",
        })
    if family.get("gift_to_huf_without_consideration") is True:
        flags.append({
            "code": "S64_2_HUF_CLUBBING",
            "section": "s.64(2)",
            "detail": "Self-acquired property converted/gifted to own HUF triggers income clubbing back to the member (consider third-party/will corpus).",
        })
    return {"clubbed_income_estimate": _m(clubbed_add), "flags": flags}


def check_15g_15h_and_197(engine_res: dict[str, Any], tds_projected: Any, regime: str = "NEW") -> dict[str, Any]:
    """Check Form 15G (<60), Form 15H (60+), and s.197 lower/nil TDS certificate eligibility."""
    reg = "OLD" if str(regime).upper() == "OLD" else "NEW"
    r = (engine_res.get("by_regime") or {}).get(reg) or {}
    age_cat = str(engine_res.get("age_category") or "BELOW_60")
    is_resident = str(engine_res.get("residency") or "ROR").upper() in ("ROR", "RNOR")
    ti = _d(r.get("total_income_rounded"), "ti")
    tax = _d(r.get("total_tax"), "tax")
    tds = _d(tds_projected, "tds_projected")
    basic_ex = (
        Decimal("500000.00") if (is_resident and reg == "OLD" and age_cat == "SUPER_SENIOR")
        else Decimal("300000.00") if (is_resident and reg == "OLD" and age_cat == "SENIOR")
        else Decimal("250000.00") if reg == "OLD"
        else Decimal("400000.00")
    )
    elig_15g = is_resident and (age_cat == "BELOW_60") and (tax == ZERO) and (ti <= basic_ex)
    elig_15h = is_resident and (age_cat in ("SENIOR", "SUPER_SENIOR")) and (tax == ZERO)
    elig_197 = (tds > tax) and ((tds - tax) >= Decimal("10000.00") or (tax > ZERO and (tds - tax) * Decimal("4") >= tax))
    return {
        "regime_evaluated": reg,
        "age_category": age_cat,
        "form_15g_eligible": elig_15g,
        "form_15h_eligible": elig_15h,
        "sec_197_lower_tds_recommended": elig_197,
        "excess_tds_estimated": _m(max(ZERO, tds - tax)),
    }


def audit_prefiling_red_flags(
    req: dict[str, Any],
    engine_res: dict[str, Any],
    *,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic 12-rule pre-filing ITD scrutiny / s.143(1) / s.148A / s.270A red-flag scan."""
    m = meta or {}
    r_new = (engine_res.get("by_regime") or {}).get("NEW") or {}
    r_old = (engine_res.get("by_regime") or {}).get("OLD") or {}
    ref = r_old if (engine_res.get("comparison", {}).get("cheaper_regime") == "OLD") else (r_new or r_old)
    gti = _d(ref.get("gross_total_income"), "gti")
    ch6a = _d(ref.get("chapter_via_deductions"), "ch6a")
    tds = _d((req.get("credits") or {}).get("tds"), "tds")
    os_in = req.get("other_sources") or {}
    cg_in = req.get("capital_gains") or {}
    biz_in = req.get("business") or {}
    emps = req.get("employers") or []
    flags: list[dict[str, Any]] = []
    score = 0

    def _add(code: str, section: str, pts: int, sev: str, msg: str, fix: str) -> None:
        nonlocal score
        score += pts
        flags.append({"code": code, "section": section, "severity": sev, "points": pts, "message": msg, "fix": fix})

    if m.get("ais_under_reported") is True:
        _add("AIS_UNDER_REPORTING", "s.143(1)/s.148A", 28, "HIGH", "Declared income is below AIS/26AS.", "Reconcile AIS & submit feedback or declare full amount.")
    total_rent = sum((_d(e.get("rent_paid"), "rent") for e in emps if isinstance(e, dict)), ZERO)
    if total_rent > Decimal("100000.00") and not m.get("landlord_pan_available"):
        _add("HRA_LANDLORD_PAN_REQUIRED", "Rule 2A", 14, "MEDIUM", "Annual rent > Rs 1L requires landlord PAN.", "Collect landlord PAN & rent agreement/bank proofs.")
    if total_rent > Decimal("600000.00"):
        _add("HRA_194IB_TDS_RISK", "s.194-IB", 18, "HIGH", "Rent > Rs 50,000/mo triggers 2% TDS u/s 194-IB (Form 26QC).", "Deduct & deposit 2% via Form 26QC in March / vacating month.")
    if _d(m.get("cash_deposit_savings_fy"), "cash_dep") >= Decimal("1000000.00"):
        _add("CASH_DEPOSIT_SFT_10L", "SFT-004 / s.69A", 25, "HIGH", "Cash deposits >= Rs 10L in savings trigger automatic SFT reporting.", "Prepare documented cash-source trail (withdrawals/business sales).")
    if _d(m.get("credit_card_spend_fy"), "cc_spend") >= Decimal("1000000.00"):
        _add("CREDIT_CARD_SFT_10L", "SFT-006", 15, "MEDIUM", "Credit card payment >= Rs 10L triggers automatic SFT reporting.", "Ensure spend aligns with declared income/reimbursements.")
    if ref.get("audit_44ab_required"):
        _add("LOW_MARGIN_44AD_AUDIT_RISK", "s.44AB / 3CD", 30, "CRITICAL", "Tax audit threshold or sub-6%/8% presumptive profit triggered.", "Obtain CA-signed Form 3CA/3CB-3CD with UDIN.")
    if (req.get("complexity") or {}).get("foreign_assets_or_income") and not m.get("schedule_fa_ready"):
        _add("FOREIGN_ASSET_BM_ACT_PENALTY", "Black Money Act s.43", 35, "CRITICAL", "Undisclosed foreign asset carries Rs 10L/yr penalty (excl. movable <= Rs 20L FA 2024).", "Complete Schedule FA (peak/closing exact-date SBI TTBR) & Form 67 if FTC claimed.")
    if _d(m.get("ais_26as_tds"), "ais_tds") > ZERO and tds > _d(m.get("ais_26as_tds"), "ais_tds") + Decimal("10.00"):
        _add("TDS_OVERCLAIM_VS_26AS", "s.143(1)", 22, "HIGH", "Claimed TDS exceeds Form 26AS credit.", "Match TDS strictly to 26AS or ask deductor to revise 24Q/26Q.")
    belated_losses = any(
        _d(cg_in.get(k), k, allow_negative=True) < ZERO
        for k in ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112_no_index")
    ) or any(
        _d(biz_in.get(k), k, allow_negative=True) < ZERO
        for k in ("fno_net_profit", "speculative_net_profit", "regular_net_profit")
    )
    if engine_res.get("filing_type") == "BELATED" and belated_losses:
        _add("S80_BELATED_LOSS_FORFEITURE", "s.80 / s.139(4)", 18, "HIGH", "Belated filing forfeits capital and business/F&O/speculative loss carry-forward (HP loss u/s 71B remains allowed).", "File on or before s.139(1) due date to protect loss lots.")
    if gti > Decimal("500000.00") and ch6a * Decimal("100") > gti * Decimal("35"):
        _add("HIGH_DEDUCTION_RATIO_35PCT", "CPC / s.143(1)", 16, "MEDIUM", "Chapter VI-A deductions exceed 35% of gross total income.", "Retain all receipts/bank proofs (80C/80D/80G/80E) against verification notice.")
    if _d(m.get("ais_194s_vda"), "vda") > ZERO and _d(cg_in.get("vda_proceeds"), "vda_p") == ZERO:
        _add("CRYPTO_194S_MISSING_VDA", "s.115BBH / 194S", 26, "HIGH", "AIS reflects s.194S TDS but Schedule VDA is blank.", "Report full VDA proceeds/cost in Schedule VDA (flat 30%, no loss offset).")
    if _d(os_in.get("agricultural_income"), "agri") > Decimal("500000.00"):
        _add("HIGH_AGRI_PROOF_REQUIRED", "s.10(1)", 12, "MEDIUM", "Agricultural income > Rs 5L commonly verified for land/mandi records.", "Keep land records, crop bills, and bank realization proofs.")
    ad_dig = _d(biz_in.get("ad_digital_turnover"), "ad_dig")
    ad_cash = _d(biz_in.get("ad_cash_turnover"), "ad_cash")
    ad_tot = ad_dig + ad_cash
    if ad_tot > Decimal("30000000.00"):
        _add("S44AD_INELIGIBLE_OVER_3CR", "s.44AD / s.44AB", 30, "CRITICAL", "Total s.44AD turnover exceeds maximum Rs 3 Cr cap.", "Maintain books of account, file ITR-3, and obtain s.44AB audit if applicable.")
    elif ad_tot > Decimal("20000000.00") and (ad_cash * Decimal("100") > ad_tot * Decimal("5")):
        _add("S44AD_CASH_OVER_5PCT_BREACH", "s.44AD proviso", 22, "HIGH", "Turnover is Rs 2–3 Cr but cash receipts exceed 5%, disqualifying enhanced Rs 3 Cr limit.", "Switch to regular books / ITR-3 and verify s.44AB audit threshold.")
    elif ad_tot > Decimal("20000000.00"):
        _add("S44AD_TURNOVER_CHECK", "s.44AD", 12, "MEDIUM", "Turnover is Rs 2–3 Cr — verify cash receipts <= 5% for enhanced s.44AD limit.", "Audit digital vs cash bank splits before filing ITR-4.")

    score = min(100, score)
    band = "CRITICAL" if score >= 60 else ("HIGH" if score >= 35 else ("MEDIUM" if score >= 15 else "LOW"))
    return {
        "risk_score_0_100": score,
        "risk_band": band,
        "flag_count": len(flags),
        "penalty_note_270a": "Under s.270A: under-reporting attracts 50% penalty; misreporting/false claims attract 200% penalty.",
        "flags": flags,
    }


def run_critical_advisor(payload: dict[str, Any], registry: CppEngineRegistry) -> dict[str, Any]:
    """Run all deterministic critical-thinking tax analyses in one endpoint call."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    period = str(payload.get("period") or "FY2025-26").strip()
    pool = registry.get(period)
    rd = payload.get("return_data") if isinstance(payload.get("return_data"), dict) else {}
    eng_res = pool.compute(rd) if rd else {"ok": True, "by_regime": {"NEW": {}, "OLD": {}}, "comparison": {}, "age_category": "BELOW_60", "filing_type": "ORIGINAL"}

    out: dict[str, Any] = {"ok": True, "period": period, "claims": {"independent_ca_approved": False, "approved": False, "ai_llm_used": False}}
    if isinstance(payload.get("regime_3yr_plan"), dict):
        out["regime_3yr_plan"] = plan_3yr_regime_lockin_10iea(payload["regime_3yr_plan"], pool)
    if isinstance(payload.get("harvesting"), dict):
        hv = payload["harvesting"]
        out["harvesting"] = optimize_tax_loss_and_112a_harvesting(
            hv.get("unrealized_lots") or [],
            hv.get("realized_stcg_111a", "0.00"),
            hv.get("realized_ltcg_112a", "0.00"),
            hv.get("realized_ltcg_112", "0.00"),
            as_of_date=str(hv.get("as_of_date") or "2026-03-20"),
        )
    if payload.get("gifts") is not None:
        out["gifts_56_2_x"] = classify_gifts_56_2_x(payload["gifts"])
    if isinstance(payload.get("family"), dict):
        out["clubbing_64"] = check_clubbing_64_traps(payload["family"], str(payload.get("regime") or "NEW"))
    tds_p = ((rd.get("credits") or {}).get("tds") if isinstance(rd, dict) else None) or payload.get("tds_projected", "0.00")
    out["forms_15gh_197"] = check_15g_15h_and_197(eng_res, tds_p, str(payload.get("regime") or "NEW"))
    out["red_flag_audit"] = audit_prefiling_red_flags(rd, eng_res, meta=payload.get("audit_meta") if isinstance(payload.get("audit_meta"), dict) else None)
    return out


DEMO_ADVISOR_PAYLOAD: dict[str, Any] = {
    "period": "FY2025-26",
    "regime": "NEW",
    "return_data": {
        "taxpayer": {"dob": "1988-05-10", "residency": "ROR"},
        "regime": "BOTH",
        "employers": [{"gross_salary": "2400000.00", "rent_paid": "660000.00", "hra_received": "360000.00", "basic_plus_da": "1200000.00"}],
        "deductions": {"80C": "150000.00", "80D": "25000.00"},
        "credits": {"tds": "360000.00"},
    },
    "regime_3yr_plan": {
        "dob": "1988-05-10",
        "has_business_income": True,
        "years": [
            {"business_profit": "1800000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"},
            {"business_profit": "2800000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"},
            {"business_profit": "4200000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"},
        ],
    },
    "harvesting": {
        "as_of_date": "2026-03-20",
        "realized_stcg_111a": "100000.00",
        "realized_ltcg_112a": "35000.00",
        "unrealized_lots": [
            {"symbol": "NIFTYBEES", "asset_type": "EQUITY_MF", "buy_date": "2024-01-10", "quantity": "100", "cost_per_share": "200.00", "current_price": "1100.00"},
            {"symbol": "LOSSCO", "asset_type": "EQUITY", "buy_date": "2025-09-15", "quantity": "100", "cost_per_share": "900.00", "current_price": "300.00"},
            {"symbol": "BTC", "asset_type": "CRYPTO", "buy_date": "2024-06-01", "quantity": "1", "cost_per_share": "500000.00", "current_price": "300000.00"},
        ],
    },
    "gifts": [
        {"occasion": "MARRIAGE", "amount": "200000.00"},
        {"occasion": "OTHER", "amount": "30000.00"},
        {"occasion": "OTHER", "amount": "25000.00"},
    ],
    "family": {"minor_children_with_income": 1, "minor_total_passive_income": "12000.00", "spouse_asset_transfer_without_consideration": True},
    "audit_meta": {"landlord_pan_available": False, "cash_deposit_savings_fy": "1200000.00", "ais_194s_vda": "50000.00"},
}
