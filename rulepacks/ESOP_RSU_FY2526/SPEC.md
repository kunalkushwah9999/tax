# ESOP_RSU_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized` are all `false`.

## 1. Purpose
Models two-stage taxation of ESOP / RSU / ESPP / Sweat Equity shares for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`, `ITA_1961`):
1. **Exercise / Allotment Stage (`s.17(2)(vi)`):** Outputs `results.perquisite_taxable` (INR) for exercises occurring within `FY2025-26` (`max(0, round_half_up((fmv - exercise_price) * shares))`).
2. **Sale Stage (`s.45`, `s.49(2AA)`, `s.2(42A)`):** Links every sale row to an allotment (`allotment_id`), assigns cost basis = user-supplied `fmv_at_exercise_per_share_inr` (`s.49(2AA)`), measures holding period strictly from `exercise_date` (NOT grant/vest date), classifies into ICI buckets (`STCG_NORMAL`, `STCG_111A`, `LTCG_112_NO_INDEX`, `LTCG_112A`), applies intra-pack s.70 loss set-off and optional s.112A exemption (`apply_112a_exemption`, default `true`), and outputs net buckets plus `loss_remaining`.

## 2. Fail-Closed Boundaries
- **User-Supplied FMV Only:** Never computes FMV; missing FMV or missing `valuation_source_note` on `UNLISTED_INDIA`/`FOREIGN_SHARE` fails closed (`FMV_REQUIRED_USER_SUPPLIED` / `VALUATION_SOURCE_NOTE_REQUIRED`).
- **Startup Deferral Blocked:** `eligible_startup_deferral: true` or `RETURN_INPUT_V1` `screening.deferred_esop_tax: true` fails closed (`STARTUP_DEFERRAL_NOT_MODELLED`) when `L_STARTUP_DEFERRAL_SUPPORTED` is `false`.
- **INR Only:** Non-`INR` currency fails closed (`FOREIGN_CURRENCY_NOT_MODELLED`).
- **Chronology & Over-Sell Guard:** `sale_date < exercise_date` or `sum(shares_sold) > allotted shares` fails closed (`SALE_BEFORE_EXERCISE_DATE`, `SALE_EXCEEDS_ALLOTTED_SHARES`).

## 3. Section 8 Adapters & Needed Field Note
- `from_return_input(return_input)`: checks `screening.deferred_esop_tax` (`-> STARTUP_DEFERRAL_NOT_MODELLED` via `eligible_startup_deferral`) and `screening.capital_gains` (`-> ESOP_SCHEDULE_MISSING` when `capital_gains` or `foreign_assets` / `unlisted_equity` indicate ESOP details are required externally). `RETURN_INPUT_V1` v1.0 has no `esop_allotments[]`/`esop_sales[]` array; Team Lead should add Stage B schedules.
- `to_ici_part(result, template_ici=None, add_perquisite_to_salary=True)`: patches `heads.capital_gains` and optionally adds `perquisite_taxable` into `heads.salary.net`.
