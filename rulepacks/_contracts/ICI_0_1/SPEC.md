# ICI 0.1 - Income Components Interface (SPEC)

Pack `ICI_0_1` - kind SPEC - owner DEV-04 - version 0.1.0 - frozen 2026-12-08 (IST) - status `DRAFT_UNAPPROVED`.
Nothing in this folder is approved or verified by anyone. Legal parameters that come from memory are marked `NEEDS_VERIFICATION` and listed in `OPEN_QUESTIONS.md`.

## 1. Purpose

Every income pack ends in one place: the liability calculation. ICI is the plain JSON document that carries the *amounts* from the packs that compute income heads and deductions to `LIABILITY_FY2526`. A producing pack outputs amounts and bucket names, never the tax on them (STANDARDS section 5). This file freezes the shape, the meaning of every field and the validation rules. `ici.schema.json` is the hand-written structural definition, `reference_model.py` is the validator, `examples/` and `scenarios.json` are the executable examples.

## 2. Two document kinds

A document is exactly one of:

* **SINGLE** - one taxpayer under one regime (the skeleton in STANDARDS section 5). Top-level keys: `ici_version, period, taxpayer, regime, heads, set_off, deductions, exempt_income_for_rate, credits`.
* **DUAL** - the same taxpayer under both regimes; this is the input of `LIABILITY_FY2526`. Top-level keys: `ici_version, period, taxpayer, by_regime, credits`. `by_regime` has exactly `NEW` and `OLD`; each holds `heads, set_off, deductions, exempt_income_for_rate`. Period, taxpayer and credits are shared because they do not depend on the regime (R-ICI-12).

Having both `regime` and `by_regime` is an error (R-ICI-02). Unknown keys are errors everywhere (R-ICI-03).

## 3. Conventions

* **Money** is a JSON *string* of rupees with exactly two decimals: `"125000.00"`. No number type, no exponent, no thousands separator, no plus sign, no `"-0.00"`, at most 15 integer digits (R-ICI-04). A JSON number or boolean is rejected.
* **Sign policy** (R-ICI-05): only `heads.house_property.net`, `heads.business_profession.net` and `heads.business_profession.speculative_net` may be negative (a loss). Everything else is non-negative.
* **Dates** are `YYYY-MM-DD`. Periods are `YYYY-YY` with a consecutive second part (`2025-26`).
* Keys are `lower_snake_case`; enum values and bucket names are `UPPER_SNAKE`. Synthetic identities only; ICI carries no PAN, name or e-mail at all.

## 4. Field meaning frozen in 0.1

| Field | Meaning |
|---|---|
| `ici_version` | Must be `"0.1"` (R-ICI-01). |
| `period` | `{act, income_fy, assessment_year, tax_year}`. `ITA_1961`: `income_fy` and `assessment_year` set (AY starts one year after FY) and `tax_year` null. `ITA_2025`: `tax_year` set and the other two null. Sprint 1 packs build only `ITA_1961` FY 2025-26 (R-ICI-06). |
| `taxpayer.type` | `INDIVIDUAL` only in 0.1. |
| `taxpayer.residency` | `ROR`, `RNOR`, `NON_RESIDENT`. A consumer that does not support a value returns `SCOPE_BLOCKED`. |
| `taxpayer.dob` | Date of birth. Must not be after the last day of the period. |
| `taxpayer.age_category` | `BELOW_60`, `SENIOR`, `SUPER_SENIOR`. Must equal the category derived from `dob` and the last day of the period: a person attains an age on the day *preceding* the birthday, and the category is whatever the person has attained by the last day of the period (R-ICI-07; parameters in `ici.schema.json`, status NEEDS_VERIFICATION). The category is by age only; whether the senior exemption applies to a non-resident is the consumer's business. |
| `heads.salary.net` | Income chargeable under salaries after standard deduction and salary exemptions. Non-negative. |
| `heads.house_property.net` | Net income from house property; negative is a loss. |
| `heads.business_profession.net` / `.speculative_net` | Net business income and net speculative income; negative is a loss. |
| `heads.capital_gains.normal_rate` | Capital gains taxed at slab rates. Non-negative, after intra-head set-off. |
| `heads.capital_gains.special[]` | `{bucket, amount}` for gains taxed at special rates; buckets `STCG_111A, LTCG_112A, LTCG_112_NO_INDEX, LTCG_112_INDEXED_OPTION, VDA_115BBH`; each bucket at most once; amounts non-negative (R-ICI-08). Gains already reduced by any exemption that the section itself computes (for example the 112A exemption) are given *after* that exemption. |
| `heads.other_sources.normal_rate` / `.special[]` | Other sources at slab rates and at special rates; bucket `WINNINGS_115BB`. |
| `set_off.applied` / `.carry_forward_out` | Audit record of the set-off the producer already applied and of losses carried forward: maps `UPPER_SNAKE name -> non-negative money`. The vocabulary of names is not frozen in 0.1. |
| `deductions.chapter_via_allowed` | The Chapter VI-A total that the liability pack subtracts from gross total income, after the producer's caps and limits. |
| `deductions.by_section` | Per-section allowed amounts, keys like `80C`, `80CCD_1B`, `80TTB` (pattern `^80[0-9A-Z]*(_[0-9A-Z]+)*$`). `chapter_via_allowed` may not exceed their sum (R-ICI-10). |
| `exempt_income_for_rate.agricultural` | Net agricultural income that is exempt but counted for the rate (partial integration). Non-negative. |
| `credits` | `tds, tcs, advance_tax, self_assessment_tax`, non-negative. Used by `COMPLIANCE_FY2526`, ignored by `LIABILITY_FY2526`. |

