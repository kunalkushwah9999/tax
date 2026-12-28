"""LIABILITY_FY2526 reference implementation (pack kind RULES) - milestone M3.

Owner DEV-04. Status DRAFT_UNAPPROVED; nothing here is approved, verified or filing-ready.
Pure Python stdlib only; no network; single rules.json parameter loader with dynamic override support.
Computes statutory income-tax liability for the configured financial year from an ICI 0.1 document: normal slabs, special-rate CG/VDA/115BB
buckets, resident basic-exemption shortfall, s.87A rebate + exclusions + ADR-011 edges, surcharge + marginal
relief across all bands (or pre-computed SURCHARGE_FY2526 output), 4% cess once, s.288B rounding, credits
settlement (no interest), and regime comparison.
"""
from __future__ import annotations

import copy
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from fractions import Fraction
import importlib.util
from pathlib import Path
import json
import sys
from typing import Any


def _load_ici_check() -> Any:
    existing = sys.modules.get("ici_check")
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location("ici_check", Path(__file__).with_name("ici_check.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ici_check"] = mod
    spec.loader.exec_module(mod)
    return mod


_ici_mod = _load_ici_check()
PackInputError = _ici_mod.PackInputError
validate = _ici_mod.validate

PACK_ID = "LIABILITY_FY2526"
PACK_VERSION = "0.3.0"
_RULES_FILE = Path(__file__).resolve().parent / "rules.json"

_CLAIMS_FALSE = {
    "approved": False,
    "ca_reviewed": False,
    "filing_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "production_ready": False,
    "public_release_authorized": False,
}

_SCOPE_ORDER = (
    "PERIOD_NOT_SUPPORTED",
    "RESIDENCY_NOT_SUPPORTED",
    "SET_OFF_REQUIRED",
    "AGRICULTURAL_INCOME_NOT_IN_M1",
    "INVALID_SURCHARGE_RESULT",
    "MISSING_PARAMETER",
)

Slab = tuple[Decimal, Decimal | None, Decimal]
_HUNDRED = Decimal(100)
_ZERO = Decimal("0")


def _read_parameters(rules_path: Path = _RULES_FILE) -> dict[str, Any]:
    """Collect the value of every parameter of every rule in rules.json (unique ids)."""
    with rules_path.open("r", encoding="utf-8") as handle:
        rules = json.load(handle, parse_float=Decimal)
    return {name: entry["value"] for rule in rules for name, entry in rule["parameters"].items()}


_DEFAULT_PARAMS = _read_parameters()


def load_params() -> dict[str, Any]:
    """Return a deep copy of the loaded default parameter map."""
    return copy.deepcopy(_DEFAULT_PARAMS)


def _get_param(params_map: dict[str, Any], name: str) -> Any:
    if not isinstance(params_map, dict) or name not in params_map:
        raise PackInputError("MISSING_PARAMETER", f"$.params.{name}", f"Missing required parameter: {name}")
    return params_map[name]


def _normalize_params_arg(params: Any) -> dict[str, Any]:
    if params is None:
        return _DEFAULT_PARAMS
    if isinstance(params, list):
        return {name: entry["value"] for rule in params for name, entry in rule["parameters"].items()}
    if isinstance(params, dict):
        if "rules" in params and isinstance(params["rules"], list):
            return {name: entry["value"] for rule in params["rules"] for name, entry in rule["parameters"].items()}
        return params
    raise PackInputError("INVALID_PARAMS", "$.params", "params must be None, dict, or rules list")


def _build_slab_table(params_map: dict[str, Any], name: str) -> tuple[Slab, ...]:
    raw = _get_param(params_map, name)
    return tuple(
        (Decimal(row["lower"]), None if row["upper"] is None else Decimal(row["upper"]), Decimal(row["rate_percent"]))
        for row in raw
    )


_NEW_SLABS = _build_slab_table(_DEFAULT_PARAMS, "new_regime_slabs")
_OLD_SLABS = {
    "BELOW_60": _build_slab_table(_DEFAULT_PARAMS, "old_regime_slabs_below_60"),
    "SENIOR": _build_slab_table(_DEFAULT_PARAMS, "old_regime_slabs_senior"),
    "SUPER_SENIOR": _build_slab_table(_DEFAULT_PARAMS, "old_regime_slabs_super_senior"),
}


def _money(value: Decimal) -> str:
    """Two-decimal non-negative/signed rupee string without '-0.00'."""
    q = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q == Decimal("0.00"):
        return "0.00"
    return format(q, "f")


def _frac_to_dec_half_up(val: Fraction) -> Decimal:
    sign = -1 if val < 0 else 1
    av = -val if sign < 0 else val
    scaled = av.numerator * 100
    quot, rem = divmod(scaled, av.denominator)
    if 2 * rem >= av.denominator:
        quot += 1
    return (Decimal(sign * quot) / _HUNDRED).quantize(Decimal("0.01"))


def _floor_frac_to_dec(val: Fraction) -> Decimal:
    if val < 0:
        return Decimal("0.00")
    quot = (val.numerator * 100) // val.denominator
    return (Decimal(quot) / _HUNDRED).quantize(Decimal("0.01"))


def round_off(amount: Decimal, step: Decimal, round_up_from: Decimal) -> Decimal:
    """Sections 288A / 288B rounding to multiple of `step`."""
    whole = amount.to_integral_value(rounding=ROUND_DOWN)
    remainder = whole % step
    if remainder >= round_up_from:
        return whole - remainder + step
    return whole - remainder


def slab_tax(table: tuple[Slab, ...], income: Decimal) -> Decimal:
    """R-LIAB-06 / R-LIAB-07: sum of rate x the part of income inside each slab."""
    tax = _ZERO
    for lower, upper, rate in table:
        if income <= lower:
            break
        top = income if upper is None else min(income, upper)
        tax += (top - lower) * rate / _HUNDRED
    return tax


def _head_sum(heads: dict[str, Any]) -> Decimal:
    """Normal-rate head sum (R-LIAB-03)."""
    amounts = (
        heads["salary"]["net"],
        heads["house_property"]["net"],
        heads["business_profession"]["net"],
        heads["business_profession"]["speculative_net"],
        heads["capital_gains"]["normal_rate"],
        heads["other_sources"]["normal_rate"],
    )
    return sum((Decimal(a) for a in amounts), _ZERO)


def _special_map(heads: dict[str, Any]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for item in heads["capital_gains"]["special"] + heads["other_sources"]["special"]:
        out[item["bucket"]] = Decimal(item["amount"])
    return out


def _scope_reasons(case: dict[str, Any], blocks: dict[str, dict[str, Any]], params_map: dict[str, Any]) -> dict[str, str]:
    found: dict[str, str] = {}
    supported_act = _get_param(params_map, "supported_act")
    supported_fy = _get_param(params_map, "supported_income_fy")
    supported_residencies = tuple(_get_param(params_map, "supported_residencies"))
    period = case["period"]
    if period["act"] != supported_act or period["income_fy"] != supported_fy:
        found["PERIOD_NOT_SUPPORTED"] = f"act {period['act']} and income year {period['income_fy']} are not {supported_act} {supported_fy}"
    if case["taxpayer"]["residency"] not in supported_residencies:
        found["RESIDENCY_NOT_SUPPORTED"] = f"residency {case['taxpayer']['residency']} is not one of {list(supported_residencies)}"
    for regime, block in blocks.items():
        heads = block["heads"]
        if any(Decimal(v) < 0 for v in (heads["house_property"]["net"], heads["business_profession"]["net"], heads["business_profession"]["speculative_net"])):
            found.setdefault("SET_OFF_REQUIRED", f"{regime}: a signed head is negative (a loss before set-off)")
        if Decimal(block["exempt_income_for_rate"]["agricultural"]) != 0:
            found.setdefault("AGRICULTURAL_INCOME_NOT_IN_M1", f"{regime}: agricultural income is non-zero")
    return found


def _parse_surcharge_bands(params_map: dict[str, Any], regime: str) -> list[tuple[Fraction, Fraction | None, Fraction]]:
    raw_map = _get_param(params_map, "surcharge_bands_by_regime")
    rows = raw_map[regime]
    bands: list[tuple[Fraction, Fraction | None, Fraction]] = []
    for row in rows:
        lo = Fraction(Decimal(row["lower"]))
        hi = None if row["upper"] is None else Fraction(Decimal(row["upper"]))
        rt = Fraction(Decimal(row["rate"]))
        bands.append((lo, hi, rt))
    bands.sort(key=lambda item: item[0])
    return bands


def _band_rate_frac(income: Fraction, bands: list[tuple[Fraction, Fraction | None, Fraction]]) -> Fraction:
    if income <= 0:
        return Fraction(0)
    for lo, hi, rt in bands:
        if hi is None:
            if income > lo:
                return rt
        elif lo < income <= hi:
            return rt
    return Fraction(0)


def _compute_surcharge_exact(
    *,
    regime: str,
    table: tuple[Slab, ...],
    ti_rounded: Fraction,
    normal_taxable: Fraction,
    special_taxable_by_bucket: dict[str, Fraction],
    special_rate_pcts: dict[str, Decimal],
    capped_buckets: set[str],
    uncapped_special_buckets: set[str],
    bands: list[tuple[Fraction, Fraction | None, Fraction]],
    new_max_rate: Fraction,
    capped_15_max_rate: Fraction,
) -> tuple[Decimal, Decimal]:
    """Compute statutory surcharge matching SURCHARGE_FY2526 with exact boundary tax evaluation."""
    free_limit = min((lo for lo, _hi, rt in bands if rt > 0), default=Fraction(0))
    if ti_rounded <= free_limit:
        return Decimal("0.00"), Decimal("0.00")

    def _eval_basic_at(norm_amt: Fraction, spec_map_f: dict[str, Fraction]) -> tuple[Fraction, Fraction]:
        norm_dec = Decimal(norm_amt.numerator) / Decimal(norm_amt.denominator)
        norm_tax_f = Fraction(slab_tax(table, norm_dec))
        uncapped_spec_f = Fraction(0)
        capped_spec_f = Fraction(0)
        for bname, bamt in spec_map_f.items():
            if bamt <= 0:
                continue
            btax = bamt * Fraction(special_rate_pcts[bname]) / Fraction(100)
            if bname in capped_buckets:
                capped_spec_f += btax
            else:
                uncapped_spec_f += btax
        return norm_tax_f + uncapped_spec_f, capped_spec_f

    def _rates_for_income(t_inc: Fraction, c_inc: Fraction) -> tuple[Fraction, Fraction, Fraction]:
        b_rate = _band_rate_frac(t_inc, bands)
        if regime == "NEW" and b_rate > new_max_rate:
            b_rate = new_max_rate
        c_rate = min(b_rate, capped_15_max_rate)
        ti_excl = max(Fraction(0), t_inc - c_inc)
        enh_tiers = sorted(((lo, rt) for lo, _hi, rt in bands if rt > capped_15_max_rate), reverse=True)
        u_rate = b_rate
        if b_rate > capped_15_max_rate:
            matched: Fraction | None = None
            for thr, rt in enh_tiers:
                eff_rt = min(rt, new_max_rate) if regime == "NEW" else rt
                if ti_excl > thr:
                    matched = eff_rt
                    break
            u_rate = matched if matched is not None else capped_15_max_rate
        return b_rate, u_rate, c_rate

    def _peel_to(t_inc_now: Fraction, n_now: Fraction, s_now: dict[str, Fraction], excess: Fraction) -> tuple[Fraction, dict[str, Fraction], Fraction]:
        # Reduce normal income down first, then special buckets canonically so TI_b == TI_now - excess
        rem = excess
        n_b = n_now
        s_b = dict(s_now)
        if rem > 0 and n_b > 0:
            take = min(rem, n_b)
            n_b -= take
            rem -= take
        for bname in ("VDA_115BBH", "WINNINGS_115BB", "STCG_111A", "LTCG_112_INDEXED_OPTION", "LTCG_112_NO_INDEX", "LTCG_112A"):
            if rem <= 0:
                break
            cur = s_b.get(bname, Fraction(0))
            if cur > 0:
                take = min(rem, cur)
                s_b[bname] = cur - take
                rem -= take
        c_inc_b = sum((s_b.get(b, Fraction(0)) for b in capped_buckets), Fraction(0))
        return n_b, s_b, c_inc_b

    def _solve_exact(t_inc: Fraction, n_amt: Fraction, s_map: dict[str, Fraction], depth: int = 0) -> tuple[Fraction, Fraction, Fraction | None]:
        c_inc = sum((s_map.get(b, Fraction(0)) for b in capped_buckets), Fraction(0))
        u_tax, c_tax = _eval_basic_at(n_amt, s_map)
        basic_tax = u_tax + c_tax
        _br, u_rate, c_rate = _rates_for_income(t_inc, c_inc)
        raw_sur = u_tax * u_rate + c_tax * c_rate
        raw_pay = basic_tax + raw_sur
        if raw_sur == 0 or depth >= 8:
            return basic_tax, raw_sur, None

        ceilings: list[Fraction] = []
        crossed = sorted({lo for lo, _hi, rt in bands if rt > 0 and lo > 0 and t_inc > lo})
        for thr in crossed:
            ex = t_inc - thr
            n_b, s_b, _ = _peel_to(t_inc, n_amt, s_map, ex)
            b_basic, b_sur, _ = _solve_exact(thr, n_b, s_b, depth + 1)
            ceilings.append(b_basic + b_sur + ex)

        ti_excl = max(Fraction(0), t_inc - c_inc)
        if c_inc > 0 and u_rate > capped_15_max_rate:
            enh_thresholds = sorted({lo for lo, _hi, rt in bands if rt > capped_15_max_rate})
            for b_enh in enh_thresholds:
                if regime == "NEW" and b_enh > new_max_rate_thr(bands):
                    continue
                if ti_excl > b_enh:
                    ex_e = ti_excl - b_enh
                    take_n = min(ex_e, n_amt)
                    n_e = n_amt - take_n
                    rem_e = ex_e - take_n
                    s_e = dict(s_map)
                    for bname in ("VDA_115BBH", "WINNINGS_115BB"):
                        if rem_e <= 0:
                            break
                        cur = s_e.get(bname, Fraction(0))
                        if cur > 0:
                            tk = min(rem_e, cur)
                            s_e[bname] = cur - tk
                            rem_e -= tk
                    b_basic_e, b_sur_e, _ = _solve_exact(b_enh + c_inc, n_e, s_e, depth + 1)
                    ceilings.append(b_basic_e + b_sur_e + ex_e)

        if not ceilings:
            return basic_tax, raw_sur, None
        best_cap = min(ceilings)
        if raw_pay > best_cap:
            sur_ex = max(Fraction(0), best_cap - basic_tax)
            return basic_tax, sur_ex, best_cap
        return basic_tax, raw_sur, best_cap

    def new_max_rate_thr(b_list: list[tuple[Fraction, Fraction | None, Fraction]]) -> Fraction:
        return min((lo for lo, _hi, rt in b_list if rt >= new_max_rate), default=Fraction(0))

    basic_ex, sur_ex, cap_ex = _solve_exact(ti_rounded, normal_taxable, special_taxable_by_bucket)
    # Match statutory quantized normal + special taxes from the caller
    raw_sur_only_check = _eval_basic_at(normal_taxable, special_taxable_by_bucket)
    c_inc_top = sum((special_taxable_by_bucket.get(b, Fraction(0)) for b in capped_buckets), Fraction(0))
    _br, u_rate_top, c_rate_top = _rates_for_income(ti_rounded, c_inc_top)
    raw_sur_f = raw_sur_only_check[0] * u_rate_top + raw_sur_only_check[1] * c_rate_top
    raw_sur_dec = _frac_to_dec_half_up(raw_sur_f)
    sur_dec = _frac_to_dec_half_up(sur_ex)
    if cap_ex is not None and sur_ex < raw_sur_f:
        max_floor = _floor_frac_to_dec(cap_ex)
        basic_dec = _frac_to_dec_half_up(basic_ex)
        cap_sur_dec = max(Decimal("0.00"), max_floor - basic_dec)
        if sur_dec > cap_sur_dec:
            sur_dec = cap_sur_dec
    if sur_dec > raw_sur_dec:
        sur_dec = raw_sur_dec
    mr_sur_dec = max(Decimal("0.00"), raw_sur_dec - sur_dec)
    return sur_dec, mr_sur_dec


def _apply_shortfall(
    *,
    residency: str,
    normal_taxable: Decimal,
    basic_exemption_limit: Decimal,
    special_taxable_by_bucket: dict[str, Decimal],
    eligible_buckets: list[str],
    rate_pcts: dict[str, Decimal],
    order_mode: str,
) -> tuple[dict[str, Decimal], dict[str, Decimal], Decimal]:
    """Offset unexhausted basic exemption against eligible CG buckets; returns (net_by_bucket, absorbed_by_bucket, shortfall_total)."""
    net_map = dict(special_taxable_by_bucket)
    absorbed: dict[str, Decimal] = {k: _ZERO for k in special_taxable_by_bucket}
    if residency != "ROR" or normal_taxable >= basic_exemption_limit:
        return net_map, absorbed, _ZERO

    rem = basic_exemption_limit - normal_taxable
    shortfall_initial = rem
    eligible_present = [b for b in eligible_buckets if net_map.get(b, _ZERO) > _ZERO]
    if not eligible_present:
        return net_map, absorbed, _ZERO

    if order_mode == "LOWEST_RATE_FIRST":
        ordered = sorted(eligible_present, key=lambda b: (rate_pcts[b], b))
    else:
        ordered = sorted(eligible_present, key=lambda b: (-rate_pcts[b], eligible_buckets.index(b)))

    for b in ordered:
        if rem <= _ZERO:
            break
        cur = net_map[b]
        take = min(rem, cur)
        net_map[b] = cur - take
        absorbed[b] = take
        rem -= take
    return net_map, absorbed, shortfall_initial


def _alternate_age_category(dob: str, current_category: str) -> str | None:
    if not isinstance(dob, str) or not dob.endswith("-04-01"):
        return None
    if current_category == "SUPER_SENIOR":
        return "SENIOR"
    if current_category == "SENIOR":
        return "BELOW_60"
    return None


def _compute_single_regime(
    *,
    regime: str,
    category: str,
    residency: str,
    dob: str,
    block: dict[str, Any],
    credits_total: Decimal,
    params_map: dict[str, Any],
    readings_used: dict[str, str],
    surcharge_override: Decimal | None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str], dict[str, str]]:
    """Compute one regime tax liability, ADR-011 alternatives, workings, and warning codes."""
    ti_step = Decimal(_get_param(params_map, "total_income_rounding_step"))
    ti_up_from = Decimal(_get_param(params_map, "total_income_round_up_from_last_figure"))
    tax_step = Decimal(_get_param(params_map, "tax_rounding_step"))
    tax_up_from = Decimal(_get_param(params_map, "tax_round_up_from_last_figure"))
    new_reb_limit = Decimal(_get_param(params_map, "new_rebate_income_limit"))
    new_reb_max = Decimal(_get_param(params_map, "new_rebate_max"))
    old_reb_limit = Decimal(_get_param(params_map, "old_rebate_income_limit"))
    old_reb_max = Decimal(_get_param(params_map, "old_rebate_max"))
    cess_pct = Decimal(_get_param(params_map, "cess_rate_percent"))
    special_pct_raw = _get_param(params_map, "special_rate_percentages")
    special_rate_pcts = {k: Decimal(v) for k, v in special_pct_raw.items()}
    shortfall_eligible = list(_get_param(params_map, "shortfall_eligible_buckets"))
    shortfall_order = readings_used.get("shortfall_offset_order", _get_param(params_map, "shortfall_offset_order"))
    reb_excl_new = set(_get_param(params_map, "rebate_excluded_buckets_new"))
    reb_excl_old = set(_get_param(params_map, "rebate_excluded_buckets_old"))
    reb_mr_post_cess_mode = readings_used.get("rebate_87a_mr_post_cess_mode", _get_param(params_map, "rebate_87a_mr_post_cess_mode"))
    reb_288a_mode = readings_used.get("rebate_limit_check_288a_mode", _get_param(params_map, "rebate_limit_check_288a_mode"))
    age_att_mode = readings_used.get("age_attainment_boundary_mode", _get_param(params_map, "age_attainment_boundary_mode"))

    bands = _parse_surcharge_bands(params_map, regime)
    new_max_rate = Fraction(Decimal(_get_param(params_map, "surcharge_new_max_rate")))
    capped_15_max_rate = Fraction(Decimal(_get_param(params_map, "surcharge_capped_15_max_rate")))
    capped_buckets = set(_get_param(params_map, "surcharge_capped_15_buckets"))
    uncapped_special_buckets = set(_get_param(params_map, "surcharge_uncapped_special_buckets"))

    normal_gross = _head_sum(block["heads"])
    spec_in = _special_map(block["heads"])
    spec_total = sum(spec_in.values(), _ZERO)
    gross = normal_gross + spec_total
    deductions = Decimal(block["deductions"]["chapter_via_allowed"])
    ded_clamped_normal = deductions > normal_gross
    ded_clamped_gross = deductions > gross

    normal_before = max(_ZERO, normal_gross - deductions)
    before = normal_before + spec_total
    rounded_income = round_off(before, ti_step, ti_up_from)

    # Split rounded_income cleanly across normal_taxable + special_taxable_by_bucket summing to rounded_income
    special_taxable = dict(spec_in)
    if spec_total == _ZERO:
        normal_taxable = rounded_income
    elif rounded_income >= spec_total:
        normal_taxable = rounded_income - spec_total
    else:
        normal_taxable = _ZERO
        # Rare edge where total_income_before < 10 and normal_before == 0 causes downward s.288A shift
        rem_spec = rounded_income
        for bname in list(special_taxable.keys()):
            take = min(rem_spec, special_taxable[bname])
            special_taxable[bname] = take
            rem_spec -= take

    new_slabs = _build_slab_table(params_map, "new_regime_slabs")
    old_slabs_map = {
        "BELOW_60": _build_slab_table(params_map, "old_regime_slabs_below_60"),
        "SENIOR": _build_slab_table(params_map, "old_regime_slabs_senior"),
        "SUPER_SENIOR": _build_slab_table(params_map, "old_regime_slabs_super_senior"),
    }

    def _eval_pipeline(
        *,
        cat_use: str,
        shortfall_ord_use: str,
        reb_excl_override: set[str] | None,
        ti_reb_check: Decimal,
        mr_post_cess_mode: str,
    ) -> dict[str, Any]:
        lbl = "NEW" if regime == "NEW" else f"OLD_{cat_use}"
        tbl = new_slabs if regime == "NEW" else old_slabs_map[cat_use]
        basic_ex_lim = tbl[0][1] if tbl[0][1] is not None else _ZERO

        net_spec, absorbed_spec, _shortfall_amt = _apply_shortfall(
            residency=residency,
            normal_taxable=normal_taxable,
            basic_exemption_limit=basic_ex_lim,
            special_taxable_by_bucket=special_taxable,
            eligible_buckets=shortfall_eligible,
            rate_pcts=special_rate_pcts,
            order_mode=shortfall_ord_use,
        )

        norm_tax = slab_tax(tbl, normal_taxable)
        spec_lines: list[dict[str, Any]] = []
        spec_tax_total = _ZERO
        spec_eligible_rebate_tax = _ZERO
        excl_set = reb_excl_override if reb_excl_override is not None else (reb_excl_new if regime == "NEW" else reb_excl_old)

        canonical_order = ("STCG_111A", "LTCG_112A", "LTCG_112_NO_INDEX", "LTCG_112_INDEXED_OPTION", "VDA_115BBH", "WINNINGS_115BB")
        for bname in canonical_order:
            orig_b = spec_in.get(bname, _ZERO)
            if orig_b <= _ZERO:
                continue
            net_b = net_spec.get(bname, _ZERO)
            pct = special_rate_pcts[bname]
            btax = (net_b * pct / _HUNDRED).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            spec_tax_total += btax
            if bname not in excl_set:
                spec_eligible_rebate_tax += btax
            spec_lines.append(
                {
                    "bucket": bname,
                    "amount": _money(orig_b),
                    "shortfall_adjusted": _money(absorbed_spec.get(bname, _ZERO)),
                    "taxable_amount": _money(net_b),
                    "rate_percent": str(pct),
                    "tax": _money(btax),
                }
            )

        rebate = _ZERO
        relief = _ZERO
        reb_tax_base = norm_tax + spec_eligible_rebate_tax
        if regime == "NEW":
            if ti_reb_check <= new_reb_limit:
                rebate = min(reb_tax_base, new_reb_max)
            else:
                excess = ti_reb_check - new_reb_limit
                if mr_post_cess_mode == "POST_CESS_CAPPED" and spec_tax_total == _ZERO:
                    # Alternative OQ#3 reading capping total payable incl. 4% cess at excess income
                    max_pre_cess = (excess * _HUNDRED / (_HUNDRED + cess_pct)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
                    if reb_tax_base > max_pre_cess:
                        relief = reb_tax_base - max_pre_cess
                elif reb_tax_base > excess:
                    relief = reb_tax_base - excess
        else:
            if ti_reb_check <= old_reb_limit:
                rebate = min(reb_tax_base, old_reb_max)

        tax_after_reb = norm_tax + spec_tax_total - rebate - relief
        if tax_after_reb < _ZERO:
            tax_after_reb = _ZERO

        if surcharge_override is not None:
            sur_amt = surcharge_override
            sur_mr = Decimal("0.00")
        else:
            # Surcharge basis: post-shortfall special taxable amounts; if normal had 87A MR no surcharge anyway (>50L)
            spec_frac = {k: Fraction(v) for k, v in net_spec.items() if v > _ZERO}
            sur_amt, sur_mr = _compute_surcharge_exact(
                regime=regime,
                table=tbl,
                ti_rounded=Fraction(rounded_income),
                normal_taxable=Fraction(normal_taxable),
                special_taxable_by_bucket=spec_frac,
                special_rate_pcts=special_rate_pcts,
                capped_buckets=capped_buckets,
                uncapped_special_buckets=uncapped_special_buckets,
                bands=bands,
                new_max_rate=new_max_rate,
                capped_15_max_rate=capped_15_max_rate,
            )

        # Compute cess once on (tax_after_rebate + surcharge)
        # Keep exact arithmetic when sur_amt==0 and spec_tax_total==0 so M1 tax_liability_before_rounding is bit-exact!
        if spec_tax_total == _ZERO and sur_amt == _ZERO and mr_post_cess_mode != "POST_CESS_CAPPED":
            cess_amt = (tax_after_reb + sur_amt) * cess_pct / _HUNDRED
            if cess_amt.as_tuple().exponent < -2:
                cess_amt = cess_amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            cess_amt = ((tax_after_reb + sur_amt) * cess_pct / _HUNDRED).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        liability_before = tax_after_reb + sur_amt + cess_amt
        if mr_post_cess_mode == "POST_CESS_CAPPED" and regime == "NEW" and ti_reb_check > new_reb_limit and spec_tax_total == _ZERO and sur_amt == _ZERO:
            excess_lim = ti_reb_check - new_reb_limit
            if liability_before > excess_lim:
                liability_before = excess_lim
        rounded_liab = round_off(liability_before, tax_step, tax_up_from)

        return {
            "label": lbl,
            "norm_tax": norm_tax,
            "spec_lines": spec_lines,
            "spec_tax_total": spec_tax_total,
            "rebate": rebate,
            "relief": relief,
            "after": tax_after_reb,
            "surcharge": sur_amt,
            "surcharge_mr": sur_mr,
            "cess": cess_amt,
            "liability_before": liability_before,
            "rounded_liability": rounded_liab,
        }

    eff_cat = category
    if regime == "OLD" and age_att_mode == "BIRTHDAY_ITSELF":
        alt_c = _alternate_age_category(dob, category)
        if alt_c is not None:
            eff_cat = alt_c

    ti_reb_primary = before if reb_288a_mode == "PRE_288A" else rounded_income
    main = _eval_pipeline(
        cat_use=eff_cat,
        shortfall_ord_use=shortfall_order,
        reb_excl_override=None,
        ti_reb_check=ti_reb_primary,
        mr_post_cess_mode=reb_mr_post_cess_mode,
    )

    # Evaluate ADR-011 alternatives cleanly (surface ORDER_DEPENDENT whenever alternate reading diverges)
    alt_totals: dict[str, str] = {}
    warn_codes: list[str] = []
    if ded_clamped_gross:
        warn_codes.append("DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME")
    elif ded_clamped_normal:
        warn_codes.append("DEDUCTIONS_EXCEED_NORMAL_INCOME")

    # 1. R-LIAB-16 shortfall stacking order check
    if residency == "ROR" and normal_taxable < (new_slabs[0][1] if regime == "NEW" else old_slabs_map[eff_cat][0][1]):
        other_sf = "LOWEST_RATE_FIRST" if shortfall_order != "LOWEST_RATE_FIRST" else "HIGHEST_TAX_RATE_FIRST"
        alt_sf = _eval_pipeline(cat_use=eff_cat, shortfall_ord_use=other_sf, reb_excl_override=None, ti_reb_check=ti_reb_primary, mr_post_cess_mode=reb_mr_post_cess_mode)
        if alt_sf["rounded_liability"] != main["rounded_liability"] or alt_sf["spec_tax_total"] != main["spec_tax_total"]:
            alt_totals[f"{regime}:R-LIAB-16:{other_sf}"] = _money(alt_sf["rounded_liability"])

    # 2. R-LIAB-17 special-rate 87A inclusion ambiguity (only non-112A special buckets since s.112A(6) statutorily bars 87A)
    if main["spec_tax_total"] > _ZERO:
        non_112a_only = {"LTCG_112A"} if regime == "NEW" else set(_get_param(params_map, "special_rate_percentages").keys())
        alt_sp = _eval_pipeline(cat_use=eff_cat, shortfall_ord_use=shortfall_order, reb_excl_override=non_112a_only, ti_reb_check=ti_reb_primary, mr_post_cess_mode=reb_mr_post_cess_mode)
        if alt_sp["rounded_liability"] != main["rounded_liability"] or alt_sp["rebate"] != main["rebate"]:
            alt_label = "ALLOW_NON_112A_SPECIAL_87A" if regime == "NEW" else "EXCLUDE_ALL_SPECIAL_87A"
            alt_totals[f"{regime}:R-LIAB-17:{alt_label}"] = _money(alt_sp["rounded_liability"])

    # 3. OQ#1 / LF-07 pre-288A vs post-288A rebate limit check
    reb_lim = new_reb_limit if regime == "NEW" else old_reb_limit
    if before != rounded_income and ((before > reb_lim >= rounded_income) or (rounded_income > reb_lim >= before)):
        other_288 = "PRE_288A" if reb_288a_mode != "PRE_288A" else "ROUNDED_288A"
        ti_check_alt = before if other_288 == "PRE_288A" else rounded_income
        alt_q1 = _eval_pipeline(cat_use=eff_cat, shortfall_ord_use=shortfall_order, reb_excl_override=None, ti_reb_check=ti_check_alt, mr_post_cess_mode=reb_mr_post_cess_mode)
        if alt_q1["rebate"] != main["rebate"] or alt_q1["rounded_liability"] != main["rounded_liability"]:
            alt_totals[f"{regime}:R-LIAB-08:{other_288}"] = _money(alt_q1["rounded_liability"])
            warn_codes.append("REBATE_288A_THRESHOLD_NOTE")

    # 4. OQ#3 / LF-06 NEW regime 87A MR post-cess exceedance check
    if regime == "NEW" and main["relief"] > _ZERO:
        excess_n = ti_reb_primary - new_reb_limit
        if main["rounded_liability"] > excess_n:
            other_pc = "POST_CESS_CAPPED" if reb_mr_post_cess_mode != "POST_CESS_CAPPED" else "PRE_CESS_STATUTORY"
            alt_q3 = _eval_pipeline(cat_use=eff_cat, shortfall_ord_use=shortfall_order, reb_excl_override=None, ti_reb_check=ti_reb_primary, mr_post_cess_mode=other_pc)
            if alt_q3["rounded_liability"] != main["rounded_liability"]:
                alt_totals[f"{regime}:R-LIAB-09:{other_pc}"] = _money(alt_q3["rounded_liability"])
                warn_codes.append("REBATE_MR_POST_CESS_NOTE")

    # 5. OQ#5 / LF-13 birthday on April 1 age attainment (owned upstream by ICI_0_1 R-ICI-07; emit advisory note without blocking ASSEMBLER CR)
    if regime == "OLD":
        alt_c = _alternate_age_category(dob, category)
        if alt_c is not None and alt_c != eff_cat:
            alt_q5 = _eval_pipeline(cat_use=alt_c, shortfall_ord_use=shortfall_order, reb_excl_override=None, ti_reb_check=ti_reb_primary, mr_post_cess_mode=reb_mr_post_cess_mode)
            if alt_q5["rounded_liability"] != main["rounded_liability"] or alt_q5["norm_tax"] != main["norm_tax"]:
                alt_totals[f"{regime}:R-LIAB-18:BIRTHDAY_ITSELF"] = _money(alt_q5["rounded_liability"])
                warn_codes.append("AGE_ATTAINMENT_BOUNDARY_NOTE")

    has_m3_order_dep = any(":R-LIAB-16:" in k or ":R-LIAB-17:" in k for k in alt_totals)
    if has_m3_order_dep:
        warn_codes.append("ORDER_DEPENDENT")

    net_diff = main["rounded_liability"] - credits_total
    net_payable = net_diff if net_diff > _ZERO else _ZERO
    refund_due = -net_diff if net_diff < _ZERO else _ZERO

    result = {
        "gross_total_income": _money(gross),
        "chapter_via_deductions": _money(deductions),
        "total_income_before_rounding": _money(before),
        "total_income_rounded": _money(rounded_income),
        "slab_table": main["label"],
        "tax_on_normal_income": _money(main["norm_tax"]),
        "tax_on_special_rate": main["spec_lines"],
        "tax_on_special_rate_total": _money(main["spec_tax_total"]),
        "rebate_87a": _money(main["rebate"]),
        "marginal_relief": _money(main["relief"]),
        "tax_after_rebate": _money(main["after"]),
        "surcharge": _money(main["surcharge"]),
        "surcharge_marginal_relief": _money(main["surcharge_mr"]),
        "cess": _money(main["cess"]),
        "tax_liability_before_rounding": _money(main["liability_before"]),
        "tax_liability_rounded": _money(main["rounded_liability"]),
        "credits_total": _money(credits_total),
        "net_tax_payable": _money(net_payable),
        "refund_due": _money(refund_due),
        "net_payable_or_refund": _money(net_diff),
    }

    workings = [
        {
            "step": f"L-{regime}-01",
            "rule_id": "R-LIAB-03",
            "text": f"{regime}: gross total income from normal and special heads",
            "values": {"gross_total_income": result["gross_total_income"]},
        },
        {
            "step": f"L-{regime}-02",
            "rule_id": "R-LIAB-03",
            "text": f"{regime}: Chapter VI-A deductions supplied against normal income" + (" (clamped at zero)" if (ded_clamped_gross or ded_clamped_normal) else ""),
            "values": {"deductions": result["chapter_via_deductions"], "total_income_before_rounding": result["total_income_before_rounding"]},
        },
        {
            "step": f"L-{regime}-03",
            "rule_id": "R-LIAB-04",
            "text": f"{regime}: total income rounded under section 288A",
            "values": {"before": result["total_income_before_rounding"], "rounded": result["total_income_rounded"]},
        },
        {
            "step": f"L-{regime}-04",
            "rule_id": "R-LIAB-06" if regime == "NEW" else "R-LIAB-07",
            "text": f"{regime}: slab tax ({main['label']}) plus special-rate taxes",
            "values": {
                "total_income": result["total_income_rounded"],
                "tax": result["tax_on_normal_income"],
                "special_rate_tax": result["tax_on_special_rate_total"],
            },
        },
        {
            "step": f"L-{regime}-05",
            "rule_id": "R-LIAB-08" if regime == "NEW" else "R-LIAB-10",
            "text": f"{regime}: rebate under 87A and marginal relief",
            "values": {"rebate": result["rebate_87a"], "marginal_relief": result["marginal_relief"], "tax_after": result["tax_after_rebate"]},
        },
        {
            "step": f"L-{regime}-06",
            "rule_id": "R-LIAB-12",
            "text": f"{regime}: surcharge and health and education cess",
            "values": {"surcharge": result["surcharge"], "surcharge_marginal_relief": result["surcharge_marginal_relief"], "cess": result["cess"]},
        },
        {
            "step": f"L-{regime}-07",
            "rule_id": "R-LIAB-13",
            "text": f"{regime}: tax liability rounded under s.288B and settled against credits",
            "values": {"before": result["tax_liability_before_rounding"], "rounded": result["tax_liability_rounded"], "net_payable_or_refund": result["net_payable_or_refund"]},
        },
    ]
    return result, workings, warn_codes, alt_totals


def _comparison(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """R-LIAB-14: arithmetic comparison of the two rounded liabilities."""
    a, b = Decimal(new["tax_liability_rounded"]), Decimal(old["tax_liability_rounded"])
    difference = abs(a - b)
    cheaper = "EQUAL" if a == b else ("NEW" if a < b else "OLD")
    explanation = [
        f"Tax liability after rounding: NEW {_money(a)}, OLD {_money(b)}.",
        "Both regimes give the same figure." if cheaper == "EQUAL" else f"The {cheaper} regime gives the lower figure by {_money(difference)}.",
        f"Total income after rounding: NEW {new['total_income_rounded']}, OLD {old['total_income_rounded']}.",
        f"Chapter VI-A deductions subtracted: NEW {new['chapter_via_deductions']}, OLD {old['chapter_via_deductions']}.",
        f"Rebate under section 87A: NEW {new['rebate_87a']}, OLD {old['rebate_87a']}; marginal relief: NEW {new['marginal_relief']}, OLD {old['marginal_relief']}.",
        "This is arithmetic on the supplied figures only; it is not advice.",
    ]
    return {"cheaper": cheaper, "difference": _money(difference), "explanation": explanation}


def _envelope(
    status: str,
    results: Any,
    workings: list[dict[str, Any]],
    warnings: list[dict[str, str]],
    scope_blocked: Any,
    *,
    order_dependent: bool = False,
    alternative_total: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": status,
        "claims": dict(_CLAIMS_FALSE),
        "order_dependent": order_dependent,
        "alternative_total": dict(alternative_total or {}),
        "results": results,
        "workings": workings,
        "warnings": warnings,
        "scope_blocked": scope_blocked,
    }


def _extract_surcharge_override(surcharge_result: Any, regime: str) -> Decimal | None:
    if surcharge_result is None:
        return None
    if not isinstance(surcharge_result, dict):
        raise PackInputError("INVALID_SURCHARGE_RESULT", "$.surcharge_result", "surcharge_result must be a mapping")
    target = surcharge_result.get(regime, surcharge_result) if regime in surcharge_result and isinstance(surcharge_result.get(regime), dict) else surcharge_result
    if "status" in target:
        if target.get("status") != "CALCULATED_UNAPPROVED":
            raise PackInputError("INVALID_SURCHARGE_RESULT", f"$.surcharge_result.{regime}", "SURCHARGE envelope is not CALCULATED_UNAPPROVED")
        env_reg = target.get("regime")
        if env_reg is not None and env_reg != regime:
            raise PackInputError("INVALID_SURCHARGE_RESULT", f"$.surcharge_result.{regime}", f"SURCHARGE regime mismatch ({env_reg} != {regime})")
        res_block = target.get("results") or {}
        if "surcharge_amount" not in res_block:
            raise PackInputError("INVALID_SURCHARGE_RESULT", f"$.surcharge_result.{regime}", "Missing results.surcharge_amount")
        return Decimal(res_block["surcharge_amount"])
    if "surcharge_amount" in target:
        return Decimal(target["surcharge_amount"])
    return None


def compute(
    case: dict[str, Any],
    *,
    params: Any = None,
    readings: dict[str, str] | None = None,
    surcharge_result: Any = None,
) -> dict[str, Any]:
    """Pure, deterministic M3 LIABILITY calculation from ICI 0.1 document."""
    if not isinstance(case, dict):
        raise PackInputError("NOT_AN_OBJECT", "$", "an ICI document must be a JSON object")

    params_map = _normalize_params_arg(params)
    # Fail-closed eagerly on core params
    _ = _get_param(params_map, "credit_heads_summed")
    _ = _get_param(params_map, "max_input_bytes")
    _ = _get_param(params_map, "max_json_depth")

    findings = validate(case)
    errors = [f for f in findings if f["severity"] == "ERROR"]
    if errors:
        raise PackInputError(errors[0]["code"], errors[0]["field"], errors[0]["message"])

    warnings = [
        {"code": f["code"], "text": f"{f['field']}: {f['message']}"}
        for f in findings
        if f["severity"] == "WARNING" and f["code"] not in ("SET_OFF_PENDING",)
    ]
    blocks = {"NEW": case["by_regime"]["NEW"], "OLD": case["by_regime"]["OLD"]} if "by_regime" in case else {case["regime"]: case}
    reasons = _scope_reasons(case, blocks, params_map)
    if reasons:
        ordered = [code for code in _SCOPE_ORDER if code in reasons]
        blocked = {"code": ordered[0], "reasons": [f"{code}: {reasons[code]}" for code in ordered]}
        return _envelope("SCOPE_BLOCKED", None, [], warnings, blocked)

    credits_fields = _get_param(params_map, "credit_heads_summed")
    credits_obj = case.get("credits", {})
    credits_total = sum((Decimal(credits_obj.get(cf, "0.00")) for cf in credits_fields), _ZERO)

    category = case["taxpayer"]["age_category"]
    residency = case["taxpayer"]["residency"]
    dob = case["taxpayer"]["dob"]
    readings_used = dict(readings or {})

    results: dict[str, Any] = {}
    workings: list[dict[str, Any]] = []
    all_alts: dict[str, str] = {}

    for regime, block in blocks.items():
        sur_ov = _extract_surcharge_override(surcharge_result, regime)
        r_res, r_workings, w_codes, r_alts = _compute_single_regime(
            regime=regime,
            category=category,
            residency=residency,
            dob=dob,
            block=block,
            credits_total=credits_total,
            params_map=params_map,
            readings_used=readings_used,
            surcharge_override=sur_ov,
        )
        results[regime] = r_res
        workings.extend(r_workings)
        all_alts.update(r_alts)
        for wc in w_codes:
            if wc == "DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME":
                warnings.append({"code": wc, "text": f"{regime}: Chapter VI-A deductions exceed gross total income; total income clamped at zero"})
            elif wc == "DEDUCTIONS_EXCEED_NORMAL_INCOME":
                warnings.append({"code": wc, "text": f"{regime}: Chapter VI-A deductions exceed normal-rate income; excess cannot offset special-rate heads"})
            elif wc == "REBATE_288A_THRESHOLD_NOTE":
                if not any(w["code"] == "REBATE_288A_THRESHOLD_NOTE" for w in warnings):
                    warnings.append({"code": wc, "text": f"{regime}: OQ#1 pre-288A vs rounded total income changes 87A check; see alternative_total"})
            elif wc == "REBATE_MR_POST_CESS_NOTE":
                if not any(w["code"] == "REBATE_MR_POST_CESS_NOTE" for w in warnings):
                    warnings.append({"code": wc, "text": f"{regime}: OQ#3 post-cess liability exceeds 12L excess; see alternative_total"})
            elif wc == "AGE_ATTAINMENT_BOUNDARY_NOTE":
                if not any(w["code"] == "AGE_ATTAINMENT_BOUNDARY_NOTE" for w in warnings):
                    warnings.append({"code": wc, "text": f"{regime}: birthday on April 1 triggers Q#5 age-category attainment boundary; see alternative_total"})
            elif wc == "ORDER_DEPENDENT":
                if not any(w["code"] == "ORDER_DEPENDENT" for w in warnings):
                    warnings.append({"code": wc, "text": f"{regime}: statutory boundary or ordering choice affects calculation; see alternative_total and OPEN_QUESTIONS.md"})

    results["regime_comparison"] = _comparison(results["NEW"], results["OLD"]) if "by_regime" in case else None
    if results["regime_comparison"] is not None:
        workings.append(
            {
                "step": "L-CMP-01",
                "rule_id": "R-LIAB-14",
                "text": "Comparison of the two rounded liabilities",
                "values": {
                    "cheaper": results["regime_comparison"]["cheaper"],
                    "difference": results["regime_comparison"]["difference"],
                },
            }
        )

    return _envelope(
        "CALCULATED_UNAPPROVED",
        results,
        workings,
        warnings,
        None,
        order_dependent=any(not k.endswith("BIRTHDAY_ITSELF") for k in all_alts),
        alternative_total=all_alts,
    )
