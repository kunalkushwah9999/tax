# SPEC - DEDVIA_FY2526 0.2.0 (Chapter VI-A deductions), milestone M2

Status: **DRAFT_UNAPPROVED**. Every claim flag (`approved`, `filing_ready`, `ca_reviewed`, `production_ready`,
`independent_ca_approved`, `performance_measured`) is `false` in `pack.json` and in every result. Not CA reviewed.
Honest wording: this pack computes a *draft* figure with its reasons; it is not "100% accurate" and not "CA-approved".

## 1. Scope

* Resident individual, financial year 2025-26 / assessment year 2026-27, assessed under the **Income-tax Act 1961**.
  Every section also carries its **Income-tax Act 2025** reference (in force from 1 April 2026) for the 2027 season.
* Both regimes (`OLD`, `NEW`); a document is `SINGLE` (one regime) or `DUAL` (`by_regime.NEW` and `by_regime.OLD`).
* Sections modelled: 80C, 80CCC, 80CCD(1), 80CCD(1B), 80CCD(2), 80D (self-family, parents), 80DD, 80DDB, 80E, **80EEB** (electric vehicle loan interest, M2), 80G,
  80GG, 80GGC, 80TTA, 80TTB, 80U, the 80CCE combined cap and the 80A(2) overall limit.
* **SCOPE_BLOCKED, never silently ignored**: HUF and non-residents, 80CCH(2), 80JJAA, 80EE, 80EEA, 80GGA, 80QQB,
  80RRB and any other Chapter VI-A section (`OTHER_CHAPTER_VIA`) claimed with an amount above zero in a regime that allows it;
  unknown capital-gain buckets or special-rate items; negative heads (`SET_OFF_REQUIRED`); other ICI versions or years; missing parameters (`MISSING_PARAMETER`).
* Pipeline (ADR-012): head packs -> SETOFF -> **DEDVIA** -> LIABILITY. DEDVIA nets nothing between heads, has no
  loss or brought-forward logic (current year only) and computes no tax. It refuses negative heads like LIABILITY does.
* Consistency with the frozen ICI rule (invalid example I16): `chapter_via_allowed` is at most the sum of the section
  amounts after per-section caps. Here `chapter_via_allowed = min(sum_after_section_caps, deduction_base)`.

## 2. Envelope

Exactly these keys, in this order: `pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`.

* `status`: `CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED`. With `SCOPE_BLOCKED`: `results` is `null`, `warnings` is `[]`,
  `scope_blocked` lists `{code, path, message}` (sorted, at most `PP_MAX_REPORTED_ERRORS`). No partial figures leave the pack.
* `results.document_type`, `results.claim_flags` (all false), `results.by_regime.<R>` (see section 5). For a `SINGLE`
  document `results.chapter_via_allowed` mirrors the one regime. For `DUAL` there is no top-level total.
* `workings.parameter_period`, `workings.by_regime.<R>` = `readings_used`, `alternatives`, `alternative_total`,
  `evaluation_order`, `combined_cap_80CCE`, `special_rate_buckets_excluded`. For `SINGLE`, `workings.alternative_total` mirrors it.
* `warnings[]` = `{code, severity INFO|WARN, regime|null, section|null, message, ...}`.

## 3. Input

Input is an ICI 0.1.0 document (dict, or str / bytes holding JSON, parsed strictly) plus the DEDVIA-owned block
`chapter_via`. **The ICI_0_1 SPEC.md was not readable when this was written; every path marked `*` is ASSUMED** and
lives in `Engine._body_fields` / `Engine.validate` only. `DEDVIA_ICI_MAPPING.md` (slice S3) will freeze them.
Names taken from the founder brief are not starred.

