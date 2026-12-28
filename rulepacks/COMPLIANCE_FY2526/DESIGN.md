# COMPLIANCE_FY2526 - DESIGN

- Exact `fractions.Fraction` math across all percentage thresholds (`15/45/75/100%`, `12/36%`, `90%`, `10%`) and monthly rates (`0.01`, `0.005`), avoiding binary float drift.
- Rule 119A calendar month counter checks exact calendar anniversary day (`add_months(start_excl, k)`) so e.g. `due_date=2026-07-31, filing_date=2026-08-31` yields `1` month while `2026-09-01` yields `2` months, and `due_date=2026-09-15, filing_date=2026-10-15` yields `1` month while `2026-10-16` yields `2` months.
- Rule 119A principal base floor: `(val // 100) * 100` (e.g. `0.01 -> 0.00`, `99.99 -> 0.00`, `100.00 -> 100.00`).
- Payment chronology sorted deterministically by `(date, kind, amount)` so input list permutation produces identical output.
- Multi-interval `s.234B(2)` calculation reduces shortfall after each self-assessment payment month while `s.234C` evaluates cumulative advance tax paid cleanly on or before `due_date` (inclusive!).
