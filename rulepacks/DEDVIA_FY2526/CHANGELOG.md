# CHANGELOG - DEDVIA_FY2526

All notable changes to `rulepacks/DEDVIA_FY2526` are recorded here. Status remains **DRAFT_UNAPPROVED**.

## 0.2.0 (M2) - 2026-12-15
- **Added Section 80EEB (`F-DED-03`)**: Electric vehicle loan interest deduction up to `L_80EEB_CAP` (`150000.00`), requiring `electric_vehicle=true`, `lender_eligible=true`, `OLD` regime only, and valid ISO calendar `loan_sanction_date` (`INPUT_DATE_FORMAT`, `MONTH_MAX_DAYS`, leap-year rules parameterised via `PP_*` in `pack.json`) within `2019-04-01..2023-03-31` (`L_80EEB_SANCTION_START_YYYYMMDD`, `L_80EEB_SANCTION_END_YYYYMMDD`). Citation `CIT_80EEB` grounded with `OFFICIAL_SUMMARY_READ` (`SRC_ITD_80EEB`); `act_2025` marked `UNMAPPED (NEEDS_VERIFICATION)`.
- **Added Section 8 adapters (`F-DED-01` / `F-DED-06`)**: `from_return_input(return_input, pack=None)` and `to_ici_part(result, template_ici=None, pack=None)` supporting frozen `RETURN_INPUT_V1` (including CBDT Circular 28/2016 DOB -> `age_category` mapping and `employer_type: "PRIVATE" -> "OTHER"`) and frozen `ICI_0_1` (`ici_version: "0.1"`, merging `80D_SELF_FAMILY` + `80D_PARENTS` into `by_section["80D"]`).
- **Fixed F-DED-04 (`80D` `workings.preventive_kept`)**: Capped `preventive_kept` after `BUCKET_CAP_80D_*` via `min(surv[index], max(ZERO, line["amount"] - subtotal))` (`DV-D80-21`, `DV-D80-22`).
- **Fixed F-DED-05 (`MISSING_PARAMETER`)**: Missing legal, reading, policy, or `legal_lists` entries now fail closed as `SCOPE_BLOCKED` (`MISSING_PARAMETER`) instead of `INTERNAL_ERROR` / `__init__` crash.
- **Expanded Tests, Examples, Mutations & Manifest**: `167` hand-derived vectors (`+15` M2 vectors), `T5_M2FixesAndAdapters` (`220`-trial `Fraction` oracle + adapter/boundary/hostile tests), `test_integration_contracts.py` against real `ICI_0_1` & `RETURN_INPUT_V1` examples, `78+35+2 = 115` mutants in parallelized `check_mutations.py`, `make_manifest.py --check` with `EXTRA = []`.

## 0.1.0 (M1)
- Initial DEV-01 M1 pack covering Chapter VI-A deductions (`80C`, `80CCC`, `80CCD(1)/(1B)/(2)`, `80D`, `80DD`, `80DDB`, `80E`, `80GGC`, `80TTA`, `80TTB`, `80U`, `80GG`, `80G`), ADR-011 readings `RD-01..RD-05`, `152` vectors, and `101` mutants.
