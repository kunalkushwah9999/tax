# RETURN_INPUT_V1 - Whole-Return Taxpayer Input Contract (SPEC)

Contract `RETURN_INPUT_V1` - kind `SPEC` - owner `DEV-11` - version `1.0.0` - status `DRAFT_UNAPPROVED`.
Nothing in this contract implies CA approval, filing readiness, or legal verification.

## 1. Purpose

Defines the strict JSON input document sent from the web UI / Java API (`POST /api/v1/compute`, `POST /api/v1/returns/{id}/compute`) to the Python engine host (`S2`), carrying everything needed by Stage A head packs (`SALEXEMP`, `SALPERQ`, `HPOS`, `OSRC`), `SETOFF`, `DEDVIA`, `LIABILITY`, `SURCHARGE`, `COMPLIANCE`, and screening / completeness checks without guessing missing facts or carrying PII (`PAN`, `Aadhaar`, name, email).

## 2. Top-Level Document Shape (`return_input.schema.json`)

Required top-level keys (`15`), closed schema (`additionalProperties: false`):
- `return_input_version`: string, must equal `"1.0"` (`R-RI-01`).
- `period`: `{act, income_fy, assessment_year, tax_year}` (`R-RI-05`, identical shape to `ICI_0_1`: `ITA_1961` sets consecutive `income_fy` + `assessment_year` and `tax_year: null`; `ITA_2025` sets `tax_year` and `income_fy: null, assessment_year: null`).
- `taxpayer`: `{type, residency, dob}` (`type`: `"INDIVIDUAL"`; `residency`: `"ROR" | "RNOR" | "NON_RESIDENT"`; `dob`: `YYYY-MM-DD` `<= period_end`, warning `DOB_IMPLAUSIBLE` before `1900-01-01`).
- `regime`: `"NEW" | "OLD" | "BOTH"` (`R-RI-02`).
- `filing`: `{return_type, filing_date, due_date}` (`return_type`: `"ORIGINAL" | "BELATED" | "REVISED" | "UNKNOWN"`; dates `YYYY-MM-DD | null`). Emits warning `BELATED_REGIME_CHOICE_NEEDS_CA` (`R16`) when `BELATED`. Rejects `ORIGINAL` when both dates exist and `filing_date > due_date` (`R-RI-12`).
- `salary_by_employer`: array (0..50) of employer objects (`id` required unique non-empty string, `gross_salary_before_standard_deduction` required money or `null` if `fact_status.salary == "UNKNOWN"`, plus optional Stage A salary/HRA/perquisite/PT/NPS fields; closed object keys).
- `interest`: `{eligible_savings, eligible_bank_fd, nonqualifying_deposit}` (money or `null` iff `fact_status.interest == "UNKNOWN"`).
- `house_properties`: array (0..50) of property objects matching `HPOS_FY2526` (`14` required + `5` optional fields, unique `property_id`, closed keys, vacancy/rent/unrealised/loan consistency rules `R-RI-08`).
- `other_sources`: `{interest_savings, interest_deposits, interest_refund, dividends, family_pension, gifts_non_relative_total, winnings}` required + optional `dividend_interest_expense`, `has_unmodelled_receipts` (`R-RI-09`, matching `HPOS_FY2526`; checks consistency with `interest` when confirmed).
- `deductions`: `{"80C", "80D", "80CCD_1B"}` required summary strings (or `null` iff `fact_status.deductions == "UNKNOWN"`) + optional `"chapter_via"` (`{claims, context}` supporting rich `DEDVIA_FY2526` claims; closed keys, consistency check `R-RI-10`).
- `exempt_income_for_rate`: `{agricultural}` (non-negative money).
- `credits`: `{tds, tcs, advance_tax, self_assessment_tax}` (non-negative money, or `null` iff `fact_status.credits == "UNKNOWN"`).
- `fact_status`: `{salary, interest, house_property, other_sources, deductions, credits}` (`"CONFIRMED" | "UNKNOWN"`).
- `completeness`: `{income_completeness, deduction_inventory_complete}` (`"CONFIRMED" | "UNKNOWN"`, `bool`).
- `screening`: exact `19` required boolean flags matching `taxdesk/golden_cases_v0.json` (`R-RI-13`).
- Optional top-level key: `unmodelled_income` (`null` or `{"type": non-empty str, "amount": non-negative money}`).

## 3. Rules & Error / Warning Codes