| Meaning | Path | Notes |
|---|---|---|
| version | `ici_version`* | must be `"0.1.0"`, else `ICI_VERSION_UNSUPPORTED` |
| period | `assessment_year`* | must be `"2026-27"`, else `PERIOD_MISMATCH` |
| type | `document_type` | `SINGLE` or `DUAL` |
| regime (SINGLE) | `regime`* | `OLD` / `NEW`; `by_regime` must be absent |
| bodies (DUAL) | `by_regime.NEW`, `by_regime.OLD` | both required; `regime` must be absent |
| age | `taxpayer.age_category`* | `BELOW_60` / `SENIOR` / `SUPER_SENIOR` (age attained on the preceding day) |
| residency, kind | `taxpayer.residency`*, `taxpayer.kind`* | optional; if present must be `RESIDENT` / `INDIVIDUAL`; absent = assumed, with an INFO note |
| salary | `salary.net`* | unsigned money |
| house property | `house_property.net` | signed; negative = `SET_OFF_REQUIRED` |
| business | `business_profession.net`, `business_profession.speculative_net` | signed; negative = `SET_OFF_REQUIRED` |
| capital gains | `capital_gains.{STCG_111A, LTCG_112A, LTCG_112_NO_INDEX, LTCG_112_INDEXED_OPTION, VDA_115BBH}` | all five required; any other key = `ICI_UNKNOWN_CAPITAL_GAIN_BUCKET` |
| other sources | `other_sources.ordinary`*, `other_sources.special.WINNINGS_115BB` | any other special key = `ICI_UNKNOWN_SPECIAL_RATE_ITEM` |
| claims | `chapter_via.claims` | strict (unknown keys blocked), may be `{}` |
| context | `chapter_via.context` | `salary_basic_da` (money), `employer_type` (`CENTRAL_STATE_GOVT` / `OTHER`) |

For `SINGLE` the head keys are at the top level; for `DUAL` they sit under `by_regime.<R>`. Other top-level keys are ignored.
Missing categories never become zero: all heads must be present with explicit `"0.00"`.

**Money** = string, optional leading `-`, no leading zeros, exactly two decimals (`PP_MONEY_PLACES`), at most
`PP_MAX_MONEY_INT_DIGITS` integer digits, ASCII digits only. `-0.00`, `+1.00`, `1e5`, `1500`, ` 1.00`, `1.00\n`, JSON numbers: rejected.
JSON text is rejected on duplicate keys, `NaN` / `Infinity`, any fraction / exponent number, nesting deep enough to raise
`RecursionError`, size over `PP_MAX_INPUT_BYTES`, bad UTF-8 / BOM. Every rejection is a coded `scope_blocked` entry; the
pack never raises (an unexpected exception becomes `INTERNAL_ERROR` with no figures). The input is never modified.

**Claims** (`proof` is `HAVE` / `MISSING` / `UNKNOWN`, default `UNKNOWN`; `R` = required, `o` = optional, money defaults `0.00`):

| Key | Fields |
|---|---|
| `80C` | `items` R list of `{type R, amount R}` (types in `pack.json:item_types`), `proof` |
| `80CCC`, `80CCD_1B`, `80CCD_2` | `amount` R, `proof` |
| `80CCD_1` | `amount` R, `basis` R (`EMPLOYEE` / `SELF_EMPLOYED`), `proof` |
| `80D` | `self_family`, `parents` (each o): `premium`, `premium_cash`, `preventive_checkup`, `medical_expenditure` (o), `spouse_senior` / `any_parent_senior` R (true only for a **resident** senior citizen), `proof` |
| `80DD` | `disability` R (`NORMAL` 40-79%, `SEVERE` 80%+), `certificate_held`, `dependant_claims_80U`, `expenditure_incurred` R, `proof` |
| `80DDB` | `expenditure` R, `reimbursement` o, `patient_senior`, `specified_disease`, `prescription_held` R, `proof` |
| `80E` | `interest_paid` R, `deduction_year_index` R (1 = first assessment year of repayment), `lender_eligible`, `higher_education` R, `proof` |
| `80EEB` | `interest_paid` R, `loan_sanction_date` R (`YYYY-MM-DD`, checked by `INPUT_DATE_FORMAT`), `lender_eligible` R, `electric_vehicle` R, `proof` |
| `80G` | `donations` R list of `{cls R (NO_LIMIT_100, NO_LIMIT_50, LIMIT_100, LIMIT_50), amount R, mode R (CASH / NON_CASH), donee_pan o, transaction_ref o, ifsc o, proof}` |
| `80GG` | `rent_paid`, `months_rented` (1..12), `hra_received`, `owns_residence_at_place`, `other_house_self_occupied`, `form_10ba_filed` R, `proof` |
| `80GGC` | `contributions` R list of `{amount R, mode R, party_name o, party_pan o, transaction_ref o, ifsc o, proof}` |
| `80TTA`, `80TTB` | `interest_income` R, `proof` |
| `80U` | `disability` R, `certificate_held` R, `proof` |
| unsupported ids | `amount` R, `description` o, `proof` - blocked when above zero in a regime that allows the section |

Donee PAN, party name / PAN, transaction reference and IFSC are checked for presence and format only, are never echoed in
the output, and a missing one never changes an amount (it is reported in `missing_details` and as `DONATION_DETAILS_MISSING`).

