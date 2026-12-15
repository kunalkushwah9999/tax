# HPOS_FY2526 - house property and other sources, FY 2025-26 (DRAFT_UNAPPROVED)

Owner DEV-01, milestone M1, peer checker DEV-02. Kind RULES. Python 3.10+, standard library only.
Status: unapproved draft. No CA has reviewed it, it has not been compared with the official utility, and it must not be used for filing. All claims in pack.json are false.

## What it does
`compute(case)` in `reference_impl.py` returns the STANDARDS section 4 envelope for one resident individual, FY 2025-26, Income-tax Act 1961:
per-property income with workings, `house_property.net`, the loss figures, and `other_sources` (normal-rate total and the WINNINGS_115BB bucket).
It does not compute slab tax, rebate, regime choice or Chapter VI-A deductions.

## Input (extends the Team Lead's example inside its own section)
Top level: `period`, `regime` (OLD or NEW), `as_of`, `house_properties` (list), `other_sources`. Unknown keys raise `PackInputError`.
Money is a string with two decimals, share is a percent string, `vacancy_months` an integer 0-12.
Property keys: `property_id`, `type` (SELF_OCCUPIED, LET_OUT, DEEMED_LET_OUT), `ownership_share_percent`, `rent_received_or_receivable`, `municipal_value`, `fair_rent`, `standard_rent` (0.00 = none applies), `vacancy_months`, `municipal_taxes_paid`, `unrealised_rent`, `arrears_received`, `interest_paid_current_year`, `pre_construction_interest_total`, `construction_year_end` (FY or null).
Optional property keys added by this pack: `loan_purpose` (NONE, ACQUISITION_OR_CONSTRUCTION, REPAIR_RENEWAL_RECONSTRUCTION, MIXED; default NONE), `capital_borrowed_fy`, `lender_certificate_available` (default false), `unrealised_rent_conditions_met` (required when unrealised_rent > 0.00), `municipal_taxes_due_unpaid` (ignored by the arithmetic).
Rent, municipal value, fair rent, standard rent and unrealised rent are for the whole house; `municipal_taxes_paid`, `arrears_received` and interest are the taxpayer's own.
`other_sources`: the seven contract keys plus optional `dividend_interest_expense` and `has_unmodelled_receipts`.

## Output
`results.house_property`: `properties[]` (gross_annual_value, municipal_taxes_deducted, net_annual_value, standard_deduction, interest_deduction, arrears_taxable, income), `net` (negative = loss), `loss_set_off_allowed_current_year`, `loss_carry_forward_candidate`, `loss_lapsed_new_regime`, `aggregation_amount`.
`results.other_sources`: `components`, `normal_rate`, `special` (always one WINNINGS_115BB entry).
ICI mapping suggested: `heads.house_property.net` = `house_property.net`, limited by `loss_set_off_allowed_current_year`; `heads.other_sources` = `normal_rate` and `special` (see OPEN_QUESTIONS Q-11).
Status words: CALCULATED_UNAPPROVED or SCOPE_BLOCKED (codes: PERIOD_NOT_SUPPORTED, MORE_THAN_TWO_PROPERTIES, MORE_THAN_TWO_SELF_OCCUPIED, MIXED_LOAN_PURPOSE, MUNICIPAL_TAX_EXCEEDS_VALUE, UNMODELLED_OTHER_SOURCES).

## Parameters
Every legal number is in `rules.json` (per rule, with effective dates and a source id). `compute(case, params=None)` accepts an alternative parameter set; the test file uses this only to exercise the third-property rule (raising max_properties_in_scope).

## Run
    python3 -m unittest -v          (from this folder)
    python3 check_mutations.py      (writes mutation_results.json)

## Honesty notes
Many sources are not PRIMARY_TEXT_READ (see sources.json `reading` and OPEN_QUESTIONS.md). Rules with status NEEDS_VERIFICATION must be read by a CA before any use.