| Rule | Description | Findings |
|---|---|---|
| `R-RI-01` | Contract version equals `"1.0"` | `BAD_VERSION` |
| `R-RI-02` | Closed objects, required keys, exact types, `regime` in enum | `NOT_AN_OBJECT`, `MISSING_KEY`, `UNKNOWN_KEY`, `WRONG_TYPE`, `BAD_ENUM` |
| `R-RI-03` | Non-negative ASCII 2-decimal money (`<= 15` int digits, no `-0.00`, no float, no sci/whitespace) | `BAD_MONEY`, `NEGATIVE_NOT_ALLOWED` |
| `R-RI-04` | `fact_status[block] == "UNKNOWN"` permits `null` inside that block; `CONFIRMED` forbids `null` | `UNKNOWN_VALUE_WITH_CONFIRMED_STATUS`; warnings `INCOMPLETE_FACTS`, `UNCONFIRMED_DEDUCTIONS` |
| `R-RI-05` | Period consistency (`ITA_1961` / `ITA_2025`, consecutive FY/AY) | `BAD_PERIOD`, `BAD_ENUM` |
| `R-RI-06` | `dob` valid date `<= period_end`; derive age category (preceding-day rule) | `BAD_DATE`, `DOB_AFTER_PERIOD_END`; warning `DOB_IMPLAUSIBLE` |
| `R-RI-07` | `salary_by_employer` unique `id`s, valid `employer_type`, non-negative money fields | `DUPLICATE_EMPLOYER_ID`, `BAD_ENUM`, `BAD_MONEY` |
| `R-RI-08` | `house_properties` unique `property_id`, `0 < ownership_share_percent <= 100`, `0 <= vacancy_months <= 12`, `HPOS` rent/unrealised/loan invariants | `DUPLICATE_PROPERTY_ID`, `INVALID_PERCENT`, `INVALID_INT`, `INCONSISTENT_INPUT`, `BAD_FY`, `MISSING_KEY` |
| `R-RI-09` | `other_sources` consistency with `interest` (`interest_savings == eligible_savings`, `interest_deposits == eligible_bank_fd + nonqualifying_deposit` when confirmed) | `INCONSISTENT_INTEREST`; warning `UNMODELLED_RECEIPTS_PRESENT` |
| `R-RI-10` | `deductions` closed `chapter_via` keys and summary consistency with `chapter_via.claims` | `INCONSISTENT_DEDUCTION`, `UNKNOWN_KEY` |
| `R-RI-11` | `credits` non-negative money (or `null` when `credits` status `UNKNOWN`) | `BAD_MONEY`, `UNKNOWN_VALUE_WITH_CONFIRMED_STATUS` |
| `R-RI-12` | `filing` context checks (`ORIGINAL` cannot have `filing_date > due_date`; `BELATED` triggers R16 warning) | `INCONSISTENT_FILING_DATE`, `BAD_DATE`; warning `BELATED_REGIME_CHOICE_NEEDS_CA` |
| `R-RI-13` | All `19` screening booleans required; active scope flags warn consumers | warnings `SCREENING_SCOPE_FLAG_SET`, `RNOR_OUTSIDE_STARTER_SCOPE`, `NON_RESIDENT_OUTSIDE_STARTER_SCOPE` |
| `R-RI-14` | Strict JSON parsing limits (`<= 1 MiB`, depth `<= 64`, duplicate keys, `NaN`/`Infinity`, non-UTF-8, cycles) | `PackInputError` (`INVALID_JSON`, `DUPLICATE_KEY`, `INPUT_TOO_LARGE`, `INPUT_TOO_DEEP`, `INVALID_ENCODING`, `NOT_AN_OBJECT`) |

## 4. Python Interface

- `validate(doc: Any) -> list[dict]` — returns deterministic sorted findings `{code, severity, field, rule_id, message}` (`ERROR` or `WARNING`); never mutates `doc`.
- `validate_json(raw: str | bytes) -> list[dict]` — parses strictly (`1 MiB`, depth `64`, no duplicate keys/non-finite/non-UTF-8), raising `PackInputError` on malformed transport frames, else delegating to `validate`.
- `compute(doc: Any) -> dict` — returns standard Section `R10` envelope (`status = "CALCULATED_UNAPPROVED"` cleanly; `results.valid = (error_count == 0)`, `results.derived = {period_end, expected_age_category, total_gross_salary, any_screening_blocked}`, zero tax numbers computed here). Raises `PackInputError` on non-object or cyclic Python object.
- `from_golden_case(case: Mapping[str, Any]) -> dict` — converts any `taxdesk/golden_cases_v0.json` entry deterministically into a valid `RETURN_INPUT_V1` document without mutating `case`.

## 5. Out of Scope

Computing income heads, exemptions, deductions, set-off, or tax liability; storing PII; claiming CA approval.
