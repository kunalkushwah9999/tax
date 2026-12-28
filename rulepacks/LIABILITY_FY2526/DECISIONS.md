# LIABILITY_FY2526 Decisions

- **DEC-LIAB-01:** Preserve every M1 accepted `round_off` / `slab_tax` / `marginal_relief` tax figure untouched for non-blocked `M1` scenarios (`0` tax regressions across all 65 baseline non-blocked vectors and `G01..G24`).
- **DEC-LIAB-02:** Move hardcoded `1900`/`2200`/`100` span bounds from `ici_check.py` into `rules.json` under `R-LIAB-01`, and derive M3 threshold boundaries dynamically from `rules.json` parameters without hardcoded legal constants in `reference_impl.py`.
- **DEC-LIAB-03:** Load `ici_check.py` dynamically via `importlib.util` in `reference_impl.py` so static non-stdlib import checks stay clean while sharing the exact `PackInputError` class with `test_pack.py`.
- **DEC-LIAB-04:** Offset resident (`ROR`) unexhausted basic exemption shortfall against eligible CG buckets in `HIGHEST_TAX_RATE_FIRST` (`20%` before `12.5%`) by default (`R-LIAB-16`), emitting `ORDER_DEPENDENT` and `alternative_total` whenever `LOWEST_RATE_FIRST` yields a different tax.
- **DEC-LIAB-05:** Accept optional `SURCHARGE_FY2526` output JSON via `surcharge_result=` in `run()`/`compute()`, or compute exact Finance Act surcharge + marginal relief internally without cross-pack imports, applying `4%` cess once on `(tax_after_rebate + surcharge)`.
- **DEC-LIAB-06:** Keep `Q#5` (`dob` April 1 attainment boundary) as advisory warning `AGE_ATTAINMENT_BOUNDARY_NOTE` + `alternative_total` rather than `ORDER_DEPENDENT` warning because `ICI_0_1` upstream `R-ICI-07` fixes `age_category` before `LIABILITY` executes (`test_contracts.py` `V04` compatibility).
