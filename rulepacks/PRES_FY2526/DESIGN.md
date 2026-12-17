# PRES_FY2526 - DESIGN

## Failure Mode Checklist (10 Silent Bugs Prevented)
1. Floating point binary inaccuracy in `6%` / `8%` / `50%` / `5%` cash ratio -> pure `fractions.Fraction` + `Decimal`.
2. Cash share boundary `5.00%` rounded up in cash favor -> exact `cash * 100 <= total * 5` rational comparison (`0` float division).
3. Sub-paisa floor rounding (`6.003` -> `6.00` vs `6.01` `CEILING`, `PC-15`) -> parameterized `RD-PRES-01` emitting `ORDER_DEPENDENT` + `alternative_total`.
4. `44AE` `LIGHT` vehicle falsely carrying `> 12.00` MT or `HEAVY` <= `12.00` MT -> explicit statutory boundary rejection.
5. `months_owned = 0` or `> 12` or `bool` masquerading as `int` -> rejected (`INVALID_INTEGER` / `MONTHS_OUT_OF_RANGE`).
6. Duplicate `vehicle.id` entries -> rejected cleanly (`DUPLICATE_VEHICLE_ID`).
7. Opt-out / sub-floor `declared_profit < presumptive_floor` silently accepted -> `SCOPE_BLOCKED` (`PRESUMPTIVE_EXIT_NOT_MODELLED`).
8. `NON_RESIDENT` allowed into `44AD`/`44ADA` -> `SCOPE_BLOCKED` (`NON_RESIDENT_INELIGIBLE_PRESUMPTIVE`).
9. `RNOR` given `ITR-4` hint -> `RNOR` legally gets `44AD`/`44ADA` business head, while `itr_form_hint` outputs `"ITR-3"`.
10. Trailing newline / negative zero / float / duplicate JSON key -> rejected fail-closed (`MONEY_RE.fullmatch`, `run_json` strict hooks).
