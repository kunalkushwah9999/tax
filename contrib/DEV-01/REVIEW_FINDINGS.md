# DEV-01 Step 0 Adversarial Review Findings

- Target packs reviewed before edits: `rulepacks/SALEXEMP_FY2526`, `rulepacks/HPOS_FY2526`, `rulepacks/DEDVIA_FY2526`
- Reference contracts checked: `rulepacks/_contracts/ICI_0_1`
- Probe script: `contrib/DEV-01/step0_probe.py` (`Ran 20 tests in 0.049s - OK`, Python stdlib `-I -B`)
- Approval status: DRAFT_UNAPPROVED (0 of 30 golden cases approved; 0 of 12 ITR cases approved)

## Findings Matrix

| id | pack | claim | test_name | confirmed | fix_in_zip |
|---|---|---|---|---|---|
| F-SAL-01 | SALEXEMP_FY2526 | `run(doc, params={})` raises raw `KeyError` on missing parameter instead of failing closed (`MISSING_PARAMETER`). | `test_F_SAL_01_missing_param_fails_closed_without_keyerror` | yes | `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (Z1) |
| F-SAL-02 | SALEXEMP_FY2526 | `hra_details` silently accepts `basic_plus_da` > `gross_salary_before_standard_deduction` and exempts up to gross. | `test_F_SAL_02_hra_basic_exceeds_gross_currently_accepted` | yes | `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (Z1) |
| F-SAL-03 | SALEXEMP_FY2526 | Section 8 adapters `from_return_input` and `to_ici_part` are missing from `reference_model.py`. | `test_F_SAL_03_missing_section8_adapters` | yes | `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (Z1) |
| F-SAL-04 | SALEXEMP_FY2526 | M1 rejects LTA/gratuity/leave encashment/commuted pension fields (`UNKNOWN_FIELD`) and lacks dual ICI validation. | `test_F_SAL_04_dual_golden_not_checked_via_ici_and_lta_gratuity_absent` | yes | `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (Z1) |
| F-SAL-05 | SALEXEMP_FY2526 | Multiple employers both claiming HRA do not emit `MULTI_EMPLOYER_HRA_CHECK` or overlapping-date warnings. | `test_F_SAL_05_multi_employer_double_hra_no_warning` | yes | `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (Z1) |
| F-SAL-06 | SALEXEMP_FY2526 | Suspected `run_json` accepts UTF-8 BOM or duplicate JSON keys. | `test_F_SAL_06_run_json_bom_dup_keys_nan` | no | NONE (already rejects BOM/dup/NaN via `parse_strict_json`; keep as-is) |
| F-HPOS-01 | HPOS_FY2526 | `_MONEY` regex uses `$` instead of `\Z` / `fullmatch`, accepting `"100.00\n"` cleanly as `CALCULATED_UNAPPROVED`. | `test_F_HPOS_01_trailing_newline_accepted_in_money_fy_pct` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-02 | HPOS_FY2526 | `_MONEY` (`^\d+\.\d{2}$`) accepts Unicode fullwidth digits and non-canonical leading zeros (`"0100.00"`). | `test_F_HPOS_02_unicode_digits_and_leading_zeros_accepted` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-03 | HPOS_FY2526 | `run_json` uses raw `json.loads(..., parse_float=Decimal)` without duplicate-key rejection, `NaN` rejection hook, or size/depth bounds. | `test_F_HPOS_03_run_json_accepts_dup_keys_and_nan` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-04 | HPOS_FY2526 | Two `SELF_OCCUPIED` properties claiming eligible s.24(b) acquisition interest emit net `-300000.00` instead of Rs `2,00,000.00` aggregate ceiling. | `test_F_HPOS_04_two_sop_exceed_aggregate_200000_cap` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-05 | HPOS_FY2526 | `reference_impl.py` mutates global `decimal.getcontext().prec = 28` on import and lacks Section 8 adapters. | `test_F_HPOS_05_global_decimal_prec_mutated_and_missing_adapters` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-06 | HPOS_FY2526 | Suspected `V-HPOS-002` NEW regime HP loss lapses silently without ADR-011 handling. | `test_F_HPOS_06_new_regime_hp_loss_lapses_without_adr011_alternative` | no | NONE on M2 fixture (`V-HPOS-002` nets `+9600.00`; inspect actual NEW loss case carefully in Z3 without breaking 96 existing tests) |
| F-HPOS-07 | HPOS_FY2526 | `sources.json` labels fragment-based notes (`S-ITA1961-S24-A`, `S-ITA1961-S71`, `S-ITA1961-S57-IIA`) as `PRIMARY_TEXT_READ`. | `test_F_HPOS_07_reading_level_overclaimed_on_fragments` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-HPOS-08 | HPOS_FY2526 | `run(doc, params={})` raises raw `KeyError` on missing parameter instead of failing closed (`MISSING_PARAMETER`). | `test_F_HPOS_08_missing_param_fails_closed_without_keyerror` | yes | `DEV-01_HPOS_FY2526_M3_r1.zip` (Z3) |
| F-DED-01 | DEDVIA_FY2526 | Real `ICI_0_1` valid examples (`V01`, `V02`, `V03`) return `SCOPE_BLOCKED` (`ICI_VERSION_UNSUPPORTED` / `INPUT_MISSING_FIELD`) when passed directly to `ded.run()` (`ici_version: "0.1"` vs `"0.1.0"`, `period.assessment_year` vs top-level). | `test_F_DED_01_real_ici_valid_v01_fails_against_dedvia` | yes | `DEV-01_DEDVIA_FY2526_M2_r1.zip` (Z4) |
| F-DED-02 | DEDVIA_FY2526 | Suspected `80D` senior `premium + medical_expenditure` lacks warning. | `test_F_DED_02_80d_senior_premium_plus_med_allowed_without_order_dep` | no | NONE (already emits `MEDICAL_EXPENDITURE_INSURANCE_CHECK`; verify 80D rules carefully in Z4 without unconfirmed edits) |
| F-DED-03 | DEDVIA_FY2526 | `80EEB` electric-vehicle loan interest returns `SCOPE_BLOCKED` (`SECTION_NOT_SUPPORTED_M1`). | `test_F_DED_03_80eeb_ev_loan_blocked_as_unsupported_m1` | yes | `DEV-01_DEDVIA_FY2526_M2_r1.zip` (Z4) |
| F-DED-04 | DEDVIA_FY2526 | `80D_SELF_FAMILY` workings report `"preventive_kept": "5000.00"` while `allowed` is capped at `"25000.00"` alongside `"25000.00"` premium (making parts sum to `30000.00`). | `test_F_DED_04_80d_preventive_kept_reports_5000_even_when_bucket_capped_at_25000` | yes | `DEV-01_DEDVIA_FY2526_M2_r1.zip` (Z4) |
| F-DED-05 | DEDVIA_FY2526 | Deleting legal parameter (`L_80C_CAP`) produces opaque `INTERNAL_ERROR` instead of explicit `MISSING_PARAMETER`. | `test_F_DED_05_missing_param_returns_opaque_internal_error` | yes | `DEV-01_DEDVIA_FY2526_M2_r1.zip` (Z4) |
| F-DED-06 | DEDVIA_FY2526 | Section 8 adapters `from_return_input` and `to_ici_part` are missing from `DEDVIA_FY2526/reference_model.py`. | `test_F_DED_06_missing_section8_adapters` | yes | `DEV-01_DEDVIA_FY2526_M2_r1.zip` (Z4) |

## Summary Counts
- Total probes executed: `20` (`6` SALEXEMP, `8` HPOS, `6` DEDVIA)
- Confirmed defects (`yes`): `17` (`5` SALEXEMP, `7` HPOS, `5` DEDVIA)
- Disproved / already handled (`no`): `3` (`F-SAL-06`, `F-HPOS-06`, `F-DED-02`) — will NOT be silently altered without a separate failing probe.
- Baseline pack tests prior to any edits (`python -I -B`):
  - `rulepacks/_contracts/ICI_0_1`: `51` passed
  - `rulepacks/SALEXEMP_FY2526`: `6` passed
  - `rulepacks/HPOS_FY2526`: `96` passed
  - `rulepacks/DEDVIA_FY2526`: `211` passed
