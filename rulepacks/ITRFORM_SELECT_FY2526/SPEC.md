# ITRFORM_SELECT_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `ca_reviewed`, `filing_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `production_ready`, `public_release_authorized` are all `false`.

## 1. Purpose
Determines legally eligible ITR form(s) (`ITR-1`, `ITR-2`, `ITR-3`, `ITR-4`) and selects the minimum-complexity recommended form under `ITA_1961` + Rule 12 (`Income-tax Rules, 1962`, incl. Notification No. `45/2026` summary) for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`).

## 2. Entrypoints & Input Schema (`reference_model.py`)
- Entrypoints: `run(doc, params=None, readings=None)`, `compute`, `run_json`, `from_return_input`, `to_ici_part`.
- Required top-level keys (strict key whitelist; no floats; `MONEY_RE.fullmatch` 2-decimal strings):
  - `period`: `"FY2025-26"`
  - `act`: `"ITA_1961"`
  - `regime`: `"NEW"` or `"OLD"`
  - `total_income`: `"0.00"` .. `"9999999999999.99"`
  - `taxpayer`: `{"taxpayer_type": "INDIVIDUAL", "residency": "ROR"|"RNOR"|"NON_RESIDENT"}`
  - `income_profile`:
    - `has_salary_or_pension` (`bool`)
    - `house_property_count` (`int >= 0`, booleans rejected)
    - `has_capital_gains` (`bool`)
    - `ltcg_112a_amount` (money string)
    - `has_other_capital_gains` (`bool`)
    - `has_other_sources` (`bool`)
    - `has_lottery_or_horse_race` (`bool`)
    - `has_vda_income` (`bool`)
    - `vda_is_business` (optional `bool`, default `false`)
    - `has_business_or_profession` (`bool`)
    - `business_mode` (`"NONE"`, `"PRESUMPTIVE_44AD"`, `"PRESUMPTIVE_44ADA"`, `"PRESUMPTIVE_44AE"`, `"REGULAR_BOOKS"`, `"FNO_TRADING"`, `"INTRADAY_SPECULATIVE"`, `"PARTNER_REMUNERATION_FIRM"`, `"COMMISSION_BROKERAGE_AGENCY"`)
    - `business_turnover_or_receipts` (optional money string, default `"0.00"`)
    - `cash_receipts_within_5pct` (optional `bool`, default `false`)
    - `goods_carriages_count` (optional `int >= 0`, default `0`)
    - `agricultural_income` (money string)
    - `has_special_rate_115bbe` (optional `bool`, default `false`)
  - `disqualifiers`:
    - `is_company_director` (`bool`)
    - `holds_unlisted_equity_shares` (`bool`)
    - `has_foreign_assets` (`bool`)
    - `has_foreign_income` (`bool`)
    - `has_foreign_signing_authority` (`bool`)
    - `has_brought_forward_loss` (`bool`)
    - `has_carry_forward_loss` (`bool`)
    - `loss_is_business_or_speculative` (optional `bool`, default `false`)
    - `has_deferred_esop_tax` (`bool`)
    - `has_tds_194n` (`bool`)
    - `has_tax_relief_u_s_90_90A_91` (optional `bool`, default `false`)
  - Optional top-level: `readings`.

## 3. Statutory Form Rules & Selection Precedence
1. **Non-individual (`HUF`/`FIRM`/`LLP`/`COMPANY`/etc.):** `SCOPE_BLOCKED` (`UNSUPPORTED_TAXPAYER_TYPE`).
2. **Complexity order of eligible forms:** `ITR-1` / `ITR-4` (simplified, mutually exclusive) -> `ITR-2` (no business/profession) -> `ITR-3` (universal individual form).
3. **`ITR-1` (Sahaj) Exclusions (`Rule 12(1)(a)`):**
   - `residency != "ROR"`
   - `total_income > 50,00,000.00`
   - `has_business_or_profession`
   - `house_property_count > hp_limit` (`2` under `RD-ITR-01=TWO_HOUSE_PROPERTIES`, `1` under `ONE_HOUSE_PROPERTY`)
   - `agricultural_income > 5,000.00`
   - `has_other_capital_gains` or `ltcg_112a_amount > 1,25,000.00`
   - `has_lottery_or_horse_race`, `has_vda_income`, `has_special_rate_115bbe`
   - `is_company_director`, `holds_unlisted_equity_shares`, `has_foreign_assets`, `has_foreign_income`, `has_foreign_signing_authority`, `has_brought_forward_loss`, `has_carry_forward_loss`, `has_deferred_esop_tax`, `has_tds_194n`, `has_tax_relief_u_s_90_90A_91`.
4. **`ITR-4` (Sugam) Exclusions (`Rule 12(1)(ca)`):**
   - Requires `has_business_or_profession == true` AND `business_mode in PRESUMPTIVE_MODES`.
   - `PRESUMPTIVE_44AD` limit: Rs 2Cr (`3Cr` when `cash_receipts_within_5pct`); `PRESUMPTIVE_44ADA`: Rs 50L (`75L` when `cash_receipts_within_5pct`); `PRESUMPTIVE_44AE`: `1..10` goods carriages.
   - Same Rs 50L total income, ROR, Rs 5k agro, <=1.25L 112A, HP count (`RD-ITR-01`), director, unlisted equity, foreign asset/income/signing authority, BF/CF loss, deferred ESOP, 115BB/115BBH/115BBE, 90/90A/91 exclusions as ITR-1, plus `RD-ITR-02` for `s.194N`.
5. **`ITR-2` Exclusions (`Rule 12(1)(b)`):**
   - Excluded whenever `has_business_or_profession` is `true`, `vda_is_business` is `true`, or `loss_is_business_or_speculative` is `true`.
6. **`ITR-3` (`Rule 12(1)(c)`):** Always eligible for supported `INDIVIDUAL` taxpayers.

## 4. ADR-011 `ORDER_DEPENDENT` Readings
- `RD-ITR-01`: `TWO_HOUSE_PROPERTIES` vs `ONE_HOUSE_PROPERTY` (`house_property_count == 2` when no other disqualifier forces `ITR-2`/`ITR-3`).
- `RD-ITR-02`: `ALLOW_ITR4_FOR_PRESUMPTIVE` vs `EXCLUDE_ITR4_FORCE_ITR3` (`has_tds_194n == true` on an otherwise eligible `ITR-4` profile).

## 5. Output Schema
`{"pack_id", "pack_version", "status", "period", "act", "claims", "results": {"recommended_form", "eligible_forms", "excluded_forms", "is_presumptive", "form_10iea_context_relevant", "alternative_recommended_form", ...}, "warnings", "reason_codes"}`.
