# SPEC - ASSEMBLER_FY2526 0.1.0 (ADR-012 Pipeline Assembler)

Status: **DRAFT_UNAPPROVED**. Every claim flag (`approved`, `filing_ready`, `ca_reviewed`, `production_ready`,
`independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized`) is `false`.
Currently `0 / 30` golden cases and `0 / 12` ITR-form cases have independent CA approval.

## 1. Scope & Purpose

Orchestrates the TaxDesk Milestone M1 resident individual tax preparation pipeline for **FY 2025-26 (AY 2026-27)** under the **Income-tax Act 1961** following **ADR-012**:

`RETURN_INPUT_V1 -> (SALPERQ_FY2526 -> SALEXEMP_FY2526 + HPOS_FY2526) -> SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526 -> COMPUTE_RESULT_V1`

## 2. Accepted Input Shapes

1. **Direct `RETURN_INPUT_V1`** object (closed contract schema checked via `RETURN_INPUT_V1`).
2. **Extended Assembler Wrapper** object `{return_input, salary_perquisites?, salary_exemptions?, other_sources_unmodelled_category?, chapter_via?, as_of?, ici?}` (closed keys):
   - Either `return_input` (with optional `salary_perquisites` per-employer list matching `SALPERQ_FY2526`, optional `salary_exemptions` per-employer list matching `SALEXEMP_FY2526` M2 schedules, optional `other_sources_unmodelled_category` enum `"OTHER" | "WINNINGS_115BBJ_ONLINE_GAMING" | "IMMOVABLE_PROPERTY_GIFT"`, optional `chapter_via` rich claim block matching `DEDVIA_FY2526`, and optional `as_of` date `YYYY-MM-DD`),
   - Or direct `ici` (`ICI 0.1` `SINGLE` / `DUAL` document) starting from `SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526` for OpenAPI stateless/return `/compute` endpoints.

## 3. Rules (`R-ASM-01` .. `R-ASM-12`)

1. **`R-ASM-01` Strict Parsing & Fail-Closed Input Validation:** Rejects non-objects, duplicate keys, BOM, `NaN`/`Infinity`, JSON floats, excessive depth/size, and schema errors as `INPUT_REJECTED` (no partial figures).
2. **`R-ASM-02` Product & Statutory Scope Gates:** Blocks (`SCOPE_BLOCKED`) on `taxpayer.residency != "ROR"` (`RESIDENCY_NOT_SUPPORTED`), `taxpayer.type != "INDIVIDUAL"`, out-of-scope period/Act, or unsupported screening flags (`company_director` -> `ITR1_INELIGIBLE`; `capital_gains` / `business_income` / `vda_income` / `lottery_or_special_rate_income` / `agricultural_income` / `foreign_*` / `brought_forward_losses` / `carry_forward_losses` / `unlisted_equity` / `deferred_esop_tax` / `tds_194N` / `unmodelled_income` -> `PRODUCT_SCOPE_UNSUPPORTED`). Note: screening `capital_gains` marks product scope unsupported without asserting legal ITR-1 ineligibility when `unmodelled_income` might fit s.112A legal limits.
3. **`R-ASM-03` Unknown vs Provisional Fact Completeness:**
   - Unknown core income facts (`completeness.income_completeness == "UNKNOWN"` or `fact_status.{salary,interest,house_property,other_sources} == "UNKNOWN"`) MUST return `SCOPE_BLOCKED` (`INFORMATION_REQUIRED`); unknown is never coerced to `"0.00"`.
   - Incomplete deduction inventory (`completeness.deduction_inventory_complete == false` or `fact_status.deductions == "UNKNOWN"`) runs provisionally treating null deductions as `"0.00"` with `inputs_complete = false`, `comparison.recommendation_suppressed = true` (`INCOMPLETE_DEDUCTION_INVENTORY`), and warning `INCOMPLETE_DEDUCTION_INVENTORY`.
