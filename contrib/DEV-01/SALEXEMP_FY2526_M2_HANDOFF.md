# SALEXEMP_FY2526 M2 Handoff (DEV-01)

- Pack: `rulepacks/SALEXEMP_FY2526` (`v0.2.0`, `DRAFT_UNAPPROVED`, 0 of 30 golden cases approved, all `claims.* == false`).
- Zip: `DEV-01_SALEXEMP_FY2526_M2_r1.zip` (repo-relative paths under `rulepacks/SALEXEMP_FY2526/**` and `contrib/DEV-01/**` only).

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/SALEXEMP_FY2526 -p "test*.py"
python3 -I -B rulepacks/SALEXEMP_FY2526/check_mutations.py
python3 -I -B rulepacks/SALEXEMP_FY2526/make_manifest.py --check
```
In Python: call `reference_model.run(doc)` or `reference_model.run_json(raw_bytes)`. Notice `ASSEMBLER_FY2526` and `integration/run_all_tests.py` import `reference_model.py` dynamically and check `MANIFEST.sha256`.

## 2. How to Extend to Another Tax Year (e.g., TY2026-27 / ITA 2025)
1. Clone `rules.json` / `params/FY2025-26.json` into `params/TY2026-27.json` (do NOT hardcode numbers in Python).
2. Update `supported_period`, `supported_act` (`ITA_2025`), `fy_start_date`, `fy_end_date`, statutory ceilings (`2000000.00`, `2500000.00`, `500000.00`, `75000.00`, `50000.00`, `2500.00`), and regime flags (`hra_allowed_new`, `lta_allowed_new`, etc.).
3. Populate `ita_2025` citations (currently `UNMAPPED`) in `rules.json` and `sources.json` before enabling `ITA_2025`.

## 3. Section 8 Adapters
- `from_return_input(return_input: dict) -> dict`: converts `RETURN_INPUT_V1` into `SALEXEMP_FY2526` input. Sets `has_unmodelled_exemptions_or_perquisites: true` cleanly if `fact_status.salary == "UNKNOWN"` or non-zero scalar `lta_claimed` / `other_exemptions` lacks M2 details.
- `to_ici_part(result: dict, return_input: dict | None = None, params: dict | None = None) -> dict`: emits `ICI_0_1` fragment (`SINGLE` or `DUAL`), or full validated `ICI_0_1` doc when `return_input` is provided.

## 4. Known Traps
- Never rename `rules.json` or drop existing keys in `by_regime[reg]` (`heads.salary.net`, `salary_net`, `hra_exempt`, `standard_deduction`, `professional_tax`, `gross_after_exemptions`) because `ASSEMBLER_FY2526` depends on them.
- Cumulative caps across multiple employers (gratuity Rs 20L, leave encashment Rs 25L, VRS Rs 5L) apply sequentially across `salary_by_employer` excluding `GOVERNMENT` on gratuity/leave.
- LTA never remembers prior returns: when `lta_received > 0`, always emits `LTA_BLOCK_YEAR_CHECK_BY_USER`; when multi-journey lump-sum exceeds remaining block slots (> 0), returns `SCOPE_BLOCKED LTA_BLOCK_SPLIT_REQUIRED` rather than guessing.
- `test_pack.py` expects `params/FY2025-26.json` and `rules.json` to stay 1:1 synchronized.

## 5. Files Modified That Already Existed
- `rulepacks/SALEXEMP_FY2526/reference_model.py` (fixed Step 0 `F-SAL-01..05`; added M2 exemptions, Form 16, overlap warnings, adapters; bumped `0.2.0`)
- `rulepacks/SALEXEMP_FY2526/rules.json` (added `R-SAL-05..09` and M2 limits/operational params)
- `rulepacks/SALEXEMP_FY2526/sources.json` (added `SECONDARY_SOURCE` / `CONTRACT` entries for M2)
- `rulepacks/SALEXEMP_FY2526/pack.json` (bumped `0.2.0`, `params_file`, `owner: DEV-01`)
- `rulepacks/SALEXEMP_FY2526/scenarios.json` (kept 14 M1 scenarios, appended `SAL-M2-01..26`)
- `rulepacks/SALEXEMP_FY2526/test_pack.py` (added 220 seeded trials, M2 Fraction oracle, missing-param branch tests, DUAL ICI parity, Form 16 1/2/5/20/21)
- `rulepacks/SALEXEMP_FY2526/check_mutations.py` (expanded from 25 to 40 mutants across `reference_model.py`, `rules.json`, `params/FY2025-26.json`)
- `rulepacks/SALEXEMP_FY2526/{SPEC,DESIGN,DECISIONS,GAPS,OPEN_QUESTIONS}.md` and `MANIFEST.sha256`

## 6. Three Most Important Things for Reviewer to Check
1. `OPEN_QUESTIONS.md` (`OQ-SAL-01..05`) and `sources.json` (`SECONDARY_SOURCE` / `MEMORY_ONLY` -> verify bare Act text for ITA 1961 & ITA 2025 mapping).
2. Sequential lifetime gratuity/leave/VRS allocation order (`OQ-SAL-04`) and `LTA_BLOCK_SPLIT_REQUIRED` block behavior (`D-SAL-03`).
3. Needed `RETURN_INPUT_V1` extensions listed in `SPEC.md` (`lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, `employment_period`) so UI/engine can send M2 fields end-to-end.
