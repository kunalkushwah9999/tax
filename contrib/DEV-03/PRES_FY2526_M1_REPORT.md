# DEV-03 REPORT: PRES_FY2526 (M1)

- **Pack ID:** `PRES_FY2526` (`version = 0.1.0`, `status = DRAFT_UNAPPROVED`)
- **Author:** DEV-03 (branched from `origin/main` `59a3b08` on `dev-03/work`)
- **Milestone:** M1 -- Presumptive business & profession income under **ss. 44AD, 44ADA, 44AE** of the Income-tax Act, 1961 (`FY2025-26` / `AY2026-27`, `INDIVIDUAL` taxpayers).
- **Archive:** `DEV-03_PRES_FY2526_M1_r1.zip` (all `claims` flags strictly `false`).

## Scope Implemented
- **s.44AD:** `6%` on digital/banking receipts, `8%` on cash receipts; `Rs 2.00 Cr` standard ceiling or `Rs 3.00 Cr` when `cash_receipts / total_turnover <= 5%`; declared profit honored only when `>= deemed_floor`; `opt_out`, `opted_out_prior_5y`, and `excluded_business_44ad_6` fail closed (`PRESUMPTIVE_EXIT_NOT_MODELLED`, `INELIGIBLE_44AD_BUSINESS`).
- **s.44ADA:** `50%` on gross receipts; `Rs 50.00 L` standard ceiling or `Rs 75.00 L` when cash share `<= 5%`.
- **s.44AE:** Max `10` goods carriages owned at any time in the year (`max(len(vehicles), max_vehicles_owned_during_year)`); `HEAVY` (`gvw > 12.00 MT`) at `Rs 1,000/ton/month`; `LIGHT` (`<= 12.00 MT`) at `Rs 7,500/month` for part-month owned (`1..12`), per-vehicle `declared_income >= floor`.
- **Residency & ITR Hint:** `NON_RESIDENT` fails closed (`NON_RESIDENT_INELIGIBLE_PRESUMPTIVE`); `RNOR` computes presumptive income but emits `RNOR_REQUIRES_ITR3` warning and `itr_form_hint = "ITR-3"`; `ROR` emits `itr_form_hint = "ITR-4"` (subject to Rule 12 disqualifiers in `ITRFORM_SELECT_FY2526`).
- **Readings (`NEEDS_VERIFICATION`):** `RD-PRES-01` (`ROUND_HALF_UP` vs `CEILING_PAISE` for sub-paisa deemed floors) and `RD-PRES-02` (`EXACT_PROPORTIONAL_TONS` vs `CEIL_WHOLE_TON` for fractional GVW tonnage > 12.00 MT). Both compute `alternative_total` and emit `ORDER_DEPENDENT` whenever results differ.
- **Contracts:** `from_return_input(return_input, pres_context)` and `to_ici_part(result, return_input, version="0.1" | "0.1.1")` emit contract-valid `ICI 0.1` and `ICI 0.1.1` (`PRESUMPTIVE_44AD` / `44ADA` / `44AE` flags).
