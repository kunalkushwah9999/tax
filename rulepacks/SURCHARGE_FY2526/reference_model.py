"""Pure stdlib SURCHARGE_FY2526 reference model (DRAFT_UNAPPROVED).

Computes FY2025-26 (AY2026-27) income-tax surcharge and boundary marginal relief
for INDIVIDUAL taxpayers across NEW (s.115BAC(1A)) and OLD tax regimes using
exact rational arithmetic (fractions.Fraction) and single end-stage paise
quantization (decimal.Decimal ROUND_HALF_UP), fail-closed parameter lookups,
and hard post-rounding marginal relief cap enforcement.
"""

from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
import json
from pathlib import Path
import re
from typing import Any


PACK_DIR = Path(__file__).resolve().parent
DEFAULT_PARAMS_PATH = PACK_DIR / "params" / "FY2025-26.json"
MONEY_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
PACK_VERSION = "0.1.0"
PACK_ID = "SURCHARGE_FY2526"

TOP_LEVEL_KEYS = frozenset(
    {
        "period",
        "act",
        "regime",
        "total_income",
        "normal_rate_tax",
        "special_rate_tax_by_bucket",
        "taxpayer",
        "capped_15_income",
        "tax_at_thresholds",
        "readings",
        "missing_tax_details",
    }
)
TAXPAYER_KEYS = frozenset({"taxpayer_type", "residency", "age_years", "age_category"})
THRESHOLD_ENTRY_KEYS = frozenset({"uncapped_tax", "capped_15_tax"})
READING_KEYS = frozenset({"RD-SUR-01", "RD-SUR-02"})

CLAIMS_TEMPLATE = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "public_release_authorized": False,
}


