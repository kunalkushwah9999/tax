# DESIGN - CG_PROPERTY_FY2526

## 1. Architecture & Rounding
- `params/FY2025-26.json`: CII table (`2001-02`..`2025-26`), `L_BASE_DATE = 2001-04-01`, `L_50C_TOLERANCE_PERCENT = 10`, `L_PROPERTY_OPTION_CUTOFF_ACQ_DATE = 2024-07-23`, rates (`0.125`, `0.20`), and readings `RD-CGP-01..03`.
- High-precision CII indexing (`Decimal(prec=60)`): sums `(base_cost * cii_sale / cii_acq) + sum(imp * cii_sale / cii_imp)` without intermediate rounding, quantizing `indexed_cost_total` once to 2 decimals (`ROUND_HALF_UP`).

## 2. Ten+ Silent Failure Modes & Catching Tests
| # | Silent Failure Mode | Caught By |
|---|---|---|
| 1 | Off-by-one on s.50C 110% tolerance (`<= 110%` vs `< 110%` or `sale >= 0.90*sdv`) | Exact 110.00% (`PV-03`) & 110% + Rs 0.01 (`PV-04`) |
| 2 | Allowing pre-2001-04-01 FMV above 2001-04-01 SDV on land/building | `PV-07` (`min(fmv_2001, sdv_2001)`) |
| 3 | Allowing pre-2001 improvements or pre-acquisition improvements silently | `PV-08` (pre-2001 ignored) & `I03` (`IMPROVEMENT_BEFORE_ACQUISITION`) |
| 4 | Falling back to unindexed or guessing when CII year is missing | `PV-20` & `I01` (`CII_YEAR_MISSING`) |
| 5 | Allowing 20% indexation option for `acquisition_date == 2024-07-23`, `NON_RESIDENT`, or `OTHER_LONG_TERM_ASSET` | `PV-12`, `PV-13`, `PV-14` |
| 6 | Proviso indexed loss creating carry-forward LTCL silently without ADR-011 check | `PV-15` (`RD-CGP-02`) |
| 7 | Off-by-one at 24-month holding boundary or leap-day `2024-02-29` | `PV-16`, `PV-17`, `PV-18` |
| 8 | Mid-way rounding of indexed cost components | `PV-09` & `Fraction` oracle |
| 9 | Allowing `stamp_duty_value` on non-land/building (`OTHER_LONG_TERM_ASSET`) | `I05` (`SDV_NOT_APPLICABLE_TO_ASSET`) |
| 10 | Hostile money/JSON inputs or deleted parameters | Hostile suite & missing-param deletion test |
