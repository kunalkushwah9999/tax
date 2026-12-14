# Open questions (ADR-011 format)

Status: DRAFT_UNAPPROVED. Where law or policy is silent or ambiguous the platform takes a parameter with a stated default and keeps working; it never blocks on the question.

## Q1 (for a CA or lawyer): how long must working papers and client inputs be kept, and does a person's erasure request override that?

Parameter: `retention.client_working_papers_years` in `config/params.json`, default 8, alternative 10. Citations under the Income-tax Act 1961 and the Income-tax Act 2025: NEEDS_VERIFICATION. Reading level: NEEDS_VERIFICATION.
Default behaviour: an individual's own workspace is erased after the 7-day cooling-off, after being told to export first; a firm client is erasable only on or after the earliest purge date unless the firm owner overrides in writing (S5 defines and audits the override).
Four vectors, both numbers (the Java tests T-STO-47 to T-STO-50 hold the same cases; the base date is the day the return was closed):

| base date | earliest purge, 8 years (default) | earliest purge, 10 years (alternative) |
|---|---|---|
| 2026-07-31 | 2034-07-31 | 2036-07-31 |
| 2028-02-29 | 2036-02-29 | 2038-02-28 (target year is not a leap year) |
| 2026-12-31 | 2034-12-31 | 2036-12-31 |
| 2026-07-31, checked on 2034-07-30 and on 2034-07-31 | not eligible, then eligible | not eligible on both days |

Storage effect at steady state, 100,000 users, 50% active per season (ASSUMPTION): 61.23 GiB retained for 8 seasons against 76.53 GiB for 10 (CAPACITY_MODEL section 5); both fit the 100 GiB data volume at 80% fill.
Question: which of 8 and 10 years (or another figure) is right for a CA firm's client papers, which Act's provision governs a return for AY2026-27 (still assessed under the 1961 Act) and for tax year 2026-27 (new Act), and does a data principal's erasure right cover copies held for a firm?

## Q2 (founder, product): should the calculator answer without an account?

Default yes, per-IP rate limited (30 per minute), 64 KiB body cap, switch `compute.anonymous_enabled`. Cost: anonymous CPU work is the easiest abuse. Benefit: the calculator is the acquisition channel, and competitors make people pay first.

## Q3 (lawyer): minimum age

Default: self-declared 18 or older (`consent.minimum_age_years`). Does a minor with taxable income need a guardian flow in milestone 1?

## Q4 (lawyer): which identifiers may be stored

Default: the Aadhaar number is never stored; PAN is stored encrypted with a keyed blind index for duplicate detection and shown masked. Is that enough, and is any further masking or purpose limitation required?

## Q5 (lawyer): privacy-law items beyond erasure

Consent purposes and notice wording (the three purposes in the API are ASSUMED), grievance contact, breach notification timeline, children's data, and whether data must stay in an Indian region. Phase-in dates of the new privacy rules: NEEDS_VERIFICATION.
