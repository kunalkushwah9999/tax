# SALEXEMP_FY2526 - Open Legal Questions for CA Review (M2)

- **OQ-SAL-01: Rule 2B LTA block year tracking across employers and pre-existing claims.**
  - Context: Pack relies on user-supplied `block_year_prior_claims_count`, `actual_travel_fare_spent`, and `permissible_limit_fare`, always emitting `LTA_BLOCK_YEAR_CHECK_BY_USER`.
  - Question for CA: Confirm current 2022-2025 vs 2026-2029 calendar block cutover when FY2025-26 spans Jan-Mar 2026 (`2026-2029` block starts 01 Jan 2026). Carry-over rule for 1 unused journey into immediate next year also requires CA policy check.

- **OQ-SAL-02: Section 10(10AA) non-govt leave encashment 10-month average salary components and ceiling applicability on resignation.**
  - Example: Rs `15,00,000` received with `10`-month avg `Rs 1,20,000` (`V25`): exemption `12,00,000.00` (net `8,00,000` before std ded -> `7,25,000` NEW / `7,50,000` OLD). Notice whether resignation vs retirement qualifies uniformly under judicial precedents u/s `10(10AA)` (both numbers: `12,00,000.00` exempt vs `0.00` exempt if strictly superannuation-only); pack trusts caller boolean `on_retirement_or_separation` and flags for CA verification.

- **OQ-SAL-03: Section 10(10) POGA `> 6` months vs non-covered `15/30` "half month salary" definition for variable DA/commission.**
  - Example (`V20` vs `V21`): `10y 7m` at `1,04,000` -> `6,60,000.00` exempt; `10y 6m` -> `6,00,000.00` exempt (`Rs 60,000.00` delta). Pack assumes caller follows statutory Basic+DA (and fixed commission %) definition for `last_drawn_salary_basic_da`.

- **OQ-SAL-04: Ordering when retiring from two non-govt employers in the same FY sharing Rs `20,00,000` gratuity or Rs `25,00,000` leave encashment cap.**
  - Question for CA: Does cumulative exemption follow chronological retirement date, employer list order, or taxpayer option? Since cap reduces total taxable salary uniformly when both are under the same taxpayer and both exempt in both regimes, net aggregate salary head total (`gross - cap`) is invariant as long as neither employer's gross is below cap, UNLESS one employer is government (treated unlimited separately here). CA to review chronological vs employer-selection rule.

- **OQ-SAL-05: Independent confirmation of all s.115BAC(1A) retentions (`s.10(10)`, `s.10(10AA)`, `s.10(10A)`, `s.10(10C)`) and s.16(ia) limits against Finance Act 2025 bare text.**
  - Status: `SECONDARY_SOURCE` / `MEMORY_ONLY`; 0 of 30 golden cases approved. CA must sign off before leaving `DRAFT_UNAPPROVED`.
