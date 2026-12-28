# PRES_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `ca_reviewed`, `filing_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `production_ready`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes presumptive business and profession income under Sections `44AD`, `44ADA`, and `44AE` of the `Income-tax Act, 1961` for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`), emitting the `business_profession` head (`ICI 0.1` / `ICI 0.1.1`) plus an informational `itr_form_hint`.

## 2. Inputs & Validation (`reference_model.py`)
- Entrypoints: `run(doc, params=None, readings=None)`, `compute`, `run_json`, `from_return_input`, `to_ici_part`.
- Required top-level keys (strict key whitelist, zero floats, `MONEY_RE.fullmatch` 2-decimal strings):
  - `period`: `"FY2025-26"`, `act`: `"ITA_1961"`, `regime`: `"NEW" | "OLD" | "DUAL"`
  - `taxpayer`: `{"taxpayer_type": "INDIVIDUAL", "residency": "ROR"|"RNOR"|"NON_RESIDENT"}`
  - `scheme`: `"44AD"` | `"44ADA"` | `"44AE"`
  - Optional: `opt_out` (`bool`), `opted_out_prior_5y` (`bool`), `excluded_business_44ad_6` (`bool`), `digital_receipts` (`money`), `cash_receipts` (`money`), `declared_profit` (`money`), `vehicles` (`[{"id", "vehicle_kind": "HEAVY"|"LIGHT", "gross_vehicle_weight_tons"?, "months_owned": int 1..12, "declared_income"?}]`), `max_vehicles_owned_during_year` (`int`), `readings` (`dict`).

## 3. Statutory Computation Rules & Scope Blocks
1. **`NON_RESIDENT` on `44AD`/`44ADA`:** `SCOPE_BLOCKED` (`NON_RESIDENT_INELIGIBLE_PRESUMPTIVE`).
2. **`opt_out == true`, `opted_out_prior_5y == true`, or `declared_profit < presumed_floor`:** `SCOPE_BLOCKED` (`PRESUMPTIVE_EXIT_NOT_MODELLED`).
3. **`excluded_business_44ad_6 == true` (`44AD`):** `SCOPE_BLOCKED` (`INELIGIBLE_44AD_BUSINESS`).
4. **Ceilings (`TURNOVER_ABOVE_LIMIT` -> `SCOPE_BLOCKED`):**
   - `44AD`: `digital + cash > (30000000.00 if cash / total <= 0.05 else 20000000.00)`.
   - `44ADA`: `digital + cash > (7500000.00 if cash / total <= 0.05 else 5000000.00)`.
   - `44AE`: `max(len(vehicles), max_vehicles_owned_during_year) > 10`.
5. **Deemed Presumptive Income:**
   - `44AD`: `max(round(digital * 0.06 + cash * 0.08), declared_profit or 0)`.
   - `44ADA`: `max(round((digital + cash) * 0.50), declared_profit or 0)`.
   - `44AE`: per vehicle floor = `1000.00 * gvw_tons * months_owned` (`HEAVY` GVW `> 12.00` MT) or `7500.00 * months_owned` (`LIGHT`), summed and compared against `declared_profit` / per-vehicle `declared_income`.
6. **ADR-011 Readings:** `RD-PRES-01` (`ROUND_HALF_UP` vs `CEILING_PAISE` per `PC-15`) and `RD-PRES-02` (`EXACT_PROPORTIONAL_TONS` vs `CEIL_WHOLE_TON` on fractional MT `44AE` vehicles).
7. **ITR Hint:** `ITR-4` when `residency == "ROR"`, else `ITR-3` (`RNOR` cannot use `ITR-4`), marked `DRAFT_UNAPPROVED` informational hint only.
