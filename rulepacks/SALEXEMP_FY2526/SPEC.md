# SALEXEMP_FY2526 - Salary Head Computation Specification (M2)

- Pack ID: `SALEXEMP_FY2526`
- Version: `0.2.0`
- Owner: `DEV-01`
- Period: `FY2025-26` / `AY2026-27` (resident individual, `ITA_1961`)
- Status: `DRAFT_UNAPPROVED` (all `claims.*` strictly `false`; 0 of 30 golden cases approved; 0 of 12 ITR cases approved)

## 1. Scope and Exclusions

Computes net chargeable income under the head "Salaries" per requested regime (`NEW`, `OLD`, or `DUAL`):
- Section 16(ia) Standard Deduction (`75000.00` NEW, `50000.00` OLD) once per taxpayer per regime.
- Section 16(iii) Professional Tax (`OLD` only, capped at `2500.00` across all employers).
- Section 10(13A) / Rule 2A House Rent Allowance (`OLD` only; `basic_plus_da <= gross` and `hra_received <= gross` enforced).
- Section 10(5) / Rule 2B Leave Travel Allowance (`OLD` only; max 2 journeys in 4-year block, within India, fare ceiling; always emits `LTA_BLOCK_YEAR_CHECK_BY_USER`).
- Section 10(10) Gratuity (`NEW` and `OLD`: `GOVERNMENT` 100%, `COVERED_POGA` 15/26 with >6m round-up, `NOT_COVERED` 15/30 completed years; `2000000.00` cumulative ceiling across employers and prior claims).
- Section 10(10AA) Leave Encashment (`NEW` and `OLD` on retirement/separation: `GOVERNMENT` 100%; non-govt `2500000.00` cumulative ceiling, 10-month average, 30 days/year; during-service receipts fully taxable).
- Section 10(10A) Commuted Pension (`NEW` and `OLD`: `GOVERNMENT` 100%; non-govt 1/3 of full commutable value with gratuity else 1/2).
- Section 10(10C) VRS Compensation (`NEW` and `OLD`: one-time `500000.00` cumulative ceiling when `scheme_meets_rule_2ba` is true and not previously claimed).
- Form 16 breakup (`salary_17_1 + perquisites_17_2 + profits_in_lieu_17_3 == gross`, `tds_deducted` aggregation) and `employment_period` overlap warning (`OVERLAPPING_EMPLOYMENT_DATES`, finding only).

Out of scope (`SCOPE_BLOCKED`):
- Perquisites (`ESOP_RSU`, employer PF/NPS/superannuation > 7.5L, free meals, gifts) -> `SALPERQ_FY2526` or `has_unmodelled_exemptions_or_perquisites: true` -> `PERQUISITE_OR_EXEMPTION_NOT_MODELLED`.
- Multi-journey LTA lump-sum exceeding remaining block slots (> 0) -> `LTA_BLOCK_SPLIT_REQUIRED`.
- ITA 2025 periods, Chapter VI-A deductions (`DEDVIA_FY2526`), set-off (`SETOFF_FY2526`), and tax calculation (`LIABILITY_FY2526`).

## 2. Input Contract

Top-level keys (closed object): `period` (`"FY2025-26"`), `act` (`"ITA_1961"`), `regime` (`"NEW" | "OLD" | "DUAL"`), `salary_by_employer` (`0..20` employers).
Money fields: unsigned 2-decimal ASCII strings (`<= 18` chars, `^(0|[1-9][0-9]*)\.[0-9]{2}\Z`). Floats, trailing `\n`, leading zeros, Unicode digits, commas, BOM, duplicate keys, and cyclic objects are rejected (`INPUT_REJECTED`).