## 4. Computation (per regime; every number is a parameter in `pack.json`)

1. **Gross total income** `GTI` = salary + house property + business + speculative + other-sources ordinary + the five
   capital-gain buckets + winnings. **Special-rate income** `S` = the buckets in `legal_lists.SPECIAL_RATE_BUCKETS_EXCLUDED`
   (STCG 111A, LTCG 112A, 112 without indexation, 112 indexed option, winnings 115BB) plus `VDA_115BBH` unless reading `RD-01 = VDA_IN_BASE`.
   **Deduction base** `B = max(0, GTI - S)` (80A(2) and the special-rate provisos; text NEEDS_VERIFICATION).
2. **Regime gate**: a claim on a section not in `regimes.<R>.allowed_sections` is `allowed 0.00` with `REGIME_NOT_ALLOWED`
   and a `REGIME_CLAIMS_NOT_ALLOWED` warning. The new regime keeps only 80CCD(2) among modelled sections.
3. **Line handlers**, each recording **cap steps** `{code, limit, rate, before, after}` (a step is written only when it reduces the amount; the
   first `before` equals `claimed`, each `before` equals the previous `after`, the last `after` equals `allowed`):
   * 80C: sum of items, cap `L_80C_CAP`. 80CCC: cap `L_80CCC_CAP`.
   * 80CCD(1): `EMPLOYEE` -> `L_80CCD1_EMPLOYEE_RATE x salary_basic_da`; `SELF_EMPLOYED` -> `L_80CCD1_SELF_EMPLOYED_RATE x GTI` (or `x B` under `RD-05 = DEDUCTION_BASE`).
   * 80CCE: 80C, 80CCC, 80CCD(1) in that order share `L_80CCE_COMBINED_CAP`; each step's `limit` is what was left. The total is order independent; the split between the three lines is a presentation convention.
   * 80CCD(1B): cap `L_80CCD1B_CAP`. 80CCD(2): `rate x salary_basic_da`, rate from `regimes.<R>.rate_80CCD2[employer_type]`.
   * 80D: premium paid in cash is refused; medical expenditure only if the bucket is senior; preventive check-up shared under `L_80D_PREVENTIVE_AGGREGATE` across both buckets (allocation `RD-04`); bucket limit `L_80D_<SELF_FAMILY|PARENTS>_<BASE|SENIOR>`. Self-family is senior when `age_category != BELOW_60` or the spouse is senior; parents are senior when the flag is true.
   * 80DD / 80U: flat `L_80DD_*` / `L_80U_*` (the claimed amount is that flat amount), zero without certificate (80DD also: dependant claims 80U, no expenditure).
   * 80DDB: expenditure minus reimbursement (not below zero), capped by `L_80DDB_*`; needs a specified disease and a prescription.
   * 80E: whole interest when the lender is eligible, the loan is for higher education and `deduction_year_index <= L_80E_MAX_ASSESSMENT_YEARS`.
   * 80EEB: Old regime only; requires `electric_vehicle = true`, `lender_eligible = true`, and `loan_sanction_date` between `L_80EEB_SANCTION_START_YYYYMMDD` (`20190401`) and `L_80EEB_SANCTION_END_YYYYMMDD` (`20230331`); capped at `L_80EEB_CAP` (`150000.00`).
   * Section 8 adapters: `from_return_input(return_input, pack=None)` maps frozen `RETURN_INPUT_V1` (including `employer_type: "PRIVATE"` -> `"OTHER"` and CBDT Circular 28/2016 DOB -> `age_category`) and frozen `ICI_0_1` (`ici_version: "0.1"`) into internal input; `to_ici_part(result, template_ici=None)` returns frozen `ICI_0_1` `deductions` (merging `80D_SELF_FAMILY` + `80D_PARENTS` into `80D`). Needed fields on `RETURN_INPUT_V1`: structured `80EEB`, `80E`, `80G`, `80GG`, `80DD`, `80DDB`, `80U`, `80GGC`, `80CCD(1)` claims remain carried in `deductions.chapter_via.claims` until `RETURN_INPUT_V1` promotes them to first-class top-level fields (never editing the frozen contract).
   * 80GGC: non-cash contributions in full; cash above `L_80GGC_CASH_LIMIT` refused.
   * 80TTA / 80TTB: `min(interest, cap)`, only for the age categories in `legal_lists.AGE_RULES`.