class SurchargeError(Exception):
    """Domain validation or parameter lookup failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_params(params_path: Path = DEFAULT_PARAMS_PATH) -> dict[str, Any]:
    """Load default FY2025-26 parameter file from disk."""
    with params_path.open("r", encoding="utf-8") as fh:
        return json.load(fh, parse_float=Decimal)


def _get_param_allowed(params_doc: Any, param_id: str) -> set[str]:
    if not isinstance(params_doc, dict) or "parameters" not in params_doc:
        raise SurchargeError("MISSING_PARAMETER", f"Missing required parameter: {param_id}")
    entry = params_doc["parameters"].get(param_id)
    if not isinstance(entry, dict) or not isinstance(entry.get("allowed_values"), list):
        raise SurchargeError("MISSING_PARAMETER", f"Missing allowed_values for parameter: {param_id}")
    return set(entry["allowed_values"])


def _get_param(params_doc: Any, param_id: str) -> Any:
    """Fail-closed parameter lookup by exact parameter id."""
    if not isinstance(params_doc, dict):
        raise SurchargeError("INVALID_PARAMS", "Parameter bundle must be a mapping.")
    parameters = params_doc.get("parameters")
    if not isinstance(parameters, dict) or param_id not in parameters:
        raise SurchargeError("MISSING_PARAMETER", f"Missing required parameter: {param_id}")
    entry = parameters[param_id]
    if not isinstance(entry, dict) or "value" not in entry:
        raise SurchargeError("MISSING_PARAMETER", f"Malformed parameter entry: {param_id}")
    return entry["value"]


def _dec_str(dec: Decimal) -> str:
    return f"{dec:.2f}"


def _frac_to_dec(value: Fraction, quantum_str: str = "0.01", rounding: str = ROUND_HALF_UP) -> Decimal:
    """Exact rational -> quantized Decimal without float intermediates."""
    if quantum_str != "0.01":
        raise SurchargeError("INVALID_PARAMETER_QUANTUM", f"Unsupported quantum: {quantum_str}")
    if rounding != ROUND_HALF_UP:
        raise SurchargeError("INVALID_PARAMETER_ROUNDING", f"Unsupported rounding mode: {rounding}")
    sign = -1 if value < 0 else 1
    abs_val = -value if sign < 0 else value
    scaled_num = abs_val.numerator * 100
    quot, rem = divmod(scaled_num, abs_val.denominator)
    if 2 * rem >= abs_val.denominator:
        quot += 1
    out = Decimal(sign * quot) / Decimal(100)
    return out.quantize(Decimal("0.01"))


def _floor_frac_to_dec(value: Fraction) -> Decimal:
    """Floor exact Fraction downward to paise (0.01) so statutory caps never overshoot."""
    if value < 0:
        raise SurchargeError("NEGATIVE_FLOOR_VALUE", "Boundary allowance cannot be negative.")
    quot = (value.numerator * 100) // value.denominator
    return (Decimal(quot) / Decimal(100)).quantize(Decimal("0.01"))


def _parse_money(value: Any, field: str, max_digits: int, max_abs: Fraction) -> tuple[Decimal, Fraction]:
    """Parse strict 2-decimal ASCII INR money string; reject floats, bools, spaces, NaN, -0.00."""
    if isinstance(value, bool) or not isinstance(value, str):
        raise SurchargeError("INVALID_MONEY_TYPE", f"Field '{field}' must be a decimal string.")
    if not value or len(value) > max_digits:
        raise SurchargeError("INVALID_MONEY_LENGTH", f"Field '{field}' exceeds length constraints.")
    if not value.isascii():
        raise SurchargeError("NON_ASCII_MONEY", f"Field '{field}' must use ASCII digits.")
    if value == "-0.00" or value.startswith("-"):
        raise SurchargeError("NEGATIVE_OR_SIGNED_ZERO_MONEY", f"Field '{field}' cannot be negative or -0.00.")
    if not MONEY_RE.fullmatch(value):
        raise SurchargeError("INVALID_MONEY_FORMAT", f"Field '{field}' must match exact 2-decimal INR format.")
    try:
        dec = Decimal(value)
    except InvalidOperation as exc:
        raise SurchargeError("INVALID_MONEY_DECIMAL", f"Field '{field}' cannot parse as Decimal.") from exc
    frac = Fraction(dec)
    if frac > max_abs:
        raise SurchargeError("AMOUNT_EXCEEDS_MAX", f"Field '{field}' exceeds P_MAX_ABS_AMOUNT.")
    return dec, frac


def _parse_rate(value: Any, param_id: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, str) or not value.isascii():
        raise SurchargeError("INVALID_RATE_PARAM", f"Parameter '{param_id}' must contain ASCII rate strings.")
    try:
        dec = Decimal(value)
    except InvalidOperation as exc:
        raise SurchargeError("INVALID_RATE_PARAM", f"Invalid decimal in '{param_id}'.") from exc
    frac = Fraction(dec)
    if frac < 0:
        raise SurchargeError("INVALID_RATE_PARAM", f"Negative rate in '{param_id}'.")
    return frac


def _envelope_blocked(reason_codes: list[str], message: str, warnings: list[str] | None = None) -> dict[str, Any]:
    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "SCOPE_BLOCKED",
        "draft_label": "DRAFT_UNAPPROVED",
        "period": "FY2025-26",
        "act": "ITA_1961",
        "reason_codes": list(reason_codes),
        "warnings": list(warnings or []),
        "error": message,
        "order_dependent": False,
        "alternative_total": {},
        "claims": dict(CLAIMS_TEMPLATE),
        "results": None,
    }


def _check_json_depth(node: Any, max_depth: int, depth: int = 1) -> None:
    if depth > max_depth:
        raise SurchargeError("JSON_DEPTH_EXCEEDED", "JSON input exceeds maximum allowed depth.")
    if isinstance(node, dict):
        for v in node.values():
            _check_json_depth(v, max_depth, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _check_json_depth(item, max_depth, depth + 1)


def _reject_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise SurchargeError("DUPLICATE_KEY", f"Duplicate JSON object key rejected: {k}")
        out[k] = v
    return out


def _reject_float(_val: str) -> Any:
    raise SurchargeError("FLOAT_NOT_ALLOWED", "JSON float literals are forbidden; pass 2-decimal strings.")


def _reject_constant(_val: str) -> Any:
    raise SurchargeError("NON_FINITE_NUMBER", "NaN/Infinity literals are forbidden.")


def _band_rate_for_income(income: Fraction, bands: list[tuple[Fraction, Fraction | None, Fraction]]) -> tuple[Fraction, Fraction | None]:
    if income <= 0:
        return Fraction(0), None
    for lower, upper, rate in bands:
        if upper is None:
            if income > lower:
                return rate, lower
        else:
            if lower < income <= upper:
                return rate, (lower if rate > 0 else None)
    return Fraction(0), None


def _thresholds_crossed(income: Fraction, bands: list[tuple[Fraction, Fraction | None, Fraction]]) -> list[Fraction]:
    out: list[Fraction] = []
    for lower, _upper, rate in bands:
        if rate > 0 and lower > 0 and income > lower:
            out.append(lower)
    return sorted(set(out))


def _resolve_rates(
    *,
    regime: str,
    total_income: Fraction,
    capped_15_income: Fraction,
    bands: list[tuple[Fraction, Fraction | None, Fraction]],
    new_max_rate: Fraction,
    capped_15_max_rate: Fraction,
) -> tuple[Fraction, Fraction, Fraction, Fraction | None, bool]:
    band_rate, active_threshold = _band_rate_for_income(total_income, bands)
    if regime == "NEW" and band_rate > new_max_rate:
        band_rate = new_max_rate

    capped_15_rate = min(band_rate, capped_15_max_rate)
    ti_excl_capped = total_income - capped_15_income
    if ti_excl_capped < 0:
        ti_excl_capped = Fraction(0)

    c_enh_tiers = sorted(((low, rt) for low, _upp, rt in bands if rt > capped_15_max_rate), reverse=True)

    uncapped_rate = band_rate
    proviso_applied = False
    if band_rate > capped_15_max_rate:
        matched_enh: Fraction | None = None
        for thr, rt in c_enh_tiers:
            eff_rt = min(rt, new_max_rate) if regime == "NEW" else rt
            if ti_excl_capped > thr:
                matched_enh = eff_rt
                break
        uncapped_rate = matched_enh if matched_enh is not None else capped_15_max_rate
        proviso_applied = uncapped_rate < band_rate

    return band_rate, uncapped_rate, capped_15_rate, active_threshold, proviso_applied


def _peel_income_to_boundary(
    *,
    excess_income: Fraction,
    normal_rate_tax: Fraction,
    special_by_bucket: dict[str, Fraction],
    capped_buckets: set[str],
    uncapped_special_buckets: set[str],
    top_normal_rate: Fraction,
    special_flat_rates: dict[str, Fraction],
    order_mode: str,
    explicit_capped_15_income: Fraction | None,
) -> tuple[Fraction, Fraction, Fraction]:
    """Compute exact (uncapped_tax_B, capped_tax_B, capped_15_income_B) at TI = TI_now - excess_income."""
    rem = excess_income
    norm_tax = normal_rate_tax
    bucket_taxes = dict(special_by_bucket)

    def _peel_normal(amount_needed: Fraction) -> Fraction:
        nonlocal norm_tax
        if amount_needed <= 0 or norm_tax <= 0:
            return amount_needed
        max_inc = norm_tax / top_normal_rate
        take_inc = min(amount_needed, max_inc)
        norm_tax -= take_inc * top_normal_rate
        return amount_needed - take_inc

    def _peel_special(amount_needed: Fraction) -> Fraction:
        if amount_needed <= 0:
            return amount_needed
        # Deterministic canonical order within special buckets
        bucket_order = [
            "VDA_115BBH",
            "WINNINGS_115BB",
            "STCG_111A",
            "LTCG_112_INDEXED_OPTION",
            "LTCG_112_NO_INDEX",
            "LTCG_112A",
            "DIVIDEND",
        ]
        for b in bucket_order:
            if amount_needed <= 0:
                break
            btax = bucket_taxes.get(b, Fraction(0))
            if btax <= 0:
                continue
            rate = special_flat_rates[b]
            if rate <= 0:
                continue
            max_inc = btax / rate
            take_inc = min(amount_needed, max_inc)
            bucket_taxes[b] = btax - take_inc * rate
            amount_needed -= take_inc
        return amount_needed

    if order_mode == "NORMAL_ON_TOP":
        rem = _peel_normal(rem)
        if rem > 0:
            rem = _peel_special(rem)
    else:
        rem = _peel_special(rem)
        if rem > 0:
            rem = _peel_normal(rem)

    uncapped_b = norm_tax + sum(bucket_taxes.get(b, Fraction(0)) for b in uncapped_special_buckets)
    capped_b = sum(bucket_taxes.get(b, Fraction(0)) for b in capped_buckets)

    if explicit_capped_15_income is not None:
        peeled_from_capped = Fraction(0)
        for b in capped_buckets:
            orig = special_by_bucket.get(b, Fraction(0))
            now = bucket_taxes.get(b, Fraction(0))
            if orig > now:
                peeled_from_capped += (orig - now) / special_flat_rates[b]
        capped_inc_b = max(Fraction(0), explicit_capped_15_income - peeled_from_capped)
    else:
        est = Fraction(0)
        for b in capped_buckets:
            btax = bucket_taxes.get(b, Fraction(0))
            if btax > 0 and special_flat_rates[b] > 0:
                est += btax / special_flat_rates[b]
        capped_inc_b = est

    return uncapped_b, capped_b, capped_inc_b


def _compute_core_exact(
    *,
    regime: str,
    total_income: Fraction,
    normal_rate_tax: Fraction,
    special_by_bucket: dict[str, Fraction],
    capped_15_income_explicit: Fraction | None,
    tax_at_thresholds: dict[Fraction, tuple[Fraction, Fraction]],
    rd_sur_01: str,
    rd_sur_02: str,
    bands: list[tuple[Fraction, Fraction | None, Fraction]],
    new_max_rate: Fraction,
    capped_15_max_rate: Fraction,
    capped_buckets: set[str],
    uncapped_special_buckets: set[str],
    top_normal_rate: Fraction,
    special_flat_rates: dict[str, Fraction],
    quantum_str: str,
    rounding_mode: str,
    depth_guard: int = 0,
) -> dict[str, Any]:
    """Compute exact Fraction surcharge + boundary marginal relief recursively."""
    uncapped_special_tax = sum(special_by_bucket.get(b, Fraction(0)) for b in uncapped_special_buckets)
    capped_15_tax = sum(special_by_bucket.get(b, Fraction(0)) for b in capped_buckets)
    uncapped_tax = normal_rate_tax + uncapped_special_tax
    total_basic_tax = uncapped_tax + capped_15_tax

    # Resolve effective capped_15_income under RD-SUR-01 if needed
    if capped_15_income_explicit is not None:
        eff_capped_income = capped_15_income_explicit
        capped_income_estimated = False
    elif capped_15_tax == 0:
        eff_capped_income = Fraction(0)
        capped_income_estimated = False
    elif rd_sur_01 == "USE_TOTAL_INCOME_THRESHOLD":
        eff_capped_income = Fraction(0)
        capped_income_estimated = True
    else:
        est_inc = Fraction(0)
        for b in capped_buckets:
            btax = special_by_bucket.get(b, Fraction(0))
            if btax > 0 and special_flat_rates[b] > 0:
                est_inc += btax / special_flat_rates[b]
        eff_capped_income = min(total_income, est_inc)
        capped_income_estimated = True

    band_rate, uncapped_rate, capped_15_rate, active_threshold, proviso_applied = _resolve_rates(
        regime=regime,
        total_income=total_income,
        capped_15_income=eff_capped_income,
        bands=bands,
        new_max_rate=new_max_rate,
        capped_15_max_rate=capped_15_max_rate,
    )

    surcharge_uncapped_raw = uncapped_tax * uncapped_rate
    surcharge_capped_raw = capped_15_tax * capped_15_rate
    surcharge_before_relief = surcharge_uncapped_raw + surcharge_capped_raw
    payable_before_relief = total_basic_tax + surcharge_before_relief

    # Collect all boundary ceilings applicable to (total_income, uncapped_tax)
    candidates: list[dict[str, Any]] = []
    if surcharge_before_relief > 0 and depth_guard < 8:
        crossed = _thresholds_crossed(total_income, bands)
        for b_thresh in crossed:
            excess = total_income - b_thresh
            if excess <= 0:
                continue
            if b_thresh in tax_at_thresholds:
                b_uncapped_tax, b_capped_tax = tax_at_thresholds[b_thresh]
                b_norm_tax = b_uncapped_tax
                b_spec = {"LTCG_112A": b_capped_tax} if b_capped_tax > 0 else {}
                b_capped_inc = min(b_thresh, eff_capped_income)
                b_eval = _compute_core_exact(
                    regime=regime,
                    total_income=b_thresh,
                    normal_rate_tax=b_norm_tax,
                    special_by_bucket=b_spec,
                    capped_15_income_explicit=b_capped_inc if capped_15_income_explicit is not None else None,
                    tax_at_thresholds=tax_at_thresholds,
                    rd_sur_01=rd_sur_01,
                    rd_sur_02=rd_sur_02,
                    bands=bands,
                    new_max_rate=new_max_rate,
                    capped_15_max_rate=capped_15_max_rate,
                    capped_buckets=capped_buckets,
                    uncapped_special_buckets=uncapped_special_buckets,
                    top_normal_rate=top_normal_rate,
                    special_flat_rates=special_flat_rates,
                    quantum_str=quantum_str,
                    rounding_mode=rounding_mode,
                    depth_guard=depth_guard + 1,
                )
            else:
                b_uncapped_tax, b_capped_tax, b_capped_inc = _peel_income_to_boundary(
                    excess_income=excess,
                    normal_rate_tax=normal_rate_tax,
                    special_by_bucket=special_by_bucket,
                    capped_buckets=capped_buckets,
                    uncapped_special_buckets=uncapped_special_buckets,
                    top_normal_rate=top_normal_rate,
                    special_flat_rates=special_flat_rates,
                    order_mode=rd_sur_02,
                    explicit_capped_15_income=capped_15_income_explicit,
                )
                # Build synthetic bucket map preserving uncapped vs capped split
                b_spec_map: dict[str, Fraction] = {}
                if normal_rate_tax >= 0 and b_uncapped_tax <= normal_rate_tax:
                    b_norm_tax = b_uncapped_tax
                else:
                    b_norm_tax = min(normal_rate_tax, b_uncapped_tax)
                    rem_unc = b_uncapped_tax - b_norm_tax
                    if rem_unc > 0:
                        b_spec_map["VDA_115BBH"] = rem_unc
                if b_capped_tax > 0:
                    b_spec_map["LTCG_112A"] = b_capped_tax
                b_eval = _compute_core_exact(
                    regime=regime,
                    total_income=b_thresh,
                    normal_rate_tax=b_norm_tax,
                    special_by_bucket=b_spec_map,
                    capped_15_income_explicit=min(b_thresh, b_capped_inc) if capped_15_income_explicit is not None else None,
                    tax_at_thresholds=tax_at_thresholds,
                    rd_sur_01=rd_sur_01,
                    rd_sur_02=rd_sur_02,
                    bands=bands,
                    new_max_rate=new_max_rate,
                    capped_15_max_rate=capped_15_max_rate,
                    capped_buckets=capped_buckets,
                    uncapped_special_buckets=uncapped_special_buckets,
                    top_normal_rate=top_normal_rate,
                    special_flat_rates=special_flat_rates,
                    quantum_str=quantum_str,
                    rounding_mode=rounding_mode,
                    depth_guard=depth_guard + 1,
                )
            b_payable = b_eval["payable_exact"]
            max_allowed = b_payable + excess
            candidates.append(
                {
                    "threshold": b_thresh,
                    "basis": "TOTAL_INCOME",
                    "boundary_basic_tax": b_eval["basic_tax_exact"],
                    "boundary_surcharge": b_eval["surcharge_exact"],
                    "boundary_payable": b_payable,
                    "excess_income": excess,
                    "max_allowed_payable": max_allowed,
                }
            )

        # Dual-threshold proviso boundary check (OQ-SUR-03):
        # When TI_excl_capped > 2Cr (or 5Cr) and capped_15_income > 0, enhanced rate jumped on uncapped_tax
        # at ti_excl_capped = 2Cr (or 5Cr). Enforce monotonicity across the uncapped jump too.
        ti_excl_capped = total_income - eff_capped_income
        enh_thresholds = sorted({low for low, _upp, rt in bands if rt > capped_15_max_rate})
        if eff_capped_income > 0 and uncapped_rate > capped_15_max_rate and not tax_at_thresholds:
            for b_enh in enh_thresholds:
                if ti_excl_capped > b_enh:
                    excess_enh = ti_excl_capped - b_enh
                    b_uncapped_tax_e, _unused_c, _unused_ci = _peel_income_to_boundary(
                        excess_income=excess_enh,
                        normal_rate_tax=normal_rate_tax,
                        special_by_bucket={b: special_by_bucket[b] for b in special_by_bucket if b in uncapped_special_buckets},
                        capped_buckets=set(),
                        uncapped_special_buckets=uncapped_special_buckets,
                        top_normal_rate=top_normal_rate,
                        special_flat_rates=special_flat_rates,
                        order_mode=rd_sur_02,
                        explicit_capped_15_income=None,
                    )
                    b_spec_e: dict[str, Fraction] = {}
                    for cb in capped_buckets:
                        if special_by_bucket.get(cb, Fraction(0)) > 0:
                            b_spec_e[cb] = special_by_bucket[cb]
                    b_norm_e = min(normal_rate_tax, b_uncapped_tax_e)
                    rem_unc_e = b_uncapped_tax_e - b_norm_e
                    if rem_unc_e > 0:
                        b_spec_e["VDA_115BBH"] = rem_unc_e
                    b_eval_e = _compute_core_exact(
                        regime=regime,
                        total_income=b_enh + eff_capped_income,
                        normal_rate_tax=b_norm_e,
                        special_by_bucket=b_spec_e,
                        capped_15_income_explicit=eff_capped_income,
                        tax_at_thresholds={},
                        rd_sur_01=rd_sur_01,
                        rd_sur_02=rd_sur_02,
                        bands=bands,
                        new_max_rate=new_max_rate,
                        capped_15_max_rate=capped_15_max_rate,
                        capped_buckets=capped_buckets,
                        uncapped_special_buckets=uncapped_special_buckets,
                        top_normal_rate=top_normal_rate,
                        special_flat_rates=special_flat_rates,
                        quantum_str=quantum_str,
                        rounding_mode=rounding_mode,
                        depth_guard=depth_guard + 1,
                    )
                    b_payable_e = b_eval_e["payable_exact"]
                    candidates.append(
                        {
                            "threshold": b_enh,
                            "basis": "TI_EXCL_CAPPED_PROVISO",
                            "boundary_basic_tax": b_eval_e["basic_tax_exact"],
                            "boundary_surcharge": b_eval_e["surcharge_exact"],
                            "boundary_payable": b_payable_e,
                            "excess_income": excess_enh,
                            "max_allowed_payable": b_payable_e + excess_enh,
                        }
                    )

    binding_candidate: dict[str, Any] | None = None
    if candidates:
        binding_candidate = min(candidates, key=lambda c: c["max_allowed_payable"])

    marginal_relief_exact = Fraction(0)
    surcharge_exact = surcharge_before_relief
    if binding_candidate is not None and payable_before_relief > binding_candidate["max_allowed_payable"]:
        marginal_relief_exact = payable_before_relief - binding_candidate["max_allowed_payable"]
        surcharge_exact = max(Fraction(0), surcharge_before_relief - marginal_relief_exact)

    payable_exact = total_basic_tax + surcharge_exact

    # End-stage quantization ONLY at top level / reporting, with hard D-SUR-01 cap guard
    basic_dec = _frac_to_dec(total_basic_tax, quantum_str, rounding_mode)
    surcharge_raw_dec = _frac_to_dec(surcharge_before_relief, quantum_str, rounding_mode)
    surcharge_dec = _frac_to_dec(surcharge_exact, quantum_str, rounding_mode)

    if binding_candidate is not None and marginal_relief_exact > 0:
        max_allowed_floor = _floor_frac_to_dec(binding_candidate["max_allowed_payable"])
        cap_surcharge_dec = max(Decimal("0.00"), max_allowed_floor - basic_dec)
        if surcharge_dec > cap_surcharge_dec:
            surcharge_dec = cap_surcharge_dec

    if surcharge_dec > surcharge_raw_dec:
        surcharge_dec = surcharge_raw_dec
    marginal_relief_dec = max(Decimal("0.00"), surcharge_raw_dec - surcharge_dec)
    tax_plus_surcharge_dec = basic_dec + surcharge_dec

    return {
        "basic_tax_exact": total_basic_tax,
        "surcharge_exact": surcharge_exact,
        "payable_exact": payable_exact,
        "uncapped_tax_exact": uncapped_tax,
        "capped_15_tax_exact": capped_15_tax,
        "surcharge_before_relief_exact": surcharge_before_relief,
        "marginal_relief_exact": marginal_relief_exact,
        "eff_capped_income": eff_capped_income,
        "capped_income_estimated": capped_income_estimated,
        "band_rate": band_rate,
        "uncapped_rate": uncapped_rate,
        "capped_15_rate": capped_15_rate,
        "active_threshold": active_threshold,
        "proviso_applied": proviso_applied,
        "binding_candidate": binding_candidate,
        "basic_dec": basic_dec,
        "surcharge_raw_dec": surcharge_raw_dec,
        "surcharge_dec": surcharge_dec,
        "marginal_relief_dec": marginal_relief_dec,
        "tax_plus_surcharge_dec": tax_plus_surcharge_dec,
    }


def run(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Compute FY2025-26 individual surcharge and boundary marginal relief."""
    try:
        params_doc = load_params() if params is None else params
        expected_period = _get_param(params_doc, "P_EXPECTED_PERIOD")
        expected_act = _get_param(params_doc, "P_EXPECTED_ACT")
        allowed_regimes = set(_get_param(params_doc, "P_ALLOWED_REGIMES"))
        allowed_types = set(_get_param(params_doc, "P_ALLOWED_TAXPAYER_TYPES"))
        allowed_residencies = set(_get_param(params_doc, "P_ALLOWED_RESIDENCIES"))
        bands_by_regime_raw = _get_param(params_doc, "L_SURCHARGE_BANDS_BY_REGIME")
        new_max_rate = _parse_rate(_get_param(params_doc, "L_NEW_SURCHARGE_MAX_RATE"), "L_NEW_SURCHARGE_MAX_RATE")
        capped_buckets = set(_get_param(params_doc, "L_CAPPED_15_BUCKETS"))
        uncapped_special_buckets = set(_get_param(params_doc, "L_UNCAPPED_SPECIAL_BUCKETS"))
        capped_15_max_rate = _parse_rate(_get_param(params_doc, "L_CAPPED_15_MAX_RATE"), "L_CAPPED_15_MAX_RATE")
        top_normal_rate = _parse_rate(_get_param(params_doc, "L_TOP_NORMAL_MARGINAL_RATE"), "L_TOP_NORMAL_MARGINAL_RATE")
        special_flat_raw = _get_param(params_doc, "L_SPECIAL_FLAT_RATES")
        default_rd_01 = _get_param(params_doc, "RD-SUR-01")
        default_rd_02 = _get_param(params_doc, "RD-SUR-02")
        quantum_str = _get_param(params_doc, "P_MONEY_QUANTUM")
        rounding_mode = _get_param(params_doc, "P_MONEY_ROUNDING")
        max_abs_str = _get_param(params_doc, "P_MAX_ABS_AMOUNT")
        max_digits = _get_param(params_doc, "P_MAX_DIGIT_CHARS")
        _max_bytes = _get_param(params_doc, "P_MAX_INPUT_BYTES")
        _max_depth = _get_param(params_doc, "P_MAX_JSON_DEPTH")
        max_abs = Fraction(Decimal(max_abs_str))
    except SurchargeError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except Exception as exc:  # fail closed on corrupted params schema
        return _envelope_blocked(["INVALID_PARAMETER_SCHEMA"], f"Parameter schema failure: {exc}")

    if not isinstance(doc, dict):
        return _envelope_blocked(["ROOT_MUST_BE_OBJECT"], "Input document must be a JSON object.")

    extra_keys = sorted(set(doc.keys()) - TOP_LEVEL_KEYS)
    if extra_keys:
        return _envelope_blocked(["UNKNOWN_KEYS"], f"Unknown input keys: {', '.join(extra_keys)}")

    if doc.get("missing_tax_details") is True:
        return _envelope_blocked(["UPSTREAM_TAX_INPUT_MISSING"], "Upstream basic tax details are missing.")

    for req in ("period", "act", "regime", "total_income", "normal_rate_tax", "special_rate_tax_by_bucket"):
        if req not in doc:
            return _envelope_blocked(["MISSING_REQUIRED_FIELD"], f"Missing required field: {req}")

    if doc.get("period") != expected_period:
        return _envelope_blocked(["UNSUPPORTED_PERIOD"], f"Unsupported period; expected {expected_period}.")
    if doc.get("act") != expected_act:
        return _envelope_blocked(["UNSUPPORTED_ACT"], f"Unsupported act; expected {expected_act}.")

    regime = doc.get("regime")
    if not isinstance(regime, str) or regime not in allowed_regimes:
        return _envelope_blocked(["INVALID_REGIME"], f"Regime must be one of {sorted(allowed_regimes)}.")

    # Parse optional taxpayer metadata
    taxpayer = doc.get("taxpayer")
    if taxpayer is not None:
        if not isinstance(taxpayer, dict):
            return _envelope_blocked(["INVALID_TAXPAYER"], "Field 'taxpayer' must be an object.")
        extra_tp = sorted(set(taxpayer.keys()) - TAXPAYER_KEYS)
        if extra_tp:
            return _envelope_blocked(["UNKNOWN_TAXPAYER_KEYS"], f"Unknown taxpayer keys: {', '.join(extra_tp)}")
        tp_type = taxpayer.get("taxpayer_type", "INDIVIDUAL")
        if tp_type not in allowed_types:
            return _envelope_blocked(["UNSUPPORTED_TAXPAYER_TYPE"], "Only INDIVIDUAL taxpayer type is supported.")
        residency = taxpayer.get("residency")
        if residency is not None and residency not in allowed_residencies:
            return _envelope_blocked(["INVALID_RESIDENCY"], "Invalid residency classification.")

    # Parse bands for regime
    try:
        raw_bands = bands_by_regime_raw[regime]
        bands: list[tuple[Fraction, Fraction | None, Fraction]] = []
        for row in raw_bands:
            low = Fraction(Decimal(row["lower"]))
            upp = Fraction(Decimal(row["upper"])) if row["upper"] is not None else None
            rt = _parse_rate(row["rate"], "L_SURCHARGE_BANDS_BY_REGIME")
            bands.append((low, upp, rt))
        bands.sort(key=lambda item: item[0])

        special_flat_rates: dict[str, Fraction] = {}
        all_known_buckets = capped_buckets | uncapped_special_buckets
        for bname in all_known_buckets:
            special_flat_rates[bname] = _parse_rate(special_flat_raw[bname], f"L_SPECIAL_FLAT_RATES[{bname}]")
    except Exception as exc:
        return _envelope_blocked(["INVALID_PARAMETER_SCHEMA"], f"Malformed surcharge bands or special rates: {exc}")

    # Parse numeric inputs strictly
    try:
        ti_dec, total_income = _parse_money(doc["total_income"], "total_income", max_digits, max_abs)
        norm_dec, normal_rate_tax = _parse_money(doc["normal_rate_tax"], "normal_rate_tax", max_digits, max_abs)

        raw_special = doc["special_rate_tax_by_bucket"]
        if not isinstance(raw_special, dict):
            return _envelope_blocked(["INVALID_SPECIAL_BUCKETS"], "special_rate_tax_by_bucket must be an object.")
        unknown_buckets = sorted(set(raw_special.keys()) - all_known_buckets)
        if unknown_buckets:
            return _envelope_blocked(["UNKNOWN_SPECIAL_BUCKET"], f"Unsupported special buckets: {', '.join(unknown_buckets)}")
        special_by_bucket: dict[str, Fraction] = {}
        for bkey, bval in raw_special.items():
            _, bfrac = _parse_money(bval, f"special_rate_tax_by_bucket.{bkey}", max_digits, max_abs)
            special_by_bucket[bkey] = bfrac

        capped_15_income_explicit: Fraction | None = None
        if "capped_15_income" in doc and doc["capped_15_income"] is not None:
            _, capped_15_income_explicit = _parse_money(doc["capped_15_income"], "capped_15_income", max_digits, max_abs)
            if capped_15_income_explicit > total_income:
                return _envelope_blocked(
                    ["CAPPED_INCOME_EXCEEDS_TOTAL_INCOME"],
                    "capped_15_income cannot exceed total_income.",
                )

        tax_at_thresholds: dict[Fraction, tuple[Fraction, Fraction]] = {}
        if "tax_at_thresholds" in doc and doc["tax_at_thresholds"] is not None:
            raw_thr = doc["tax_at_thresholds"]
            if not isinstance(raw_thr, dict):
                return _envelope_blocked(["INVALID_THRESHOLDS_MAP"], "tax_at_thresholds must be an object.")
            allowed_threshold_strs = {_dec_str(Decimal(t.numerator)) for t, _u, _r in bands if t > 0}
            for tkey, tval in raw_thr.items():
                if not isinstance(tkey, str) or tkey not in allowed_threshold_strs:
                    return _envelope_blocked(["INVALID_THRESHOLD_KEY"], f"Threshold key not valid for regime: {tkey}")
                if not isinstance(tval, dict):
                    return _envelope_blocked(["INVALID_THRESHOLD_ENTRY"], "Threshold entry must be an object.")
                ext_t = sorted(set(tval.keys()) - THRESHOLD_ENTRY_KEYS)
                if ext_t or "uncapped_tax" not in tval or "capped_15_tax" not in tval:
                    return _envelope_blocked(["INVALID_THRESHOLD_ENTRY"], "Threshold entry needs uncapped_tax and capped_15_tax.")
                _, u_b = _parse_money(tval["uncapped_tax"], f"tax_at_thresholds[{tkey}].uncapped_tax", max_digits, max_abs)
                _, c_b = _parse_money(tval["capped_15_tax"], f"tax_at_thresholds[{tkey}].capped_15_tax", max_digits, max_abs)
                t_frac = Fraction(Decimal(tkey))
                if (u_b + c_b) > t_frac:
                    return _envelope_blocked(["TAX_EXCEEDS_TOTAL_INCOME"], "Boundary tax cannot exceed boundary income.")
                tax_at_thresholds[t_frac] = (u_b, c_b)
    except SurchargeError as exc:
        return _envelope_blocked([exc.code], exc.message)

    total_basic_tax_check = normal_rate_tax + sum(special_by_bucket.values(), Fraction(0))
    if total_basic_tax_check > total_income:
        return _envelope_blocked(["TAX_EXCEEDS_TOTAL_INCOME"], "Basic tax cannot exceed total_income.")

    # Resolve readings (overrides > doc.readings > params defaults)
    merged_readings = {"RD-SUR-01": default_rd_01, "RD-SUR-02": default_rd_02}
    for src_readings in (doc.get("readings"), readings):
        if src_readings is not None:
            if not isinstance(src_readings, dict):
                return _envelope_blocked(["INVALID_READINGS"], "readings must be an object.")
            extra_r = sorted(set(src_readings.keys()) - READING_KEYS)
            if extra_r:
                return _envelope_blocked(["UNKNOWN_READING_KEY"], f"Unknown reading keys: {', '.join(extra_r)}")
            for rk, rv in src_readings.items():
                if not isinstance(rv, str):
                    return _envelope_blocked(["INVALID_READING_VALUE"], f"Reading '{rk}' must be a string.")
                merged_readings[rk] = rv

    allowed_rd_01 = _get_param_allowed(params_doc, "RD-SUR-01")
    allowed_rd_02 = _get_param_allowed(params_doc, "RD-SUR-02")
    if merged_readings["RD-SUR-01"] not in allowed_rd_01 or merged_readings["RD-SUR-02"] not in allowed_rd_02:
        return _envelope_blocked(["INVALID_READING_VALUE"], "Unsupported ADR-011 reading option.")

    rd_01 = merged_readings["RD-SUR-01"]
    rd_02 = merged_readings["RD-SUR-02"]

    core = _compute_core_exact(
        regime=regime,
        total_income=total_income,
        normal_rate_tax=normal_rate_tax,
        special_by_bucket=special_by_bucket,
        capped_15_income_explicit=capped_15_income_explicit,
        tax_at_thresholds=tax_at_thresholds,
        rd_sur_01=rd_01,
        rd_sur_02=rd_02,
        bands=bands,
        new_max_rate=new_max_rate,
        capped_15_max_rate=capped_15_max_rate,
        capped_buckets=capped_buckets,
        uncapped_special_buckets=uncapped_special_buckets,
        top_normal_rate=top_normal_rate,
        special_flat_rates=special_flat_rates,
        quantum_str=quantum_str,
        rounding_mode=rounding_mode,
    )

    # ADR-011 counterfactual checks: only emit ORDER_DEPENDENT when readings diverge on surcharge_amount
    order_dependent = False
    alternative_total: dict[str, str] = {}
    warnings: list[str] = []

    top_enh_thresh = max(
        (Fraction(Decimal(r["lower"])) for r_name, r_list in bands_by_regime_raw.items() for r in r_list),
        default=Fraction(0),
    )
    if capped_15_income_explicit is None and special_by_bucket.get("DIVIDEND", Fraction(0)) > 0:
        warnings.append(
            "DIVIDEND_SLAB_RATE_FALLBACK_HEURISTIC: DIVIDEND is taxed at slab rates (not flat 30%); "
            "omitting capped_15_income triggers top-marginal-rate heuristic estimation."
        )
    if capped_15_income_explicit is None and core["capped_15_tax_exact"] > 0 and any(low < total_income for low, _u, rt in bands if rt > capped_15_max_rate):
        other_rd_01 = "USE_TOTAL_INCOME_THRESHOLD" if rd_01 == "ESTIMATE_CAPPED_INCOME_FROM_TAX" else "ESTIMATE_CAPPED_INCOME_FROM_TAX"
        alt_01 = _compute_core_exact(
            regime=regime,
            total_income=total_income,
            normal_rate_tax=normal_rate_tax,
            special_by_bucket=special_by_bucket,
            capped_15_income_explicit=None,
            tax_at_thresholds=tax_at_thresholds,
            rd_sur_01=other_rd_01,
            rd_sur_02=rd_02,
            bands=bands,
            new_max_rate=new_max_rate,
            capped_15_max_rate=capped_15_max_rate,
            capped_buckets=capped_buckets,
            uncapped_special_buckets=uncapped_special_buckets,
            top_normal_rate=top_normal_rate,
            special_flat_rates=special_flat_rates,
            quantum_str=quantum_str,
            rounding_mode=rounding_mode,
        )
        if alt_01["surcharge_dec"] != core["surcharge_dec"]:
            order_dependent = True
            alternative_total[f"SURCHARGE:RD-SUR-01={other_rd_01}"] = _dec_str(alt_01["surcharge_dec"])
            warnings.append("ORDER_DEPENDENT: capped_15_income omitted above 2Cr; exclusion proviso estimated via RD-SUR-01.")

    if (
        core["marginal_relief_exact"] > 0
        and core["binding_candidate"] is not None
        and core["binding_candidate"]["threshold"] not in tax_at_thresholds
        and (normal_rate_tax > 0 and (core["capped_15_tax_exact"] > 0 or (total_basic_tax_check - normal_rate_tax) > 0))
    ):
        other_rd_02 = "SPECIAL_ON_TOP" if rd_02 == "NORMAL_ON_TOP" else "NORMAL_ON_TOP"
        alt_02 = _compute_core_exact(
            regime=regime,
            total_income=total_income,
            normal_rate_tax=normal_rate_tax,
            special_by_bucket=special_by_bucket,
            capped_15_income_explicit=capped_15_income_explicit,
            tax_at_thresholds=tax_at_thresholds,
            rd_sur_01=rd_01,
            rd_sur_02=other_rd_02,
            bands=bands,
            new_max_rate=new_max_rate,
            capped_15_max_rate=capped_15_max_rate,
            capped_buckets=capped_buckets,
            uncapped_special_buckets=uncapped_special_buckets,
            top_normal_rate=top_normal_rate,
            special_flat_rates=special_flat_rates,
            quantum_str=quantum_str,
            rounding_mode=rounding_mode,
        )
        if alt_02["surcharge_dec"] != core["surcharge_dec"]:
            order_dependent = True
            alternative_total[f"SURCHARGE:RD-SUR-02={other_rd_02}"] = _dec_str(alt_02["surcharge_dec"])
            warnings.append("ORDER_DEPENDENT: tax_at_thresholds omitted with mixed streams at marginal relief edge.")

    reason_codes = ["SURCHARGE_COMPUTED"]
    if core["surcharge_dec"] == Decimal("0.00"):
        reason_codes.append("NO_SURCHARGE_APPLICABLE")
    if core["proviso_applied"]:
        reason_codes.append("EXCLUSION_PROVISO_APPLIED")
    if core["marginal_relief_dec"] > Decimal("0.00"):
        reason_codes.append("MARGINAL_RELIEF_APPLIED")
    if regime == "NEW" and core["band_rate"] >= new_max_rate and total_income > top_enh_thresh:
        reason_codes.append("NEW_REGIME_25PCT_CAP_APPLIED")
    if order_dependent:
        reason_codes.append("ORDER_DEPENDENT")

    binding = core["binding_candidate"]
    if binding is not None:
        boundary_info = {
            "threshold": _dec_str(_frac_to_dec(binding["threshold"])),
            "basis": binding["basis"],
            "tax_at_boundary": _dec_str(_frac_to_dec(binding["boundary_basic_tax"])),
            "surcharge_at_boundary": _dec_str(_frac_to_dec(binding["boundary_surcharge"])),
            "payable_at_boundary": _dec_str(_frac_to_dec(binding["boundary_payable"])),
            "excess_income": _dec_str(_frac_to_dec(binding["excess_income"])),
            "max_allowed_payable": _dec_str(_floor_frac_to_dec(binding["max_allowed_payable"])),
            "non_exceedance_verified": core["tax_plus_surcharge_dec"] <= _floor_frac_to_dec(binding["max_allowed_payable"]),
        }
    else:
        boundary_info = None

    uncapped_raw_dec = _frac_to_dec(core["uncapped_tax_exact"] * core["uncapped_rate"], quantum_str, rounding_mode)
    capped_raw_dec = _frac_to_dec(core["capped_15_tax_exact"] * core["capped_15_rate"], quantum_str, rounding_mode)

    return {
        "pack_id": PACK_ID,
        "pack_version": PACK_VERSION,
        "status": "CALCULATED_UNAPPROVED",
        "draft_label": "DRAFT_UNAPPROVED",
        "period": expected_period,
        "act": expected_act,
        "regime": regime,
        "reason_codes": reason_codes,
        "warnings": warnings,
        "order_dependent": order_dependent,
        "alternative_total": alternative_total,
        "readings_used": dict(merged_readings),
        "claims": dict(CLAIMS_TEMPLATE),
        "results": {
            "total_income": _dec_str(ti_dec),
            "normal_rate_tax": _dec_str(norm_dec),
            "uncapped_tax": _dec_str(_frac_to_dec(core["uncapped_tax_exact"], quantum_str, rounding_mode)),
            "capped_15_tax": _dec_str(_frac_to_dec(core["capped_15_tax_exact"], quantum_str, rounding_mode)),
            "total_basic_tax": _dec_str(core["basic_dec"]),
            "eff_capped_15_income": _dec_str(_frac_to_dec(core["eff_capped_income"], quantum_str, rounding_mode)),
            "band_rate": _dec_str(_frac_to_dec(core["band_rate"], quantum_str, rounding_mode)),
            "uncapped_rate_applied": _dec_str(_frac_to_dec(core["uncapped_rate"], quantum_str, rounding_mode)),
            "capped_15_rate_applied": _dec_str(_frac_to_dec(core["capped_15_rate"], quantum_str, rounding_mode)),
            "active_threshold": _dec_str(_frac_to_dec(core["active_threshold"])) if core["active_threshold"] is not None else None,
            "surcharge_uncapped_before_relief": _dec_str(uncapped_raw_dec),
            "surcharge_capped_before_relief": _dec_str(capped_raw_dec),
            "surcharge_before_relief": _dec_str(core["surcharge_raw_dec"]),
            "marginal_relief": _dec_str(core["marginal_relief_dec"]),
            "surcharge_amount": _dec_str(core["surcharge_dec"]),
            "tax_plus_surcharge": _dec_str(core["tax_plus_surcharge_dec"]),
            "boundary_check": boundary_info,
            "workings": [
                {
                    "step": "band_and_proviso",
                    "band_rate": _dec_str(_frac_to_dec(core["band_rate"], quantum_str, rounding_mode)),
                    "uncapped_rate": _dec_str(_frac_to_dec(core["uncapped_rate"], quantum_str, rounding_mode)),
                    "capped_15_rate": _dec_str(_frac_to_dec(core["capped_15_rate"], quantum_str, rounding_mode)),
                    "proviso_applied": core["proviso_applied"],
                },
                {
                    "step": "raw_surcharge",
                    "uncapped_tax": _dec_str(_frac_to_dec(core["uncapped_tax_exact"], quantum_str, rounding_mode)),
                    "capped_15_tax": _dec_str(_frac_to_dec(core["capped_15_tax_exact"], quantum_str, rounding_mode)),
                    "surcharge_before_relief": _dec_str(core["surcharge_raw_dec"]),
                },
                {
                    "step": "marginal_relief",
                    "marginal_relief": _dec_str(core["marginal_relief_dec"]),
                    "surcharge_amount": _dec_str(core["surcharge_dec"]),
                    "tax_plus_surcharge": _dec_str(core["tax_plus_surcharge_dec"]),
                    "boundary_check": boundary_info,
                },
            ],
        },
    }