**Set-off semantics (R-ICI-09).** A negative signed head means inter-head set-off has *not* been applied. Such a document is valid (warning `SET_OFF_PENDING`) but a consumer that has no set-off logic must return `SCOPE_BLOCKED` with reason `SET_OFF_REQUIRED` - it must never guess. A document with a negative head *and* a non-empty `set_off.applied` is ambiguous and is an error (`SET_OFF_AMBIGUOUS`). Who performs set-off is open question 1.

## 5. Rules

| Rule | Statement | Error codes |
|---|---|---|
| R-ICI-01 | `ici_version` equals the contract version. | `BAD_VERSION` |
| R-ICI-02 | Exactly one of `regime` or `by_regime`; `regime` is `NEW` or `OLD`. | `REGIME_CONFLICT`, `BAD_ENUM`, `MISSING_KEY` |
| R-ICI-03 | Every object has exactly its defined keys and the right JSON type. | `MISSING_KEY`, `UNKNOWN_KEY`, `WRONG_TYPE`, `NOT_AN_OBJECT` |
| R-ICI-04 | Money format. | `BAD_MONEY` |
| R-ICI-05 | Sign policy. | `NEGATIVE_NOT_ALLOWED` |
| R-ICI-06 | Period shape and consistency per Act. | `BAD_PERIOD`, `BAD_ENUM` |
| R-ICI-07 | Taxpayer fields, dob, age category derivation. | `BAD_DATE`, `DOB_AFTER_PERIOD_END`, `AGE_CATEGORY_MISMATCH`, `BAD_ENUM`; warning `DOB_IMPLAUSIBLE` |
| R-ICI-08 | Buckets belong to their head and are not repeated. | `BAD_BUCKET`, `DUPLICATE_BUCKET` |
| R-ICI-09 | Set-off record and negative heads. | `SET_OFF_AMBIGUOUS`, `BAD_KEY_NAME`; warning `SET_OFF_PENDING` |
| R-ICI-10 | Deductions: total versus sections, key names, new-regime guard. | `CHAPTER_VIA_EXCEEDS_SECTIONS`, `BAD_KEY_NAME`; warnings `CHAPTER_VIA_BELOW_SECTIONS`, `NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST` |
| R-ICI-11 | `exempt_income_for_rate` and `credits` are non-negative money. | `BAD_MONEY`, `NEGATIVE_NOT_ALLOWED` |
| R-ICI-12 | A dual document has `by_regime` with exactly `NEW` and `OLD`, each with the four blocks. | `MISSING_KEY`, `UNKNOWN_KEY`, `WRONG_TYPE` |

`NEW_REGIME_SECTION_NOT_IN_ALLOWED_LIST` is a warning only: a non-zero amount under the new regime for a Chapter VI-A section outside the allowed list. It never changes a number.

## 6. Findings and the envelope

`validate(doc)` returns a list of findings `{code, severity, field, rule_id, message}` sorted by `(field, code, severity, message)`; `severity` is `ERROR` or `WARNING`; `field` is a dotted path with list indexes in brackets, for example `heads.capital_gains.special[0].amount`. A document is valid when it has no `ERROR`.

`compute(doc)` returns the standard envelope (STANDARDS section 4): `status` is `CALCULATED_UNAPPROVED`; `results` holds `valid`, `document_kind`, `error_count`, `warning_count`, `errors`, and `derived.period_end` / `derived.expected_age_category`; `workings` lists the checks; `warnings` lists the warning findings; `scope_blocked` is null. A non-object raises `PackInputError` (a `ValueError` carrying `code` and `field`).

## 7. Obligations

* **Producers** write amounts as strings, give every key, never output tax, and keep gains after any exemption computed inside their own section. Zero is written `"0.00"`; an absent value is never zero.
* **Consumers** run `validate` first, reject anything with an `ERROR`, and return `SCOPE_BLOCKED` (never a guess) for a residency, taxpayer type, Act or set-off situation they do not support.
* **Nobody** writes anything into an ICI document that claims approval, verification or filing readiness; ICI has no such field.

## 8. Change policy

Version 0.1.0 is frozen. A change of meaning, a new bucket, a new key or a new enum value is requested through QUESTIONS to the Team Lead, recorded as an ADR, and released as 0.2 with a `CHANGELOG.md` entry; 0.1 documents stay valid for 0.1 consumers. Typographical fixes may be released as 0.1.1 files without changing meaning.

## 9. Out of scope

Computing any income head, deduction or tax; inter-head set-off arithmetic; taxpayers other than `INDIVIDUAL`; HUF, firms and companies; any statement that a number is legally right.
