# S1.1 Handoff (`RETURN_INPUT_V1` -> `S1.2` `COMPUTE_RESULT_V1`)

Updated: 2026-12-15 IST
Branch: `neon/work`

## 1. What S1.2 Must Know

1. `RETURN_INPUT_V1` exposes:
   - `validate(doc) -> list[Finding]`
   - `validate_json(raw) -> list[Finding]` (strict `parse_strict_json`: `1 MiB`, depth `64`, no BOM, no duplicate keys, no `NaN`/`Infinity`)
   - `compute(doc) -> envelope` (standards R10 shape with `derived.{period_end, expected_age_category, employer_count, house_property_count, total_gross_salary, any_screening_blocked, incomplete_blocks, belated_risk}`)
   - `from_golden_case(case) -> dict` (cleanly maps all 30 cases in `taxdesk/golden_cases_v0.json`)
2. `S1.2` (`rulepacks/_contracts/COMPUTE_RESULT_V1/`) defines the unified Stage A/B computation result envelope returned by the engine host (`S2`) and Java server (`S5`), embedding raw pack envelopes (`HPOS`, `SETOFF`, `DEDVIA`, `LIABILITY`, future head packs / `COMPLIANCE`), side-by-side `NEW` vs `OLD` regime summary, `R16` belated comparison suppression rule (`recommendation_suppressed`), `workings[]` with stable ids, `warnings[]` (`ORDER_DEPENDENT` ...), `open_questions[]` with both numbers, `scope_blocked[]`, `pack_manifest[]`, `claims` (all `false`), and status (`CALCULATED_UNAPPROVED` / `SCOPE_BLOCKED`).
3. Remember `MASTER_PROMPT.md` S1.2 exit check: test that **the REAL outputs of `DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526` (unpacked scratch/fixture), and `LIABILITY_FY2526`** embed inside `COMPUTE_RESULT_V1` without loss! Inspect `DEDVIA`, `SETOFF`, and unpacked `HPOS` & `LIABILITY` real output envelope shapes before finalizing `COMPUTE_RESULT_V1` schema.

## 2. Exact Commands (`cmd.exe` from `<repo>`, R20)

- Run `S1.1` verification:
  - `python -I -B -m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"`
  - `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\check_mutations.py`
  - `python -I -B rulepacks\_contracts\RETURN_INPUT_V1\make_manifest.py --check`
  - `python -I -B integration\scan_repo.py`