def compute(doc: Any, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Alias for run(doc, params, readings)."""
    return run(doc, params=params, readings=readings)


def run_json(raw_json: str, params: dict[str, Any] | None = None, readings: dict[str, str] | None = None) -> dict[str, Any]:
    """Strictly parse JSON string before delegating to run()."""
    try:
        params_doc = load_params() if params is None else params
        max_bytes = _get_param(params_doc, "P_MAX_INPUT_BYTES")
        max_depth = _get_param(params_doc, "P_MAX_JSON_DEPTH")
    except SurchargeError as exc:
        return _envelope_blocked([exc.code], exc.message)

    if not isinstance(raw_json, str) or not raw_json.strip():
        return _envelope_blocked(["EMPTY_OR_NON_STRING_JSON"], "JSON payload must be a non-empty string.")
    if len(raw_json.encode("utf-8")) > max_bytes:
        return _envelope_blocked(["PAYLOAD_TOO_LARGE"], "JSON payload exceeds P_MAX_INPUT_BYTES.")

    try:
        parsed = json.loads(
            raw_json,
            object_pairs_hook=_reject_dup_pairs,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
        _check_json_depth(parsed, max_depth)
    except SurchargeError as exc:
        return _envelope_blocked([exc.code], exc.message)
    except json.JSONDecodeError as exc:
        return _envelope_blocked(["INVALID_JSON"], f"Malformed JSON input: {exc.msg}")

    if not isinstance(parsed, dict):
        return _envelope_blocked(["ROOT_MUST_BE_OBJECT"], "JSON root must be an object.")

    return run(parsed, params=params_doc, readings=readings)


def from_return_input(return_input: dict[str, Any], tax_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Adapt RETURN_INPUT_V1 (+ optional computed upstream tax_context) into SURCHARGE_FY2526 input."""
    if not isinstance(return_input, dict):
        raise SurchargeError("INVALID_RETURN_INPUT", "return_input must be a dict.")
    raw_period = return_input.get("period", "FY2025-26")
    if isinstance(raw_period, dict):
        act = raw_period.get("act", "ITA_1961")
        inc_fy = raw_period.get("income_fy")
        if isinstance(inc_fy, str) and inc_fy:
            period = inc_fy if inc_fy.startswith("FY") else f"FY{inc_fy}"
        elif isinstance(raw_period.get("tax_year"), str) and raw_period["tax_year"]:
            period = raw_period["tax_year"]
        else:
            period = "FY2025-26"
    else:
        period = raw_period
        act = return_input.get("act", "ITA_1961")
    regime = return_input.get("regime", "NEW")
    taxpayer_in = return_input.get("taxpayer", {}) if isinstance(return_input.get("taxpayer"), dict) else {}
    tp_out = {
        "taxpayer_type": taxpayer_in.get("type", taxpayer_in.get("taxpayer_type", "INDIVIDUAL")),
        "residency": taxpayer_in.get("residency", taxpayer_in.get("residency_status", "ROR")),
    }
    if not isinstance(tax_context, dict):
        return {
            "period": period,
            "act": act,
            "regime": regime,
            "taxpayer": tp_out,
            "total_income": "0.00",
            "normal_rate_tax": "0.00",
            "special_rate_tax_by_bucket": {},
            "missing_tax_details": True,
        }
    return {
        "period": period,
        "act": act,
        "regime": regime,
        "taxpayer": tp_out,
        "total_income": tax_context.get("total_income", "0.00"),
        "normal_rate_tax": tax_context.get("normal_rate_tax", "0.00"),
        "special_rate_tax_by_bucket": copy.deepcopy(tax_context.get("special_rate_tax_by_bucket", {})),
        **({"capped_15_income": tax_context["capped_15_income"]} if "capped_15_income" in tax_context else {}),
        **({"tax_at_thresholds": copy.deepcopy(tax_context["tax_at_thresholds"])} if "tax_at_thresholds" in tax_context else {}),
    }


def to_ici_part(result: dict[str, Any], template_ici: dict[str, Any] | None = None) -> dict[str, Any]:
    """ICI 0.1.0 is pre-tax; return unmodified deep copy if template_ici supplied, else metadata fragment."""
    if template_ici is not None:
        return copy.deepcopy(template_ici)
    if not isinstance(result, dict):
        raise SurchargeError("INVALID_RESULT", "Result must be an object.")
    res = result.get("results") or {}
    return {
        "pack_id": PACK_ID,
        "status": result.get("status", "SCOPE_BLOCKED"),
        "surcharge_amount": res.get("surcharge_amount", "0.00"),
        "marginal_relief": res.get("marginal_relief", "0.00"),
        "claims": copy.deepcopy(result.get("claims", CLAIMS_TEMPLATE)),
    }
