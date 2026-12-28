# Independent Assurance Calculator DESIGN (`integration/assurance/DESIGN.md`)

- **Structure:** one linear function per regime (`calc/new_regime.py:compute_new_regime` and `calc/old_regime.py:compute_old_regime`) rather than the rulepack stage pipeline.
- **Zero shared code/params:** `params/fy2526.json` is authored directly from official government summary pages and `WP A03` worked examples (`official_examples.json`).
- **Isolation enforcement:** `tests/test_assurance_calc.py:test_zero_forbidden_imports_in_calc_package` parses every `.py` AST in `calc/` and rejects imports of `rulepacks`, `integration.engine`, `integration.platform`, and `autoca`.
- **Exact arithmetic:** `Decimal` only (rejects `float` and `bool`); `s.288A`/`s.288B` truncation-then-half-up-on-5 rounding.
