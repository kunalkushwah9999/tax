# OPEN_QUESTIONS - HPOS_FY2526 (DEV-01, M1)

Read this first. Every rule whose source is not PRIMARY_TEXT_READ is listed here. Status of each rule is in rules.json.

## Q-01  R-HPOS-13
- Unsure: New regime: is a house property loss carried forward?
- Readings: A: it lapses (CBDT booklet says it cannot be carried forward; s.115BAC(3) says the loss is deemed given effect). B: carried forward against house property income as in the old regime.
- Code uses: A (carry-forward candidate 0.00, loss shown in loss_lapsed_new_regime).
- Could settle: CA / Lead (read s.115BAC(2)(ii)(b) and (3) in full)

## Q-02  R-HPOS-01, R-HPOS-03
- Unsure: Task text asks to block more than 2 properties and also to cover a third property deemed let-out.
- Readings: A: block any case with more than max_properties_in_scope. B: compute any number and only warn.
- Code uses: A as the default (parameter = 2). The deeming logic exists and is tested with a raised parameter in test_pack.py.
- Could settle: Lead (LEAD-A)

## Q-03  R-HPOS-02
- Unsure: Finance Act 2025 widened nil annual value to a house the owner cannot occupy 'for any reason'. Only one summary fragment was seen.
- Readings: A: applies from AY 2026-27. B: only the older employment / business reason applies.
- Code uses: The pack takes the caller's classification (SELF_OCCUPIED) and does not test the reason.
- Could settle: Official page / CA

## Q-04  R-HPOS-04
- Unsure: Vacancy: s.23(1)(c) needs the shortfall to be 'owing to such vacancy'.
- Readings: A: any shortfall when vacancy_months > 0 is due to vacancy. B: the caller must show it.
- Code uses: A.
- Could settle: CA

## Q-05  R-HPOS-04
- Unsure: standard_rent = 0.00 is read as 'no standard rent applies'.
- Readings: A: zero means none. B: a separate flag.
- Code uses: A.
- Could settle: Lead / DEV-04 (contract)

## Q-06  R-HPOS-05
- Unsure: Municipal taxes larger than the annual value.
- Readings: A: negative annual value. B: floor at nil. C: scope block.
- Code uses: C (MUNICIPAL_TAX_EXCEEDS_VALUE).
- Could settle: CA

## Q-07  R-HPOS-10
- Unsure: Co-ownership: which inputs are whole-house and which are the taxpayer's own.
- Readings: A: rent items whole-house, taxes paid and interest own (used). B: everything whole-house.
- Code uses: A.
- Could settle: CA / Lead

## Q-08  R-HPOS-08
- Unsure: Self-occupied interest caps: the 1999 and five-year conditions were read in the CBDT booklet and a court judgment, not in the Act page; mixed loans.
- Readings: A: caps as coded. B: different aggregate rule for mixed repair and acquisition loans.
- Code uses: A; MIXED loans are SCOPE_BLOCKED.
- Could settle: Official page / CA

## Q-09  R-HPOS-09
- Unsure: Pre-construction interest: rounding when the total is not divisible by five; the total must be net of amounts allowed elsewhere.
- Readings: A: each instalment rounded half up. B: last instalment takes the remainder.
- Code uses: A (no vector has a remainder).
- Could settle: CA

## Q-10  R-HPOS-11
- Unsure: Arrears and unrealised rent recovered: section numbers (25A / 25B / 25AA) were not read; scaling by share.
- Readings: A: amount is the taxpayer's own receipt, no scaling. B: scale by share.
- Code uses: A.
- Could settle: Official page

## Q-11  R-HPOS-12
- Unsure: What DEV-04 should read from this pack: net (negative = loss) or aggregation_amount.
- Readings: A: net with the cap applied by the liability pack. B: aggregation_amount.
- Code uses: Both are emitted.
- Could settle: Lead / DEV-04

## Q-12  R-HPOS-15
- Unsure: Dividend interest cap: deemed dividend on buy-back (s.2(22)(f)) allows no deduction; only interest expense qualifies.
- Readings: A: caller excludes it. B: pack takes a separate buy-back amount.
- Code uses: A.
- Could settle: CA

## Q-13  R-HPOS-16
- Unsure: Family pension under the new regime: confirm that s.115BAC(2)(i) in force for AY 2026-27 no longer disallows s.57(iia) (the 2020 text did).
- Readings: A: allowed with 25,000 (proviso to s.57(iia), Department pension page). B: disallowed.
- Code uses: A.
- Could settle: Official page / CA

## Q-14  R-HPOS-17
- Unsure: Who decides 'relative' and the exempt occasions: the pack only sees gifts_non_relative_total. Property gifts are out of scope.
- Readings: A: caller classifies. B: pack takes a list with categories.
- Code uses: A; property gifts must set has_unmodelled_receipts.
- Could settle: Lead / CA

## Q-15  R-HPOS-18
- Unsure: Winnings: s.115BB was not read; online game winnings (s.115BBJ) share the bucket.
- Readings: A: one bucket. B: separate bucket.
- Code uses: A.
- Could settle: DEV-04 / CA

## Q-16  all
- Unsure: ita_2025 is UNMAPPED everywhere. Hints seen but not verified: a Department gifts FAQ page shows section 92 for the gift rule; a TMI note matches s.115BAC to clause 202 of the 2025 Bill.
- Readings: A: map later. B: map now from the hints.
- Code uses: A.
- Could settle: Lead

## Q-17  R-HPOS-08 (M3 Aggregate 2-SOP Ceiling)
- Unsure: When one taxpayer has two self-occupied houses (`HP1` repair `30,000` cap claiming `50,000` and `HP2` acquisition `2,00,000` cap claiming `1,80,000` -> `V-HPOS-074`), both individually sit under their respective sub-caps while aggregate s.24(b) proviso limits total deduction to `2,00,000.00`. Does sequential allocation (`HP1=30k, HP2=170k`) hold in both orderings (`HP2` first -> `HP2=180k, HP1=20k`, still `-200,000.00` aggregate)? Notice per-property lines change (`30k/170k` vs `20k/180k`), though net head total `-200,000.00` is identical.
- Could settle: Independent CA.

## Q-17  R-HPOS-07, R-HPOS-08
- Unsure: Input name interest_paid_current_year: the law allows interest payable (accrual), not only paid.
- Readings: A: caller enters payable interest. B: rename.
- Code uses: A.
- Could settle: Lead (contract wording)

## Q-18  R-HPOS-06
- Unsure: 30% deduction rounds to the paisa (half up). Rounding of total income to tens (s.288A) is not done here.
- Readings: A: paise here, tens in the liability pack. B: round here.
- Code uses: A.
- Could settle: DEV-04

## Q-19  R-HPOS-07
- Unsure: Interest payable outside India without tax deduction (s.25) is not deductible; not modelled.
- Readings: A: out of scope. B: add a flag.
- Code uses: A (listed in scope_out).
- Could settle: Lead

## Q-20  R-HPOS-01
- Unsure: Test-only parameter override (compute(case, params=...)) is used for the third-property tests; vectors.json has no non-standard fields.
- Readings: A: keep in test_pack.py. B: add a vector field.
- Code uses: A.
- Could settle: DEV-09 (validator)