4. **`R-ASM-04` Preceding-Day Age Attainment:** Attained age on FY end (`2026-03-31`) adds 1 day (`dob == YYYY-04-01` reaches milestone age under FY2025-26, matching `ICI_0_1` R-ICI-07).
5. **`R-ASM-05` Head Pack Stage (`SALPERQ_FY2526` -> `SALEXEMP_FY2526` + `HPOS_FY2526`):** Computes s.17(2) employer retirement excess (> `750000.00`), Rule 3(7)(iii) free meals, and Rule 3(7)(iv) gift vouchers via `SALPERQ_FY2526` (blocking unmodelled perquisites/ESOP), feeds regime-specific gross salary into `SALEXEMP_FY2526` (single std deduction `75000.00` NEW / `50000.00` OLD, HRA u/s 10(13A), PT u/s 16(iii), plus M2 LTA u/s 10(5), gratuity u/s 10(10), leave encashment u/s 10(10AA), commuted pension u/s 10(10A), VRS u/s 10(10C), Form 16, and employment overlap checks, blocking on unmodelled perquisites) and House Property + Other Sources (up to 2 self-occupied aggregate `200000.00` ceiling OLD / disallowed NEW, unpaid municipal taxes, `dividend_interest_expense`, and categorized `UNMODELLED_OTHER_SOURCES` blocks via `other_sources_unmodelled_category`; `aggregation_amount` respects NEW-regime HP loss lapse vs OLD-regime `-200000.00` cap / `150000.00` excess carry-forward).
6. **`R-ASM-06` Set-Off Stage (`SETOFF_FY2526`):** Projects heads into `ICI 0.1` and applies intra-head/inter-head loss set-off prior to `DEDVIA_FY2526`.
7. **`R-ASM-07` Chapter VI-A Stage (`DEDVIA_FY2526`):** Automatically projects `80C`, `80D`, `80CCD_1B`, employer `80CCD_2`, and statutory interest deductions (`80TTA` on `eligible_savings` for `BELOW_60`; `80TTB` on `eligible_savings + eligible_bank_fd` for `SENIOR` / `SUPER_SENIOR`, unless explicit `chapter_via` overrides are given) under both regimes as requested.
8. **`R-ASM-08` Liability Stage (`LIABILITY_FY2526`):** Validates assembled `ICI 0.1` and computes slab/rebate/marginal relief/cess (`SURCHARGE_RANGE_NOT_IN_M1` above `5000000.00` returns `SCOPE_BLOCKED`).
9. **`R-ASM-09` ADR-011 Statutory Ambiguity (`ORDER_DEPENDENT`):** Whenever `SALPERQ_FY2526` (`order_dependent`) or `DEDVIA_FY2526` raises `ORDER_DEPENDENT` or `READING_AMBIGUOUS`, re-runs downstream stages through `LIABILITY_FY2526` with `alternative_total` and records `open_questions[]` with both `amount_used` and `alternative_amount`.
10. **`R-ASM-10` Belated Filer Guard (R16):** If `filing.return_type == "BELATED"`, forces `filing_timeliness = "BELATED"`, `recommendation_suppressed = true`, `cheaper_regime = null`, `difference_rupees = null`, `suppression_reason = "BELATED_REGIME_CHOICE_NEEDS_CA"`, and emits neutral summary text free of savings/recommendation claims.
11. **`R-ASM-11` Settlement & Unknown Credits:** When `fact_status.credits == "UNKNOWN"` (or all credit fields are `null`), `taxes_paid = null`, `net_tax_payable = null`, `refund_due = null`. Otherwise `total_tax - taxes_paid == net_tax_payable - refund_due`.
12. **`R-ASM-12` Pinned Manifest & Contract Verification:** Pins every executed pack to its live `MANIFEST.sha256` digest via `PACK_MANIFEST_V1` and validates every output against `COMPUTE_RESULT_V1.validate()` before returning.
13. **`R-ASM-13` Explainable Step Workings (`U3`):** Emits ordered `W-0001..` `workings` steps across `SALPERQ -> SALEXEMP -> HPOS (per regime) -> SETOFF -> DEDVIA -> LIABILITY`, preserving all existing scalar `values` while adding machine-readable `inputs`, `outputs`, cited `parameters` (with `id`, `value`, `citations`, `reading_level`), and `pii_redacted: true`.