4. **80GG and 80G** are circular (each reduces the other's base): `RD-02` picks the order. 80GG: least of
   `L_80GG_MONTHLY_CAP x months`, `L_80GG_RATE_OF_ADJ_INCOME x ati`, `rent - L_80GG_RENT_LESS_RATE x ati` with
   `ati = max(0, B - other deductions [- 80G])`; refused without the four conditions. 80G: cash above `L_80G_CASH_LIMIT`
   is not eligible; unlimited classes in full; limited classes share `L_80G_QUALIFYING_RATE x agti`
   (`agti = max(0, B - other deductions [- 80GG])`, allocation `RD-03`); then 100% / 50% of what is eligible.
5. **Overall limit**: `chapter_via_allowed = min(sum of line allowed, B)`; `overall_limit_reduction` is the difference and is
   not allocated to lines (the law is silent); `OVERALL_LIMIT_BINDING` is raised when it is above zero.
6. **Claimed / allowed / supportable**: `claimed` is what was typed (for flat sections the flat amount of the chosen level),
   `allowed` is what the law permits for that claim as typed, `supportable` is `allowed` recomputed with only the claims whose
   `proof` is `HAVE` (`UNKNOWN` counts as not yet supportable). Totals: `supportable_chapter_via <= chapter_via_allowed`.
   Because the three 80CCE lines share one cap in listing order, a line's `supportable` can exceed its `allowed` (vector DV-CCE-05); totals stay consistent.
7. **ADR-011**: for each reading `RD-01..RD-05` the whole regime is recomputed with the other value; when `chapter_via_allowed`
   differs, a warning (`ORDER_DEPENDENT`, `SPECIAL_RATE_BASE_READING` or `SELF_EMPLOYED_BASE_READING`) and an entry in
   `workings.by_regime.<R>.alternatives` are emitted; `alternative_total` is the one with the largest difference. Numbers and the question for the CA: `OPEN_QUESTIONS.md`.
8. **Rounding**: every derived limit and percentage amount is quantised with `PP_ROUNDING_MODE` (default `ROUND_DOWN`: never more than the exact legal limit) to `PP_MONEY_PLACES`. Section 288A / 288B rounding is LIABILITY's job.

## 5. Output fields

`results.by_regime.<R>`: `regime`, `gross_total_income`, `special_rate_income_excluded`, `deduction_base`, `lines[]`,
`claimed_total`, `sum_after_section_caps`, `overall_limit_reduction`, `chapter_via_allowed`,
`supportable_sum_after_section_caps`, `supportable_overall_limit_reduction`, `supportable_chapter_via`.

Each line (fixed order: 80C, 80CCC, 80CCD_1, 80CCD_1B, 80CCD_2, 80D_SELF_FAMILY, 80D_PARENTS, 80DD, 80DDB, 80E, 80GGC, 80TTA, 80TTB, 80U, 80GG, 80G, 80EEB;
then a line for an unsupported section the regime refuses): `id`, `label`, `claimed`, `allowed`, `supportable`,
`line_status` (`NOT_CLAIMED` / `ALLOWED` / `CAPPED` / `NOT_ALLOWED`), `cap_applied`, `cap_reason`, `cap_reason_text`,
`cap_steps[]`, `proof_status` (`HAVE` / `MISSING` / `UNKNOWN` / `NOT_APPLICABLE`), `proof_hint` (which document), `missing_details`, `citation_ids`, `workings`.
`cap_reason` / `cap_applied` are the last step's code and limit (`cap_applied` is `null` for a step that has no limit).

## 6. Parameters

All legal parameters are per period (FY2025-26) and carry citations under both Acts and a reading level; PRODUCT_POLICY
parameters are ours and carry no citation. Readings are ADR-011 defaults. **No primary text was opened**: levels are
`EXCERPT` (statute text seen on the Income Tax Department site), `SECONDARY_SOURCE`, or `NEEDS_VERIFICATION`.

| Id | Value | Unit | Citations | Reading level |
|---|---|---|---|---|
| `L_80C_CAP` | 150000.00 | INR | CIT_80C | SECONDARY_SOURCE |
| `L_80CCC_CAP` | 150000.00 | INR | CIT_80CCC | SECONDARY_SOURCE |
| `L_80CCE_COMBINED_CAP` | 150000.00 | INR | CIT_80CCE | SECONDARY_SOURCE |
| `L_80CCD1_EMPLOYEE_RATE` | 0.10 | share of salary (basic + DA) | CIT_80CCD1 | SECONDARY_SOURCE |
| `L_80CCD1_SELF_EMPLOYED_RATE` | 0.20 | share of gross total income | CIT_80CCD1 | SECONDARY_SOURCE |
| `L_80CCD1B_CAP` | 50000.00 | INR | CIT_80CCD1B | SECONDARY_SOURCE |
| `L_80CCD2_RATE_OLD_OTHER` | 0.10 | share of salary (basic + DA) | CIT_80CCD2 | SECONDARY_SOURCE |
| `L_80CCD2_RATE_OLD_GOVT` | 0.14 | share of salary (basic + DA) | CIT_80CCD2 | SECONDARY_SOURCE |
| `L_80CCD2_RATE_NEW_ALL` | 0.14 | share of salary (basic + DA) | CIT_80CCD2, CIT_REGIME_NEW | SECONDARY_SOURCE |
| `L_80D_SELF_FAMILY_BASE` | 25000.00 | INR | CIT_80D | EXCERPT |
| `L_80D_SELF_FAMILY_SENIOR` | 50000.00 | INR | CIT_80D | SECONDARY_SOURCE |
| `L_80D_PARENTS_BASE` | 25000.00 | INR | CIT_80D | EXCERPT |
| `L_80D_PARENTS_SENIOR` | 50000.00 | INR | CIT_80D | SECONDARY_SOURCE |
| `L_80D_PREVENTIVE_AGGREGATE` | 5000.00 | INR | CIT_80D | EXCERPT |
| `L_80DD_NORMAL` | 75000.00 | INR flat | CIT_80DD | SECONDARY_SOURCE |
| `L_80DD_SEVERE` | 125000.00 | INR flat | CIT_80DD | SECONDARY_SOURCE |
| `L_80DDB_BELOW_SENIOR` | 40000.00 | INR | CIT_80DDB | SECONDARY_SOURCE |
| `L_80DDB_SENIOR` | 100000.00 | INR | CIT_80DDB | SECONDARY_SOURCE |
| `L_80U_NORMAL` | 75000.00 | INR flat | CIT_80U | SECONDARY_SOURCE |
| `L_80U_SEVERE` | 125000.00 | INR flat | CIT_80U | SECONDARY_SOURCE |
| `L_80E_MAX_ASSESSMENT_YEARS` | 8 | assessment years incl. the first | CIT_80E | SECONDARY_SOURCE |
| `L_80EEB_CAP` | 150000.00 | INR | CIT_80EEB | OFFICIAL_SUMMARY_READ |
| `L_80EEB_SANCTION_START_YYYYMMDD` | 20190401 | inclusive lower bound | CIT_80EEB | OFFICIAL_SUMMARY_READ |
| `L_80EEB_SANCTION_END_YYYYMMDD` | 20230331 | inclusive upper bound | CIT_80EEB | OFFICIAL_SUMMARY_READ |
| `L_80G_QUALIFYING_RATE` | 0.10 | share of adjusted gross total income | CIT_80G | EXCERPT |
| `L_80G_CASH_LIMIT` | 2000.00 | INR; cash above this is not eligible | CIT_80G | SECONDARY_SOURCE |
| `L_80G_RATE_FULL` | 1.00 | share of eligible donation | CIT_80G | SECONDARY_SOURCE |
| `L_80G_RATE_HALF` | 0.50 | share of eligible donation | CIT_80G | SECONDARY_SOURCE |
| `L_80GGC_CASH_LIMIT` | 0.00 | INR; cash above this is not eligible | CIT_80GGC | SECONDARY_SOURCE |
| `L_80GG_MONTHLY_CAP` | 5000.00 | INR per month of rent | CIT_80GG | SECONDARY_SOURCE |
| `L_80GG_RATE_OF_ADJ_INCOME` | 0.25 | share of adjusted total income | CIT_80GG | SECONDARY_SOURCE |
| `L_80GG_RENT_LESS_RATE` | 0.10 | share of adjusted total income deducted from rent | CIT_80GG | SECONDARY_SOURCE |
| `L_80GG_MAX_MONTHS` | 12 | months in the previous year | CIT_80GG | SECONDARY_SOURCE |
| `L_80TTA_CAP` | 10000.00 | INR | CIT_80TTA | SECONDARY_SOURCE |
| `L_80TTB_CAP` | 50000.00 | INR | CIT_80TTB | SECONDARY_SOURCE |

Readings (ADR-011):

| Id | Name | Default | Alternative | Warning | Reading level |
|---|---|---|---|---|---|
| `RD-01` | VDA_IN_DEDUCTION_BASE | VDA_EXCLUDED | VDA_IN_BASE | SPECIAL_RATE_BASE_READING | NEEDS_VERIFICATION |
| `RD-02` | ORDER_80G_80GG | 80GG_FIRST | 80G_FIRST | ORDER_DEPENDENT | NEEDS_VERIFICATION |
| `RD-03` | ALLOCATION_80G_QUALIFYING_LIMIT | HUNDRED_FIRST | FIFTY_FIRST | ORDER_DEPENDENT | NEEDS_VERIFICATION |
| `RD-04` | ALLOCATION_80D_PREVENTIVE_AGGREGATE | OPTIMAL | SELF_FAMILY_FIRST | ORDER_DEPENDENT | NEEDS_VERIFICATION |
| `RD-05` | BASE_80CCD1_NOT_EMPLOYEE | GTI | DEDUCTION_BASE | SELF_EMPLOYED_BASE_READING | NEEDS_VERIFICATION |

Product policy (ours, not law):

| Id | Value |
|---|---|
| `PP_ROUNDING_MODE` | ROUND_DOWN |
| `PP_MONEY_PLACES` | 2 |
| `PP_DECIMAL_PRECISION` | 60 |
| `PP_MAX_INPUT_BYTES` | 1048576 |
| `PP_MAX_MONEY_INT_DIGITS` | 16 |
| `PP_MAX_LIST_ITEMS` | 200 |
| `PP_MAX_STRING_LENGTH` | 64 |
| `PP_MAX_SMALL_INT` | 100 |
| `PP_MAX_REPORTED_ERRORS` | 25 |
| `PP_MONTH_FEB` | "02" |
| `PP_FEB_NORMAL_DAYS` | 28 |
| `PP_LEAP_MOD_4` | 4 |
| `PP_LEAP_MOD_100` | 100 |
| `PP_LEAP_MOD_400` | 400 |
| `PP_FY_END_YEAR` | 2026 |
| `PP_FY_CUTOFF_MONTH_DAY` | "04-01" |
| `PP_AGE_SENIOR` | 60 |
| `PP_AGE_SUPER_SENIOR` | 80 |

Other legal tables: `legal_lists.SPECIAL_RATE_BUCKETS_EXCLUDED`, `legal_lists.AGE_RULES`, `legal_lists.MONTH_MAX_DAYS`, `regimes.<R>.allowed_sections`, `regimes.<R>.rate_80CCD2`.

## 7. Vocabulary

Cap-step / reason codes (`cap_reason`, `cap_steps[].code`):

| Code | Meaning |
|---|---|
| `REGIME_NOT_ALLOWED` | Not allowed in this tax regime. |
| `SECTION_CAP_80C` | Section 80C is capped at its limit. |
| `SECTION_CAP_80CCC` | Section 80CCC is capped at its limit. |
| `RATE_OF_SALARY_80CCD1` | Own NPS contribution is limited to a share of salary (basic + DA). |
| `RATE_OF_GTI_80CCD1` | For a person who is not an employee the limit is a share of gross total income. |
| `COMBINED_CAP_80CCE` | 80C + 80CCC + 80CCD(1) together are capped; this is what was left of the combined limit. |
| `SECTION_CAP_80CCD1B` | The additional NPS deduction is capped. |
| `RATE_OF_SALARY_80CCD2` | Employer NPS contribution is limited to a share of salary (basic + DA). |
| `CASH_PREMIUM_NOT_ALLOWED_80D` | Health-insurance premium paid in cash is not allowed. |
| `MEDICAL_EXPENDITURE_NEEDS_SENIOR_80D` | Medical expenditure without insurance is allowed only for a senior citizen. |
| `PREVENTIVE_AGGREGATE_CAP_80D` | Preventive health check-up is capped in aggregate for self, family and parents. |
| `BUCKET_CAP_80D_SELF_FAMILY` | 80D limit for self, spouse and dependent children (higher if a senior citizen). |
| `BUCKET_CAP_80D_PARENTS` | 80D limit for parents (higher if a parent is a senior citizen). |
| `NOT_ELIGIBLE_CERTIFICATE` | A disability certificate from the prescribed authority is required. |
| `NOT_ELIGIBLE_DEPENDANT_CLAIMS_80U` | 80DD is not allowed if the dependant claims 80U. |
| `NOT_ELIGIBLE_NO_EXPENDITURE` | 80DD needs expenditure on the dependant (or a qualifying deposit). |
| `NOT_ELIGIBLE_NOT_SPECIFIED_DISEASE` | 80DDB covers only specified diseases. |
| `NOT_ELIGIBLE_NO_PRESCRIPTION` | 80DDB needs a specialist's prescription. |
| `NET_OF_REIMBURSEMENT_80DDB` | Amounts reimbursed by an insurer or employer are deducted. |
| `CAP_80DDB` | 80DDB is capped (higher for a senior citizen). |
| `NOT_ELIGIBLE_LENDER` | 80E needs a loan from a bank, financial institution or approved charitable institution. |
| `NOT_ELIGIBLE_NOT_HIGHER_EDUCATION` | 80E needs a loan taken for higher education. |
| `WINDOW_EXPIRED_80E` | 80E interest is allowed only for the first eight assessment years. |
| `CASH_ABOVE_LIMIT_80G` | Cash donations above the limit are not allowed. |
| `QUALIFYING_LIMIT_80G` | Donations with a qualifying limit are capped at a share of adjusted gross total income. |
| `RATE_HALF_80G` | For 50% donations only half of the eligible amount is deductible. |
| `CASH_NOT_ALLOWED_80GGC` | Contributions to political parties must not be paid in cash. |
| `NOT_ELIGIBLE_HRA_RECEIVED` | 80GG is not allowed if you receive HRA. |
| `NOT_ELIGIBLE_OWNS_RESIDENCE` | 80GG is not allowed if you, your spouse or minor child own a residence at the place. |
| `NOT_ELIGIBLE_OTHER_HOUSE_SELF_OCCUPIED` | 80GG is not allowed if another house is treated as self-occupied. |
| `NOT_ELIGIBLE_FORM_10BA_MISSING` | 80GG needs a rent declaration (Form 10BA). |
| `CAP_80GG_MONTHLY` | 80GG monthly limit applied. |
| `CAP_80GG_RATE_OF_ADJ_INCOME` | 80GG limit of a share of adjusted total income applied. |
| `CAP_80GG_RENT_LESS_RATE` | 80GG limit (rent paid minus a share of adjusted total income) applied. |
| `NOT_ELIGIBLE_AGE_80TTA` | 80TTA is not for senior citizens (80TTB applies). |
| `NOT_ELIGIBLE_AGE_80TTB` | 80TTB is only for senior citizens. |
| `CAP_80TTA` | 80TTA is capped. |
| `CAP_80TTB` | 80TTB is capped. |
| `NOT_ELIGIBLE_NOT_ELECTRIC_VEHICLE_80EEB` | 80EEB covers only loans taken for an electric vehicle. |
| `NOT_ELIGIBLE_LENDER_80EEB` | 80EEB needs a loan from a bank or eligible NBFC / financial institution. |
| `SANCTION_OUTSIDE_WINDOW_80EEB` | 80EEB requires the loan to be sanctioned between 2019-04-01 and 2023-03-31. |
| `CAP_80EEB` | Section 80EEB is capped at its limit. |

Warning codes:

| Code | Severity | Meaning |
|---|---|---|
| `ORDER_DEPENDENT` | WARN | The law is silent on the order of two limits; the result depends on the reading used. See workings.alternatives and OPEN_QUESTIONS.md. |
| `SPECIAL_RATE_BASE_READING` | WARN | Whether deductions can be claimed against virtual-digital-asset income is not settled; default excludes it. |
| `SELF_EMPLOYED_BASE_READING` | WARN | The base for the 80CCD(1) limit of a person who is not an employee depends on the reading used. |
| `OVERALL_LIMIT_BINDING` | WARN | Total Chapter VI-A deductions cannot exceed income left after special-rate income; the total was reduced. |
| `REGIME_CLAIMS_NOT_ALLOWED` | WARN | Claims were entered for sections this regime does not allow. |
| `PROOF_MISSING` | WARN | You said the proof is missing; this line is not supportable yet. |
| `PROOF_UNKNOWN` | INFO | Proof status not recorded; this line is not counted as supportable. |
| `DONATION_DETAILS_MISSING` | WARN | Details the return form asks for are missing or malformed. |
| `NPS_SAME_RUPEE_CHECK` | INFO | 80CCD(1) and 80CCD(1B) are both claimed: the same rupee cannot be claimed under both. |
| `LIFE_INSURANCE_RULE_NOT_CHECKED` | INFO | The premium-to-sum-assured test for life insurance is not checked in M1. |
| `TUITION_FEES_RULE_NOT_CHECKED` | INFO | The two-children and tuition-only conditions for fees are not checked in M1. |
| `DONEE_ELIGIBILITY_NOT_CHECKED` | INFO | The donee's eligibility and donation class are taken as stated, not checked. |
| `MEDICAL_EXPENDITURE_INSURANCE_CHECK` | INFO | Medical expenditure is allowed only for a senior citizen who has no health insurance. |
| `RESIDENCY_ASSUMED_RESIDENT` | INFO | Residency not stated in the document; resident individual assumed (M1 scope). |
| `KIND_ASSUMED_INDIVIDUAL` | INFO | Taxpayer kind not stated in the document; individual assumed (M1 scope). |

Scope-blocked codes (`scope_blocked[].code`):

| Code | Meaning |
|---|---|
| `INPUT_TOO_LARGE` | Input is larger than the allowed size. |
| `INPUT_BAD_JSON` | Input is not valid JSON. |
| `INPUT_DUPLICATE_KEY` | A JSON object has a duplicate key. |
| `INPUT_NONFINITE_NUMBER` | NaN or Infinity is not allowed. |
| `INPUT_FLOAT_NOT_ALLOWED` | JSON numbers with a fraction or exponent are not allowed; money is a string. |
| `INPUT_TOO_DEEP` | Input is nested too deeply. |
| `INPUT_NOT_OBJECT` | Expected a JSON object. |
| `INPUT_TYPE` | Wrong type for this field. |
| `INPUT_ENUM` | Value is not one of the allowed values. |
| `INPUT_MISSING_FIELD` | A required field is missing. |
| `INPUT_UNKNOWN_FIELD` | Unknown field (never silently ignored). |
| `INPUT_CONFLICTING_FIELDS` | Fields that do not belong to this document type are present. |
| `INPUT_LIST_TOO_LONG` | Too many list entries. |
| `INPUT_INT_RANGE` | Integer is out of range. |
| `INPUT_DATE_FORMAT` | Date must be a real calendar date formatted as YYYY-MM-DD. |
| `INPUT_STRING_INVALID` | String is empty-looking, too long or has control characters. |
| `INPUT_MONEY_NOT_STRING` | Money must be a JSON string such as "1234.00". |
| `INPUT_MONEY_FORMAT` | Money must have exactly two decimals, no sign other than a leading minus, no leading zeros, no exponent, no spaces. |
| `INPUT_MONEY_NEGATIVE_ZERO` | Negative zero is not allowed. |
| `INPUT_MONEY_NEGATIVE` | Negative money is not allowed here. |
| `INPUT_MONEY_TOO_LARGE` | Money has too many digits. |
| `ICI_VERSION_UNSUPPORTED` | Only ICI 0.1.0 is supported. |
| `PERIOD_MISMATCH` | This pack handles assessment year 2026-27 only. |
| `ICI_UNKNOWN_CAPITAL_GAIN_BUCKET` | Unknown capital-gain bucket; it cannot be classified as ordinary or special-rate income. |
| `ICI_UNKNOWN_SPECIAL_RATE_ITEM` | Unknown special-rate item under other_sources.special. |
| `SET_OFF_REQUIRED` | A head is negative: run SETOFF before DEDVIA. |
| `SECTION_NOT_SUPPORTED_M1` | A claimed Chapter VI-A section is not modelled in milestone 1. |
| `NON_RESIDENT_UNSUPPORTED` | Only resident individuals are supported in M1. |
| `NON_INDIVIDUAL_UNSUPPORTED` | Only individuals (not HUF or firms) are supported in M1. |
| `MISSING_PARAMETER` | A required pack parameter or reading is missing (fail closed; F-DED-05). |
| `INTERNAL_ERROR` | Unexpected internal error; no figures are given. |

## 8. Not claimed

* Performance: **NOT_MEASURED** (targets such as 30 concurrent sessions or p95 <= 300 ms are targets, not claims).
* No Java port, no REST interface (this slice is a pure function; there is nothing to authenticate or rate-limit).
* Not checked in M1 (reported as INFO notes where they matter): life-insurance sum-assured test, tuition-fee conditions,
  donee eligibility and class, the same-rupee rule between 80CCD(1) and (1B), whether interest is really in income for 80TTA / 80TTB.

## 9. Running

`python3 -I test_pack.py` (all tests), `python3 -I check_mutations.py` (mutation check, a few minutes),
`python3 -I make_examples.py`, `python3 -I scenarios_src.py` (regenerates `scenarios.json`), `python3 -I make_manifest.py`.
