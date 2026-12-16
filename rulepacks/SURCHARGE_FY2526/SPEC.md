# SURCHARGE_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes statutory income-tax surcharge and boundary marginal relief for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`, `ITA_1961`) across both `NEW` (`s.115BAC(1A)`) and `OLD` regimes.

## 2. Interface (`reference_model.py`)
- `run(doc, params=None, readings=None) -> envelope` (`compute` alias; `run_json` strict JSON parser).
- Required input fields: `period`, `act`, `regime` (`"NEW"|"OLD"`), `total_income` (2dp INR), `normal_rate_tax` (2dp INR), `special_rate_tax_by_bucket` (dict over `STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`, `VDA_115BBH`, `WINNINGS_115BB`, `DIVIDEND` -> 2dp INR).
- Optional input fields: `taxpayer`, `capped_15_income` (2dp INR `<= total_income`), `tax_at_thresholds` (dict of boundary `"5000000.00"`/`"10000000.00"`/`"20000000.00"`/`"50000000.00"` -> `{uncapped_tax, capped_15_tax}`), `readings` (`RD-SUR-01`, `RD-SUR-02`), `missing_tax_details` (`bool`).
- Output (`results`): `surcharge_amount`, `surcharge_before_relief`, `marginal_relief`, `uncapped_rate_applied`, `capped_15_rate_applied`, `active_threshold`, `tax_plus_surcharge`, `boundary_check` (tax at boundary, excess income, max_allowed_payable, non_exceedance verified), `workings`.

## 3. Core Statutory Rules (`params/FY2025-26.json`)
1. **Regime Surcharge Bands:**
   - `OLD`: `0%` (`<= 50L`), `10%` (`> 50L .. 1Cr`), `15%` (`> 1Cr .. 2Cr`), `25%` (`> 2Cr .. 5Cr`), `37%` (`> 5Cr`).
   - `NEW` (`s.115BAC(1A)`): `0%` (`<= 50L`), `10%` (`> 50L .. 1Cr`), `15%` (`> 1Cr .. 2Cr`), `25%` (`> 2Cr`, capped by `L_NEW_SURCHARGE_MAX_RATE = 0.25`).
2. **15% Cap & Exclusion Proviso:** `STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`, and `DIVIDEND` never exceed `15%` surcharge; when `total_income > 2Cr` (`5Cr` OLD) but `total_income - capped_15_income <= 2Cr` (`5Cr`), enhanced `25%`/`37%` does not trigger on uncapped tax either (`15%`/`25%`).
3. **Marginal Relief at Every Boundary (`50L`, `1Cr`, `2Cr`, `5Cr`):** `tax_plus_surcharge <= tax_at_boundary + (total_income - boundary)`. Ensures total tax + surcharge is non-decreasing across every income grid point.

## 4. Section 8 Adapters
- `from_return_input(return_input)`: `RETURN_INPUT_V1` contains pre-tax screening/input metadata without computed slab/special taxes; emits `missing_tax_details=True` (`UPSTREAM_TAX_INPUT_MISSING`) cleanly unless tax data is supplied.
- `to_ici_part(result, template_ici=None)`: passes `ICI 0.1.0` unmodified (`surcharge_amount` lives in downstream `LIABILITY_FY2526`, not in pre-tax `ICI 0.1.0` heads) and returns clean surcharge summary metadata when `template_ici is None`.