Per-employer required: `id`, `gross_salary_before_standard_deduction`.
Per-employer optional: `professional_tax_paid`, `has_unmodelled_exemptions_or_perquisites`, `hra_details`, `lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, `employment_period`.

## 3. Output Envelope and Reason Codes

Returns standard TaxDesk envelope (`pack_id`, `pack_version: "0.2.0"`, `status`, `results`, `workings`, `warnings`, `scope_blocked`).
Key `INPUT_REJECTED` codes: `MISSING_PARAMETER`, `BAD_JSON`, `BODY_TOO_LARGE`, `DUPLICATE_KEY`, `BAD_NUMBER`, `BAD_TYPE`, `BAD_MONEY`, `BAD_INT`, `BAD_DATE`, `BAD_DATE_RANGE`, `BAD_ENUM`, `MISSING_FIELD`, `UNKNOWN_FIELD`, `ARRAY_BOUNDS`, `BAD_EMPLOYER_ID`, `DUPLICATE_EMPLOYER_ID`, `HRA_EXCEEDS_GROSS_SALARY`, `HRA_BASIC_EXCEEDS_GROSS`, `LTA_EXCEEDS_GROSS_SALARY`, `GRATUITY_EXCEEDS_GROSS_SALARY`, `LEAVE_ENCASHMENT_EXCEEDS_GROSS`, `PENSION_EXCEEDS_GROSS_SALARY`, `INCONSISTENT_PENSION`, `VRS_EXCEEDS_GROSS_SALARY`, `FORM16_GROSS_MISMATCH`, `EXEMPT_RECEIPTS_EXCEED_GROSS`, `EXEMPTIONS_EXCEED_GROSS_SALARY`, `INCONSISTENT_PRIOR_LTA`, `INCONSISTENT_PRIOR_GRATUITY`, `INCONSISTENT_PRIOR_LEAVE`.
Key `WARNING`/`INFO` codes: `LTA_BLOCK_YEAR_CHECK_BY_USER`, `LTA_BLOCK_QUOTA_EXHAUSTED`, `OVERLAPPING_EMPLOYMENT_DATES`, `MULTI_EMPLOYER_HRA_CHECK`, `EMPLOYMENT_OUTSIDE_FY`, `LEAVE_ENCASHMENT_DURING_SERVICE_TAXABLE`, `VRS_CONDITIONS_NOT_MET`, `HRA_EXEMPTION_RULE_2A_NEEDS_CA`, `PROFESSIONAL_TAX_CLAMPED`, `NEW_REGIME_EXEMPTIONS_DISALLOWED`, `SALARY_DEDUCTIONS_CLAMPED_TO_ZERO`.

## 4. Section 8 Adapters and Needed Fields in RETURN_INPUT_V1

- `from_return_input(return_input: dict) -> dict`: pure adapter converting `RETURN_INPUT_V1` documents. If `fact_status.salary == "UNKNOWN"`, `gross` is missing, or `lta_claimed > 0` / `other_exemptions > 0` without detailed schedules, sets `has_unmodelled_exemptions_or_perquisites: true` so execution fails safely (`SCOPE_BLOCKED`) instead of guessing.
- `to_ici_part(result: dict, return_input: dict | None = None, params: dict | None = None) -> dict`: builds `ICI_0_1` `heads.salary.net` fragment (`SINGLE` or `DUAL`), or full validated `ICI_0_1` document when `return_input` is provided.
- **Needed fields in `RETURN_INPUT_V1` (not modified by DEV-01)**: optional employer sub-objects matching M2 `lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, and `employment_period`. Documented in `GAPS.md` for contract owner.

## 5. Worked Examples (Derivation First)

- **LTA (V15 DUAL)**: gross `1000000.00`, `lta_received="60000.00"`, `actual="55000.00"`, `limit="48000.00"`, India `true`, `1` journey, `1` prior. OLD: `min = 48000.00`, net `1000000 - 48000 - 50000 = 902000.00`. NEW: LTA disallowed u/s 115BAC(1A), net `1000000 - 75000 = 925000.00`.
- **Covered Gratuity Boundary (V20 vs V21)**: `last_drawn="104000.00"`, `10` years + `7` months (`> 6` -> `11` yrs): `104000 * 11 * 15 / 26 = 660000.00` exempt. With `6` months (`not > 6` -> `10` yrs): `600000.00` exempt.
- **Commuted Pension Rounding (V31)**: non-govt with gratuity, full commutable `100000.00`, received `100000.00` -> `1/3 * 100000 = 33333.33` exempt in BOTH `NEW` and `OLD` regimes.
