"""Independent pure-Python Decimal/exact-paise tax verifier v2 (Path B v2).

Covers surcharge (10/15/25/37% + 15% special cap + marginal relief at 50L/1Cr/2Cr/5Cr),
Capital Gains (STCG 111A, LTCG 112A 1.25L exempt, LTCG 112 no-index & CII-indexed 20%,
54/54EC/54F caps, VDA 115BBH 30%, FY25-26 vs TY26-27 buyback switch), Presumptive Business
(44AD 6%/8%, 44ADA 50%, regular/F&O/speculative), House Property, Chapter VI-A, BFLA/s.80,
unused basic exemption shift, agricultural partial integration, and s.288A/B rounding.

Reads ONLY versioned JSON params (params_fy2526.json / params_ty2627.json) and NEVER calls
the C++20 engine binary. Always keeps independent CA approval claims strictly False.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any

PARAMS_DIR = Path(__file__).resolve().parent.parent / "cpp_engine"
PAISE = 100
_PERIOD_RE = re.compile(r"^(FY|TY)(20[2-9][0-9])-([0-9]{2})$")

EXTENDED_VERIFIED_FIELDS: tuple[str, ...] = (
    "gross_total_income",
    "chapter_via_deductions",
    "total_income_rounded",
    "slab_tax",
    "special_rate_tax",
    "rebate_87a",
    "marginal_relief_87a",
    "surcharge",
    "cess",
    "total_tax",
    "biz_44ad",
    "biz_44ada",
    "cg_ltcg_112a_taxable",
    "cg_vda_115bbh",
)

_PARAMS_CACHE: dict[tuple[str, str], dict[str, Any]] = {}


def _clear_params_cache() -> None:
    _PARAMS_CACHE.clear()


def _discover_params_files(params_dir: Path) -> tuple[dict[str, Path], dict[str, str]]:
    files: dict[str, Path] = {}
    aliases: dict[str, str] = {}
    if params_dir.is_dir():
        for fp in sorted(params_dir.glob("params_*.json")):
            try:
                meta = json.loads(fp.read_text(encoding="utf-8"))
                per = str(meta.get("period") or "").strip()
            except (OSError, ValueError):
                continue
            m = _PERIOD_RE.fullmatch(per)
            if not m:
                continue
            files[per] = fp
            aliases[per.upper()] = per
            aliases[f"{m.group(1)}{m.group(2)[2:]}{m.group(3)}"] = per
            aliases[f"{m.group(2)}-{m.group(3)}"] = per
            aliases[f"{m.group(1)} {m.group(2)}-{m.group(3)}"] = per
            if per == "FY2025-26":
                aliases["AY2026-27"] = per
                aliases["ITA_1961"] = per
            elif per == "TY2026-27":
                aliases["ITA_2025"] = per
    return files, aliases


def _load_params(period: str, *, params_dir: Path | None = None) -> dict[str, Any]:
    pdir = Path(params_dir) if params_dir is not None else PARAMS_DIR
    files, aliases = _discover_params_files(pdir)
    key = str(period or "FY2025-26").strip().upper()
    canon = aliases.get(key)
    if canon is None or canon not in files:
        allowed = ", ".join(sorted(files.keys()))
        raise ValueError(f"Unsupported tax period: {period!r} (allowed: {allowed})")
    ck = (str(pdir.resolve()), canon)
    if ck not in _PARAMS_CACHE:
        _PARAMS_CACHE[ck] = json.loads(files[canon].read_text(encoding="utf-8"))
    return _PARAMS_CACHE[ck]


def _p(val: Any) -> int:
    """Strict decimal-to-exact-integer-paise parser (no float arithmetic)."""
    if val in (None, ""):
        return 0
    if isinstance(val, bool):
        raise ValueError(f"Boolean is not a valid money value: {val!r}")
    s = str(val).strip()
    if not s:
        return 0
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid money string: {val!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite money value: {val!r}")
    return int((d * Decimal(PAISE)).to_integral_exact()) if d.as_tuple().exponent >= -2 else int((d * Decimal(PAISE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _fmt(paise: int) -> str:
    if paise == 0:
        return "0.00"
    sign = "-" if paise < 0 else ""
    a = abs(paise)
    return f"{sign}{a // PAISE}.{a % PAISE:02d}"


def _mul_bps(amount_paise: int, bps: int, round_half_up: bool = True) -> int:
    if amount_paise == 0 or bps == 0:
        return 0
    neg = (amount_paise < 0) ^ (bps < 0)
    prod = abs(amount_paise) * abs(bps)
    q, rem = divmod(prod, 10000)
    if round_half_up and rem >= 5000:
        q += 1
    return -q if neg else q


def _mul_frac_down(amount_paise: int, num: int, den: int) -> int:
    if den <= 0 or amount_paise == 0 or num == 0:
        return 0
    neg = (amount_paise < 0) ^ (num < 0)
    q = (abs(amount_paise) * abs(num)) // den
    return -q if neg else q


def _round_10_statutory(paise: int) -> int:
    """Section 288A/288B: drop paise, round rupee digit >= 5 up to nearest Rs 10."""
    if paise <= 0:
        return 0
    rupees = paise // PAISE
    rem = rupees % 10
    if rem >= 5:
        rupees += 10 - rem
    else:
        rupees -= rem
    return rupees * PAISE


def _derive_age_cat(dob: str, ref_year: int) -> str:
    if not isinstance(dob, str) or len(dob) != 10 or dob[4] != "-" or dob[7] != "-":
        return "BELOW_60"
    try:
        y, m, d = int(dob[0:4]), int(dob[5:7]), int(dob[8:10])
    except ValueError:
        return "BELOW_60"
    if not (1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31):
        return "BELOW_60"
    age = ref_year - y
    if m > 4 or (m == 4 and d > 1):
        age -= 1
    if age >= 80:
        return "SUPER_SENIOR"
    if age >= 60:
        return "SENIOR"
    return "BELOW_60"


def _slab_tax(ti: int, slabs: list[dict[str, Any]]) -> int:
    if ti <= 0:
        return 0
    tax = 0
    prev = 0
    for band in slabs:
        up_to_raw = band["up_to"]
        rate_bps = int(band["rate_bps"])
        if up_to_raw is None:
            if ti > prev:
                tax += _mul_bps(ti - prev, rate_bps, True)
            break
        up_to = _p(up_to_raw)
        if ti > prev:
            taxable_slice = min(ti, up_to) - prev
            tax += _mul_bps(taxable_slice, rate_bps, True)
        prev = up_to
        if ti <= up_to:
            break
    return tax


def _surcharge_rate_bps(ti: int, sc_bands: list[dict[str, Any]], is_new: bool) -> int:
    rate = 0
    for b in sc_bands:
        if ti > _p(b["above"]):
            rate = int(b["rate_new_bps"] if is_new else b["rate_old_bps"])
    return rate


def _raw_surcharge(capped_tax: int, uncapped_tax: int, capped_inc: int, uncapped_inc: int, sc_bands: list[dict[str, Any]], cap_bps: int, is_new: bool) -> int:
    total_inc = capped_inc + uncapped_inc
    if total_inc <= 5_000_000 * PAISE:
        return 0
    full_rate = _surcharge_rate_bps(total_inc, sc_bands, is_new)
    capped_rate = min(full_rate, cap_bps)
    uncapped_rate = full_rate
    if uncapped_inc <= 20_000_000 * PAISE and uncapped_rate > cap_bps:
        uncapped_rate = cap_bps
    elif 20_000_000 * PAISE < uncapped_inc <= 50_000_000 * PAISE and uncapped_rate > 2500:
        uncapped_rate = 2500
    return _mul_bps(capped_tax, capped_rate, True) + _mul_bps(uncapped_tax, uncapped_rate, True)


def _absorb(loss: int, gain: int) -> tuple[int, int]:
    used = min(loss, gain)
    return loss - used, gain - used


def _compute_regime(req: dict[str, Any], params: dict[str, Any], is_new: bool) -> dict[str, Any]:
    tp = req.get("taxpayer") if isinstance(req.get("taxpayer"), dict) else {}
    residency = str(tp.get("residency") or "ROR").upper()
    is_resident = residency in ("ROR", "RNOR")
    age_cat = _derive_age_cat(str(tp.get("dob") or ""), int(params["age_ref_year"]))

    slabs_cfg = params["slabs"]
    if is_new:
        slabs = slabs_cfg["new"]
    elif is_resident and age_cat == "SUPER_SENIOR":
        slabs = slabs_cfg["old_super_senior"]
    elif is_resident and age_cat == "SENIOR":
        slabs = slabs_cfg["old_senior"]
    else:
        slabs = slabs_cfg["old_below_60"]
    basic_exemp = _p(slabs[0]["up_to"]) if slabs and int(slabs[0]["rate_bps"]) == 0 and slabs[0]["up_to"] is not None else 0

    sal_cfg = params["salary"]
    hp_cfg = params["house_property"]
    biz_cfg = params["business"]
    cg_cfg = params["capital_gains"]
    os_cfg = params["other_sources"]
    ded_cfg = params["deductions"]

    # 1. Salary (s.15-17)
    total_gross = total_perq = total_basic = total_hra_received = total_hra_ex = total_pt = total_emp_nps = 0
    is_govt_emp = False
    for emp in (req.get("employers") or []):
        if not isinstance(emp, dict):
            continue
        g = _p(emp.get("gross_salary"))
        pq = _p(emp.get("perquisites"))
        bas = _p(emp.get("basic_plus_da"))
        hra = _p(emp.get("hra_received"))
        rent = _p(emp.get("rent_paid"))
        pt = _p(emp.get("professional_tax"))
        nps2 = _p(emp.get("employer_nps_80ccd2"))
        for fname, fval in (
            ("gross_salary", g),
            ("perquisites", pq),
            ("basic_plus_da", bas),
            ("hra_received", hra),
            ("rent_paid", rent),
            ("professional_tax", pt),
            ("employer_nps_80ccd2", nps2),
        ):
            if fval < 0:
                raise ValueError(f"Employer {fname} must be >= 0 (got {_fmt(fval)})")
        total_gross += g
        total_perq += pq
        total_basic += bas
        total_hra_received += hra
        total_pt += pt
        total_emp_nps += nps2
        if str(emp.get("employer_type") or "PRIVATE").upper() in ("CENTRAL_GOVT", "STATE_GOVT"):
            is_govt_emp = True
        if not is_new and hra > 0 and rent > 0 and bas > 0:
            raw_city = emp.get("city")
            if isinstance(raw_city, str) and raw_city.strip():
                cu = raw_city.strip().upper()
                cu = {
                    "BANGALORE": "BENGALURU",
                    "BOMBAY": "MUMBAI",
                    "CALCUTTA": "KOLKATA",
                    "MADRAS": "CHENNAI",
                }.get(cu, cu)
                metro_list = sal_cfg.get("hra_metro_cities") or ["MUMBAI", "DELHI", "KOLKATA", "CHENNAI"]
                metro = cu in {str(x).strip().upper() for x in metro_list}
            else:
                metro = bool(emp.get("metro_city", False))
            r1 = hra
            r2 = max(0, rent - _mul_bps(bas, int(sal_cfg["hra_rent_floor_bps"]), False))
            r3 = _mul_bps(bas, int(sal_cfg["hra_metro_bps"] if metro else sal_cfg["hra_non_metro_bps"]), False)
            total_hra_ex += min(r1, r2, r3)

    gross_plus_perq = total_gross + total_perq
    gross_after_ex = max(0, gross_plus_perq - total_hra_ex)
    std_ded = min(gross_after_ex, _p(sal_cfg["standard_deduction_new" if is_new else "standard_deduction_old"])) if gross_after_ex > 0 else 0
    pt_ded = min(min(total_pt, _p(sal_cfg["professional_tax_cap_old"])), gross_after_ex - std_ded) if (not is_new and gross_after_ex > std_ded) else 0
    salary_net = max(0, gross_after_ex - std_ded - pt_ded)

    # 2. House Property (s.22-24)
    sop_acq_used = sop_rep_used = hp_lop_sum = hp_sop_loss = 0
    for hp in (req.get("house_properties") or []):
        if not isinstance(hp, dict):
            continue
        htype = str(hp.get("type") or "SELF_OCCUPIED").upper()
        share_pct = int(hp.get("ownership_pct", 100))
        share_pct = max(0, min(100, share_pct))
        share_bps = share_pct * 100
        tot_int = _mul_bps(max(0, _p(hp.get("interest_paid"))) + max(0, _p(hp.get("pre_construction_interest_one_fifth"))), share_bps, True)
        if htype == "SELF_OCCUPIED":
            if not is_new:
                if bool(hp.get("repair_only_loan", False)):
                    allow = min(tot_int, max(0, _p(hp_cfg["sop_interest_cap_basic_old"]) - sop_rep_used))
                    sop_rep_used += allow
                    allow = min(allow, max(0, _p(hp_cfg["sop_interest_cap_enhanced_old"]) - sop_acq_used))
                    sop_acq_used += allow
                    hp_sop_loss -= allow
                else:
                    allow = min(tot_int, max(0, _p(hp_cfg["sop_interest_cap_enhanced_old"]) - sop_acq_used))
                    sop_acq_used += allow
                    hp_sop_loss -= allow
        else:
            nav = max(0, _mul_bps(max(0, _p(hp.get("annual_rent"))) - max(0, _p(hp.get("municipal_taxes"))), share_bps, True))
            sd = _mul_bps(nav, int(hp_cfg["standard_deduction_bps"]), False)
            hp_lop_sum += nav - sd - tot_int
    hp_net_raw = hp_lop_sum + hp_sop_loss

    # 3. Business / Profession / Presumptive (44AD / 44ADA / F&O / Speculative)
    biz = req.get("business") if isinstance(req.get("business"), dict) else {}
    b_44ad = b_44ada = b_reg = b_spec = 0
    ad_dig = max(0, _p(biz.get("ad_digital_turnover")))
    ad_cash = max(0, _p(biz.get("ad_cash_turnover")))
    ad_decl = _p(biz.get("ad_declared_profit"))
    ad_tot = ad_dig + ad_cash
    if ad_tot > 0:
        min_ad = _mul_bps(ad_dig, int(biz_cfg["sec_44ad_rate_digital_bps"]), True) + _mul_bps(ad_cash, int(biz_cfg["sec_44ad_rate_cash_bps"]), True)
        b_44ad = max(min_ad, ad_decl)

    ada_gr = max(0, _p(biz.get("ada_gross_receipts")))
    ada_decl = _p(biz.get("ada_declared_profit"))
    if ada_gr > 0:
        min_ada = _mul_bps(ada_gr, int(biz_cfg["sec_44ada_rate_bps"]), True)
        b_44ada = max(min_ada, ada_decl)

    b_reg = _p(biz.get("regular_net_profit")) + _p(biz.get("fno_net_profit"))
    b_spec = _p(biz.get("speculative_net_profit"))
    biz_non_spec_raw = b_44ad + b_44ada + b_reg

    # 4. Capital Gains (s.111A, 112A, 112, pre-2024 CII property, VDA 115BBH, buyback)
    cg = req.get("capital_gains") if isinstance(req.get("capital_gains"), dict) else {}
    stcg_norm = stcg_111a = ltcg_112a = ltcg_112_no_idx = ltcg_112_idx_gain = 0
    stcl_cy = ltcl_cy = vda_gain = buyback_div = 0

    bb_proc = _p(cg.get("buyback_proceeds"))
    bb_cost = max(0, _p(cg.get("buyback_cost")))
    if bb_proc > 0:
        if bool(cg_cfg.get("buyback_as_capital_gains", False)):
            bb_gain = bb_proc - bb_cost
            if bool(cg.get("buyback_is_ltcg", False)):
                if bb_gain < 0:
                    ltcl_cy += -bb_gain
                else:
                    ltcg_112a += bb_gain
            else:
                if bb_gain < 0:
                    stcl_cy += -bb_gain
                else:
                    stcg_111a += bb_gain
        else:
            buyback_div = bb_proc
            if bb_cost > 0:
                ltcl_cy += bb_cost

    sn = _p(cg.get("stcg_normal"))
    s111 = _p(cg.get("stcg_111a"))
    l112a = _p(cg.get("ltcg_112a"))
    l112 = _p(cg.get("ltcg_112_no_index"))
    if sn < 0:
        stcl_cy += -sn
    else:
        stcg_norm += sn
    if s111 < 0:
        stcl_cy += -s111
    else:
        stcg_111a += s111
    if l112a < 0:
        ltcl_cy += -l112a
    else:
        ltcg_112a += l112a
    if l112 < 0:
        ltcl_cy += -l112
    else:
        ltcg_112_no_idx += l112

    ex_54_used = min(max(0, _p(cg.get("exemption_54"))), _p(cg_cfg["sec_54_54f_cap"]))
    ex_54ec_used = min(max(0, _p(cg.get("exemption_54ec"))), _p(cg_cfg["sec_54ec_cap"]))
    ex_54f_used = min(max(0, _p(cg.get("exemption_54f"))), _p(cg_cfg["sec_54_54f_cap"]))

    cii_table = params.get("cii_table") or {}
    cii_sell = int(cg_cfg["cii_fy2526"])
    for pr in (cg.get("pre_2024_properties") or []):
        if not isinstance(pr, dict):
            continue
        sale = _p(pr.get("sale_price"))
        cost = _p(pr.get("cost_actual"))
        pex = max(0, _p(pr.get("exemption_54_54ec")))
        if sale <= 0 and cost <= 0:
            continue
        buy_yr = str(int(pr.get("purchase_fy_start", 2015)))
        cii_buy = int(cii_table.get(buy_yr, 100) or 100)
        cost_indexed = _mul_frac_down(cost, cii_sell, cii_buy)
        g_no_idx = sale - cost - pex
        g_idx = sale - cost_indexed - pex
        t_no_idx = _mul_bps(g_no_idx, int(cg_cfg["ltcg_112_no_index_rate_bps"]), True) if g_no_idx > 0 else 0
        t_idx = _mul_bps(g_idx, int(cg_cfg["ltcg_112_indexed_rate_bps"]), True) if g_idx > 0 else 0
        if is_resident and t_idx < t_no_idx:
            ltcg_112_idx_gain += max(0, g_idx)
        else:
            if g_no_idx < 0:
                ltcl_cy += -g_no_idx
            else:
                ltcg_112_no_idx += g_no_idx

    rem_ex = ex_54_used + ex_54ec_used + ex_54f_used
    if rem_ex > 0 and ltcg_112_no_idx > 0:
        u = min(rem_ex, ltcg_112_no_idx)
        ltcg_112_no_idx -= u
        rem_ex -= u
    if rem_ex > 0 and ltcg_112_idx_gain > 0:
        u = min(rem_ex, ltcg_112_idx_gain)
        ltcg_112_idx_gain -= u
        rem_ex -= u
    if rem_ex > 0 and ltcg_112a > 0:
        ltcg_112a -= min(rem_ex, ltcg_112a)

    vda_proc = _p(cg.get("vda_proceeds"))
    vda_cost = max(0, _p(cg.get("vda_cost")))
    if vda_proc > 0 or vda_cost > 0:
        vda_gain = max(0, vda_proc - vda_cost)

    # 5. Other Sources & Agricultural Income
    os_in = req.get("other_sources") if isinstance(req.get("other_sources"), dict) else {}
    os_sav = max(0, _p(os_in.get("interest_savings")))
    os_fd = max(0, _p(os_in.get("interest_deposits")))
    os_ref = max(0, _p(os_in.get("interest_refund")))
    os_div = max(0, _p(os_in.get("dividends")))
    os_fp = max(0, _p(os_in.get("family_pension")))
    os_gifts = _p(os_in.get("gifts_non_relative"))
    os_win_115bb = max(0, _p(os_in.get("winnings_115bb")))
    os_win_115bbj = max(0, _p(os_in.get("online_games_115bbj")))
    agri_inc = max(0, _p(os_in.get("agricultural_income")))

    fp_ded = 0
    if os_fp > 0:
        fp_cap = _p(os_cfg["family_pension_cap_new" if is_new else "family_pension_cap_old"])
        fp_ded = min(fp_cap, _mul_frac_down(os_fp, int(os_cfg["family_pension_fraction_num"]), int(os_cfg["family_pension_fraction_den"])))
    taxable_gift = os_gifts if os_gifts > _p(os_cfg["gift_threshold_56_2_x"]) else 0
    os_div += buyback_div
    os_normal = os_sav + os_fd + os_ref + os_div + max(0, os_fp - fp_ded) + taxable_gift

    # 6. Loss Set-off & BFLA (s.70-74, s.80)
    bf = req.get("brought_forward_losses") if isinstance(req.get("brought_forward_losses"), dict) else {}
    bf_hp = _p(bf.get("hp_loss"))
    bf_biz = _p(bf.get("business_loss"))
    bf_spec = _p(bf.get("speculative_loss"))
    bf_stcl = _p(bf.get("stcl"))
    bf_ltcl = _p(bf.get("ltcl"))
    if not bool(bf.get("filed_within_due_date", True)):
        bf_biz = bf_spec = bf_stcl = bf_ltcl = 0

    h_sal = salary_net
    h_biz = max(0, biz_non_spec_raw)
    biz_loss_cy = -biz_non_spec_raw if biz_non_spec_raw < 0 else 0
    h_spec = max(0, b_spec)
    spec_loss_cy = -b_spec if b_spec < 0 else 0
    h_os = os_normal
    h_hp_pos = max(0, hp_net_raw)
    hp_loss_cy = -hp_net_raw if hp_net_raw < 0 else 0

    spec_loss_cy, h_spec = _absorb(spec_loss_cy, h_spec)

    ex_112a = _p(cg_cfg["ltcg_112a_exemption"])
    stcl_cy, stcg_norm = _absorb(stcl_cy, stcg_norm)
    stcl_cy, stcg_111a = _absorb(stcl_cy, stcg_111a)
    stcl_cy, ltcg_112_idx_gain = _absorb(stcl_cy, ltcg_112_idx_gain)
    stcl_cy, ltcg_112_no_idx = _absorb(stcl_cy, ltcg_112_no_idx)
    l112a_exc = max(0, ltcg_112a - ex_112a)
    l112a_base = min(ltcg_112a, ex_112a)
    stcl_cy, l112a_exc = _absorb(stcl_cy, l112a_exc)
    ltcl_cy, ltcg_112_idx_gain = _absorb(ltcl_cy, ltcg_112_idx_gain)
    ltcl_cy, ltcg_112_no_idx = _absorb(ltcl_cy, ltcg_112_no_idx)
    ltcl_cy, l112a_exc = _absorb(ltcl_cy, l112a_exc)
    ltcg_112a = l112a_base + l112a_exc

    hp_inter_cap = _p(hp_cfg["inter_head_loss_cap_new" if is_new else "inter_head_loss_cap_old"])
    hp_inter_avail = min(hp_loss_cy, hp_inter_cap)
    hp_inter_avail, h_os = _absorb(hp_inter_avail, h_os)
    hp_inter_avail, h_biz = _absorb(hp_inter_avail, h_biz)
    hp_inter_avail, h_spec = _absorb(hp_inter_avail, h_spec)
    hp_inter_avail, h_sal = _absorb(hp_inter_avail, h_sal)
    hp_inter_avail, stcg_norm = _absorb(hp_inter_avail, stcg_norm)
    hp_inter_avail, stcg_111a = _absorb(hp_inter_avail, stcg_111a)
    hp_inter_avail, ltcg_112_idx_gain = _absorb(hp_inter_avail, ltcg_112_idx_gain)
    hp_inter_avail, ltcg_112_no_idx = _absorb(hp_inter_avail, ltcg_112_no_idx)
    l112a_exc = max(0, ltcg_112a - ex_112a)
    l112a_base = min(ltcg_112a, ex_112a)
    hp_inter_avail, l112a_exc = _absorb(hp_inter_avail, l112a_exc)
    ltcg_112a = l112a_base + l112a_exc

    biz_loss_cy, h_spec = _absorb(biz_loss_cy, h_spec)
    biz_loss_cy, h_hp_pos = _absorb(biz_loss_cy, h_hp_pos)
    biz_loss_cy, h_os = _absorb(biz_loss_cy, h_os)
    biz_loss_cy, stcg_norm = _absorb(biz_loss_cy, stcg_norm)
    biz_loss_cy, stcg_111a = _absorb(biz_loss_cy, stcg_111a)
    biz_loss_cy, ltcg_112_idx_gain = _absorb(biz_loss_cy, ltcg_112_idx_gain)
    biz_loss_cy, ltcg_112_no_idx = _absorb(biz_loss_cy, ltcg_112_no_idx)
    l112a_exc = max(0, ltcg_112a - ex_112a)
    l112a_base = min(ltcg_112a, ex_112a)
    biz_loss_cy, l112a_exc = _absorb(biz_loss_cy, l112a_exc)
    ltcg_112a = l112a_base + l112a_exc

    if not is_new and bf_hp > 0:
        bf_hp, h_hp_pos = _absorb(bf_hp, h_hp_pos)
    if bf_biz > 0:
        bf_biz, h_biz = _absorb(bf_biz, h_biz)
        bf_biz, h_spec = _absorb(bf_biz, h_spec)
    if bf_spec > 0:
        bf_spec, h_spec = _absorb(bf_spec, h_spec)
    if bf_stcl > 0:
        bf_stcl, stcg_norm = _absorb(bf_stcl, stcg_norm)
        bf_stcl, stcg_111a = _absorb(bf_stcl, stcg_111a)
        bf_stcl, ltcg_112_idx_gain = _absorb(bf_stcl, ltcg_112_idx_gain)
        bf_stcl, ltcg_112_no_idx = _absorb(bf_stcl, ltcg_112_no_idx)
        l112a_exc = max(0, ltcg_112a - ex_112a)
        l112a_base = min(ltcg_112a, ex_112a)
        bf_stcl, l112a_exc = _absorb(bf_stcl, l112a_exc)
        ltcg_112a = l112a_base + l112a_exc
    if bf_ltcl > 0:
        bf_ltcl, ltcg_112_idx_gain = _absorb(bf_ltcl, ltcg_112_idx_gain)
        bf_ltcl, ltcg_112_no_idx = _absorb(bf_ltcl, ltcg_112_no_idx)
        l112a_exc = max(0, ltcg_112a - ex_112a)
        l112a_base = min(ltcg_112a, ex_112a)
        bf_ltcl, l112a_exc = _absorb(bf_ltcl, l112a_exc)
        ltcg_112a = l112a_base + l112a_exc

    ltcg_112a_taxable = max(0, ltcg_112a - ex_112a)

    # 7. Gross Total Income
    gti_normal = h_sal + h_hp_pos + h_biz + h_spec + stcg_norm + h_os
    gti_special = stcg_111a + ltcg_112a + ltcg_112_no_idx + ltcg_112_idx_gain + vda_gain + os_win_115bb + os_win_115bbj
    gti_total = gti_normal + gti_special

    # 8. Chapter VI-A Deductions
    ded = req.get("deductions") if isinstance(req.get("deductions"), dict) else {}
    cash_80g_lim = _p(ded_cfg["cash_80g_limit"])
    c80g_100 = max(0, _p(ded.get("80G_100_unlimited")))
    c80g_50 = max(0, _p(ded.get("80G_50_unlimited")))
    c80g_100_lim = max(0, _p(ded.get("80G_100_limited")))
    c80g_50_lim = max(0, _p(ded.get("80G_50_limited")))
    c80g_cash = max(0, _p(ded.get("80G_cash_portion")))
    used_80g_list = False
    raw_dlist = ded.get("80G_donations")
    if raw_dlist is not None:
        if not isinstance(raw_dlist, list):
            raise ValueError("deductions.80G_donations must be a list")
        has_legacy_80g = any(v > 0 for v in (c80g_100, c80g_50, c80g_100_lim, c80g_50_lim, c80g_cash))
        if has_legacy_80g and len(raw_dlist) > 0:
            raise ValueError("Specify either deductions.80G_donations list or legacy 80G_* scalar fields, not both")
        if len(raw_dlist) > 0:
            used_80g_list = True
        valid_80g_buckets = {
            "80G_100_unlimited",
            "80G_50_unlimited",
            "80G_100_limited",
            "80G_50_limited",
        }
        non_cash_modes = {
            "BANK", "BANK_TRANSFER", "UPI", "CHEQUE", "DD", "DRAFT",
            "CARD", "CREDIT_CARD", "DEBIT_CARD", "NEFT", "RTGS", "IMPS",
            "ELECTRONIC", "ONLINE", "NETBANKING",
        }
        for item in raw_dlist:
            if not isinstance(item, dict):
                raise ValueError("Each deductions.80G_donations entry must be a dict")
            bucket = item.get("bucket")
            if not isinstance(bucket, str) or bucket not in valid_80g_buckets:
                raise ValueError(f"Invalid deductions.80G_donations[].bucket: {bucket!r}")
            raw_mode = item.get("payment_mode")
            mode_u = raw_mode.upper() if isinstance(raw_mode, str) else ""
            is_cash = mode_u == "CASH"
            if not is_cash and mode_u not in non_cash_modes:
                raise ValueError(f"Invalid deductions.80G_donations[].payment_mode: {mode_u!r}")
            raw_amt = item.get("amount")
            if raw_amt is None or isinstance(raw_amt, (bool, float)) or not isinstance(raw_amt, str):
                raise ValueError("deductions.80G_donations[].amount must be a decimal string")
            amt = _p(raw_amt)
            if amt < 0:
                raise ValueError("deductions.80G_donations[].amount cannot be negative")
            if is_cash and amt > cash_80g_lim:
                continue  # s.80G(5D): entire donation disallowed when paid in cash > Rs 2,000
            if bucket == "80G_100_unlimited":
                c80g_100 += amt
            elif bucket == "80G_50_unlimited":
                c80g_50 += amt
            elif bucket == "80G_100_limited":
                c80g_100_lim += amt
            else:
                c80g_50_lim += amt
    c80ccd2_raw = total_emp_nps + max(0, _p(ded.get("80CCD_2")))
    if bool(ded.get("is_govt_employer", False)):
        is_govt_emp = True
    rate_nps2 = int(ded_cfg["rate_80ccd_2_new_all_bps"] if is_new else (ded_cfg["rate_80ccd_2_old_govt_bps"] if is_govt_emp else ded_cfg["rate_80ccd_2_old_private_bps"]))
    base_nps2 = total_basic if total_basic > 0 else total_gross
    ded_80ccd2 = min(c80ccd2_raw, _mul_bps(base_nps2, rate_nps2, False)) if c80ccd2_raw > 0 else 0

    if not is_new:
        self_sen = is_resident and (age_cat in ("SENIOR", "SUPER_SENIOR"))
        par_sen = bool(ded.get("parents_senior", False))
        sev_dis = bool(ded.get("severe_disability", False))
        sev_80u = bool(ded.get("80U_severe", sev_dis))
        sev_80dd = bool(ded.get("80DD_severe", sev_dis))
        ddb_sen = bool(ded.get("ddb_senior", self_sen))

        d_80c = min(max(0, _p(ded.get("80C"))), _p(ded_cfg["cap_80c_combined"]))
        d_80ccd1b = min(max(0, _p(ded.get("80CCD_1B"))), _p(ded_cfg["cap_80ccd_1b"]))
        sb_cap = _p(ded_cfg["cap_80d_self_senior" if self_sen else "cap_80d_self_base"])
        pb_cap = _p(ded_cfg["cap_80d_parents_senior" if par_sen else "cap_80d_parents_base"])
        prev_ok = min(max(0, _p(ded.get("80D_preventive"))), _p(ded_cfg["cap_80d_preventive"]))
        d_self_base = min(max(0, _p(ded.get("80D"))), sb_cap)
        d_self = min(d_self_base + prev_ok, sb_cap)
        prev_rem = max(0, prev_ok - (d_self - d_self_base))
        d_80d = d_self + min(max(0, _p(ded.get("80D_parents"))) + prev_rem, pb_cap)
        d_80e = max(0, _p(ded.get("80E")))
        d_80eeb = min(max(0, _p(ded.get("80EEB"))), _p(ded_cfg["cap_80eeb"]))
        c80ddb = _p(ded.get("80DDB"))
        d_80ddb = min(c80ddb, _p(ded_cfg["cap_80ddb_senior" if ddb_sen else "cap_80ddb_normal"])) if (is_resident and c80ddb > 0) else 0
        d_80u_dd = 0
        if is_resident and _p(ded.get("80U")) > 0:
            d_80u_dd += _p(ded_cfg["cap_80u_severe" if sev_80u else "cap_80u_normal"])
        if is_resident and _p(ded.get("80DD")) > 0:
            d_80u_dd += _p(ded_cfg["cap_80u_severe" if sev_80dd else "cap_80u_normal"])
        d_80tta_ttb = min(os_sav + os_fd, _p(ded_cfg["cap_80ttb"])) if self_sen else min(os_sav, _p(ded_cfg["cap_80tta"]))

        pre_via = d_80c + d_80ccd1b + ded_80ccd2 + d_80d + d_80e + d_80eeb + d_80ddb + d_80u_dd + d_80tta_ttb
        ati = max(0, gti_normal - pre_via)
        if not used_80g_list and c80g_cash > cash_80g_lim:
            # Fail-closed for legacy scalar input: peel cash from highest-benefit buckets first.
            rem_cash = c80g_cash
            rem_cash, c80g_100 = _absorb(rem_cash, c80g_100)
            rem_cash, c80g_100_lim = _absorb(rem_cash, c80g_100_lim)
            rem_cash, c80g_50 = _absorb(rem_cash, c80g_50)
            rem_cash, c80g_50_lim = _absorb(rem_cash, c80g_50_lim)
        q_lim = _mul_bps(ati, 1000, False)
        g100l = min(c80g_100_lim, q_lim)
        g50l = _mul_bps(min(c80g_50_lim, max(0, q_lim - g100l)), 5000, False)
        d_80g = c80g_100 + _mul_bps(c80g_50, 5000, False) + g100l + g50l
        c80gg_rent = _p(ded.get("80GG_rent_paid"))
        d_80gg = 0
        if c80gg_rent > 0 and total_hra_received == 0:
            d_80gg = min(_p(ded_cfg["cap_80gg_monthly"]) * 12, _mul_bps(ati, 2500, False), max(0, c80gg_rent - _mul_bps(ati, 1000, False)))
        chapter_via_total = min(pre_via + d_80g + d_80gg, gti_normal)
    else:
        chapter_via_total = min(ded_80ccd2, gti_normal)

    # 9. Total Income & s.288A Rounding
    ti_normal_raw = max(0, gti_normal - chapter_via_total)
    special_taxable_sum = stcg_111a + ltcg_112a_taxable + ltcg_112_no_idx + ltcg_112_idx_gain + vda_gain + os_win_115bb + os_win_115bbj
    ti_before_round = ti_normal_raw + special_taxable_sum
    ti_rounded = _round_10_statutory(ti_before_round)
    ti_normal = max(0, ti_normal_raw + ((ti_rounded - ti_before_round) if special_taxable_sum == 0 else 0))

    # 10. Unused Basic Exemption Shift (Resident Individual ONLY)
    t_111a_base = stcg_111a
    t_112_idx_base = ltcg_112_idx_gain
    t_112_base = ltcg_112_no_idx
    t_112a_base = ltcg_112a_taxable
    if is_resident and ti_normal < basic_exemp:
        unused = basic_exemp - ti_normal
        unused, t_112_idx_base = _absorb(unused, t_112_idx_base)
        unused, t_111a_base = _absorb(unused, t_111a_base)
        unused, t_112_base = _absorb(unused, t_112_base)
        unused, t_112a_base = _absorb(unused, t_112a_base)

    # 11. Slab Tax & Agricultural Partial Integration
    agri_thr = _p(os_cfg["agri_partial_integration_threshold"])
    if is_resident and agri_inc > agri_thr and ti_normal > basic_exemp:
        slab_tax = max(0, _slab_tax(ti_normal + agri_inc, slabs) - _slab_tax(basic_exemp + agri_inc, slabs))
    else:
        slab_tax = _slab_tax(ti_normal, slabs)

    # 12. Special-Rate Tax
    tax_111a = _mul_bps(t_111a_base, int(cg_cfg["stcg_111a_rate_bps"]), True)
    tax_112a = _mul_bps(t_112a_base, int(cg_cfg["ltcg_112a_rate_bps"]), True)
    tax_112 = _mul_bps(t_112_base, int(cg_cfg["ltcg_112_no_index_rate_bps"]), True) + _mul_bps(t_112_idx_base, int(cg_cfg["ltcg_112_indexed_rate_bps"]), True)
    tax_vda = _mul_bps(vda_gain, int(cg_cfg["vda_115bbh_rate_bps"]), True)
    tax_115bb = _mul_bps(os_win_115bb, int(os_cfg["winnings_115bb_rate_bps"]), True)
    tax_115bbj = _mul_bps(os_win_115bbj, int(os_cfg["online_games_115bbj_rate_bps"]), True)
    special_rate_tax = tax_111a + tax_112a + tax_112 + tax_vda + tax_115bb + tax_115bbj

    # 13. Rebate u/s 87A & Marginal Relief
    # Threshold (Rs 12L new / Rs 5L old) applies to TOTAL income (ti_rounded), including CG/special-rate heads.
    # Finance Act 2025 excludes all special-rate tax in NEW regime; OLD regime excludes ONLY s.112A tax per s.112A(6).
    rebate_87a = marginal_relief_87a = 0
    if is_resident:
        reb_lim = _p(slabs_cfg["rebate_87a_new_limit" if is_new else "rebate_87a_old_limit"])
        reb_max = _p(slabs_cfg["rebate_87a_new_max" if is_new else "rebate_87a_old_max"])
        reb_tax_base = slab_tax if is_new else max(0, slab_tax + special_rate_tax - tax_112a)
        if ti_rounded <= reb_lim:
            rebate_87a = min(reb_tax_base, reb_max)
        elif is_new:
            excess = ti_rounded - reb_lim
            if slab_tax > excess:
                marginal_relief_87a = slab_tax - excess
    reb_total = rebate_87a + marginal_relief_87a
    normal_tax_after_rebate = max(0, slab_tax - min(slab_tax, reb_total))
    tax_after_rebate = max(0, slab_tax + special_rate_tax - reb_total)

    # 14. Surcharge (15% special cap on 111A/112A/112/dividends) + Marginal Relief (50L/1Cr/2Cr/5Cr)
    sc_bands = slabs_cfg["surcharge_thresholds"]
    sc_cap_bps = int(slabs_cfg["surcharge_cap_special_bps"])
    surcharge = 0
    if ti_rounded > 5_000_000 * PAISE and tax_after_rebate > 0:
        div_share = min(os_div, min(h_os, ti_normal)) if (h_os > 0 and gti_normal > 0) else 0
        div_tax = _mul_frac_down(normal_tax_after_rebate, div_share, ti_normal) if (ti_normal > 0 and div_share > 0) else 0
        capped_inc = t_111a_base + t_112a_base + t_112_base + t_112_idx_base + div_share
        capped_tax = tax_111a + tax_112a + tax_112 + div_tax
        uncapped_inc = max(0, ti_rounded - capped_inc)
        uncapped_tax = max(0, tax_after_rebate - capped_tax)
        sc_before = _raw_surcharge(capped_tax, uncapped_tax, capped_inc, uncapped_inc, sc_bands, sc_cap_bps, is_new)
        total_with_sc = tax_after_rebate + sc_before

        crossed_thr = 0
        for b in sc_bands:
            above = _p(b["above"])
            if ti_rounded > above:
                rb = int(b["rate_new_bps"] if is_new else b["rate_old_bps"])
                if rb > _surcharge_rate_bps(above, sc_bands, is_new):
                    crossed_thr = above

        marginal_relief_sc = 0
        if crossed_thr > 0:
            excess = ti_rounded - crossed_thr
            unc_inc_k = uncapped_inc
            cap_inc_k = capped_inc
            ti_norm_k = ti_normal
            rem_ex = excess
            if rem_ex > 0 and ti_norm_k > 0:
                cut = min(rem_ex, ti_norm_k)
                non_div_norm = max(0, ti_norm_k - div_share)
                cut_non_div = min(cut, non_div_norm)
                unc_inc_k = max(0, unc_inc_k - cut_non_div)
                cap_inc_k = max(0, cap_inc_k - (cut - cut_non_div))
                ti_norm_k -= cut
                rem_ex -= cut
            if rem_ex > 0:
                cut_u = min(rem_ex, unc_inc_k)
                unc_inc_k -= cut_u
                rem_ex -= cut_u
                cap_inc_k = max(0, cap_inc_k - rem_ex)

            slab_k = _slab_tax(ti_norm_k, slabs)
            if is_resident and agri_inc > agri_thr and ti_norm_k > basic_exemp:
                slab_k = max(0, _slab_tax(ti_norm_k + agri_inc, slabs) - _slab_tax(basic_exemp + agri_inc, slabs))
            reb_lim_k = _p(slabs_cfg["rebate_87a_new_limit" if is_new else "rebate_87a_old_limit"])
            reb_max_k = _p(slabs_cfg["rebate_87a_new_max" if is_new else "rebate_87a_old_max"])
            reb_k = min(slab_k, reb_max_k) if (is_resident and crossed_thr <= reb_lim_k) else 0
            norm_tax_k = max(0, slab_k - reb_k)

            spec_tot_inc = ti_rounded - ti_normal
            spec_k_inc = max(0, crossed_thr - ti_norm_k)
            spec_tax_k = _mul_frac_down(special_rate_tax, spec_k_inc, spec_tot_inc) if (spec_tot_inc > 0 and spec_k_inc < spec_tot_inc) else special_rate_tax
            cap_tax_k = _mul_frac_down(capped_tax, cap_inc_k, capped_inc) if (capped_inc > 0 and cap_inc_k < capped_inc) else capped_tax
            unc_tax_k = max(0, norm_tax_k + spec_tax_k - cap_tax_k)
            sc_k = _raw_surcharge(cap_tax_k, unc_tax_k, cap_inc_k, unc_inc_k, sc_bands, sc_cap_bps, is_new)
            cap_allowed = norm_tax_k + spec_tax_k + sc_k + excess
            if total_with_sc > cap_allowed:
                marginal_relief_sc = min(sc_before, total_with_sc - cap_allowed)
        surcharge = max(0, sc_before - marginal_relief_sc)

    # 15. Health & Education Cess (4%), Reliefs (89(1), FTC Form 67) & s.288B Rounding
    base_plus_sc = tax_after_rebate + surcharge
    cess = _mul_bps(base_plus_sc, int(slabs_cfg["cess_rate_bps"]), True)
    tax_gross_rounded = _round_10_statutory(base_plus_sc + cess)
    cr = req.get("credits") if isinstance(req.get("credits"), dict) else {}
    rel89 = min(max(0, _p(cr.get("relief_89_1"))), tax_gross_rounded)
    after_89 = max(0, tax_gross_rounded - rel89)
    ftc = min(max(0, _p(cr.get("ftc_form67"))), after_89)
    total_tax = _round_10_statutory(max(0, after_89 - ftc))

    return {
        "gross_total_income": _fmt(gti_total),
        "chapter_via_deductions": _fmt(chapter_via_total),
        "total_income_rounded": _fmt(ti_rounded),
        "slab_tax": _fmt(slab_tax),
        "special_rate_tax": _fmt(special_rate_tax),
        "rebate_87a": _fmt(rebate_87a),
        "marginal_relief_87a": _fmt(marginal_relief_87a),
        "surcharge": _fmt(surcharge),
        "cess": _fmt(cess),
        "total_tax": _fmt(total_tax),
        "biz_44ad": _fmt(b_44ad),
        "biz_44ada": _fmt(b_44ada),
        "cg_ltcg_112a_taxable": _fmt(ltcg_112a_taxable),
        "cg_vda_115bbh": _fmt(vda_gain),
    }


def compute_independent_py_v2(req: dict[str, Any], period: str = "FY2025-26") -> dict[str, Any]:
    """Run independent Python exact-paise computation for surcharge, CG, 44AD/44ADA, HP & salary."""
    params = _load_params(period)
    reg_mode = str(req.get("regime") or "BOTH").upper()
    by_regime: dict[str, dict[str, str]] = {}
    if reg_mode in ("NEW", "BOTH"):
        by_regime["NEW"] = _compute_regime(req, params, True)
    if reg_mode in ("OLD", "BOTH"):
        by_regime["OLD"] = _compute_regime(req, params, False)
    return {
        "status": "CALCULATED_UNAPPROVED",
        "engine": "PY_VERIFIER_V2_DECIMAL",
        "period": params["period"],
        "act": params["act"],
        "by_regime": by_regime,
        "claims": {
            "approved": False,
            "ca_reviewed": False,
            "independent_ca_approved": False,
            "filing_ready": False,
            "production_ready": False,
        },
    }
