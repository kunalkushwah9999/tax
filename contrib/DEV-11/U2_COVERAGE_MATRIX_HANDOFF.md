# U2 Handoff - ASSEMBLER Coverage Matrix (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run & Regenerate

```cmd
python -I -B integration\engine\coverage_matrix.py --check
python -I -B integration\engine\coverage_matrix.py --write
python -I -B integration\engine\check_coverage_matrix_mutations.py
python -I -B -m unittest discover -s integration\engine -p "test*.py"
```

## 2. Integrating Upstream Packs Later (`U00` / `U1` / `N6`)

- Whenever a new rulepack or fix (such as `SURCHARGE_FY2526` or `CG_FY2526`) lands and `ASSEMBLER` is wired, `test_coverage_matrix.py` will fail intentionally if any case changes from `SCOPE_BLOCKED` to `CALCULATED_UNAPPROVED`.
- After verifying the new hand-derived math, update `BASELINE_GOLDEN_EXPECTATIONS` / `BASELINE_ITR_EXPECTATIONS` in `integration/engine/coverage_matrix.py` and re-run `--write` to regenerate `contrib/DEV-11/COVERAGE_MATRIX.{md,json}`.

## 3. Next Task

- **`U3` — Explain / Workings Model:** Add ordered `workings` metadata (pack, rule ID, input numbers, parameter IDs with citations and reading levels, output number) to `ASSEMBLER` / engine outputs without modifying any existing computed rupee totals or breaking `golden_cases` snapshots.
