# ESOP_RSU_FY2526 - OPEN_QUESTIONS

- **`OQ-ESOP-01` (`RD-ESOP-01`, `NEEDS_VERIFICATION`):** Confirm `CALENDAR_MONTHS` vs `EXACT_DAYS_365_730` on exact 1-year / 2-year leap-day holding periods (`s.2(42A)`).
- **`OQ-ESOP-02` (Foreign listed RSU `sell-to-cover` tax withholding day-0 short-term gain/loss):** When employer sells fractional shares on vest date via broker `sell-to-cover` to fund TDS with tiny spread/fees (`0`-day hold), confirm reporting of minor STCG/STCL + FX gain outside salary head.
- **`OQ-ESOP-03` (`RD-ESOP-02`, `NEEDS_VERIFICATION`):** If FMV on exercise < strike price paid (`underwater exercise`), confirm whether `s.49(2AA)` forces `cost = fmv` (giving phantom gain on subsequent sale above FMV) or `cost = exercise_price` actually paid.
- **`OQ-ESOP-04`:** Confirm with CA & Team Lead how `SALPERQ` / `SALARY` pack consumes `results.perquisite_taxable` cleanly without double-counting Form 16 perquisite totals.
