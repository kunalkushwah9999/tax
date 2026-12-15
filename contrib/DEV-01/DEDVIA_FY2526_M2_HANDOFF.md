# DEDVIA_FY2526 M2 Handoff (DEV-01)

- Pack: `rulepacks/DEDVIA_FY2526` (`v0.2.0`, milestone `M2`, `DRAFT_UNAPPROVED`, `0/30` golden cases approved, `0/12` ITR cases approved, all `claim_flags.* == false`).
- Zip: `DEV-01_DEDVIA_FY2526_M2_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/DEDVIA_FY2526 -p "test*.py"
python3 -I -B rulepacks/DEDVIA_FY2526/check_mutations.py
python3 -I -B rulepacks/DEDVIA_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year
1. Create a new period pack / `pack.json` updating `period` (`financial_year`, `assessment_year`) and legal limits (`parameters.legal`, e.g. `PP_FY_END_YEAR` for DOB cutoff) rather than hardcoding constants in `reference_model.py`.
2. Populate primary `act_2025` statutory references and citations in `sources.json` (currently `CIT_80EEB.act_2025` is `UNMAPPED (NEEDS_VERIFICATION)`) before switching governing Act.

## 3. Section 8 Adapters
- `from_return_input(return_input: dict, pack=None) -> dict`: pure adapter (loads `pack.json` only if `pack` omitted) mapping frozen `RETURN_INPUT_V1` (`"1.0"`, including CBDT Circular 28/2016 DOB -> `age_category` and `employer_type: "PRIVATE" -> "OTHER"`) and frozen `ICI_0_1` (`"0.1"`, converting `capital_gains.special` / `other_sources.special` lists) into `DEDVIA_FY2526` internal input while preserving native `"0.1.0"` passthrough for existing callers.
- `to_ici_part(result: dict, template_ici: dict | None = None, pack=None) -> dict`: converts `CALCULATED_UNAPPROVED` DEDVIA results into frozen `ICI_0_1` `"deductions"` slices (merging `80D_SELF_FAMILY` + `80D_PARENTS` into single `"80D"` key), or injects/builds full validated `ICI_0_1` docs when `template_ici` is supplied; raises `ValueError` on non-calculated results.

## 4. Known Traps
- `T3_Meta.test_no_legal_constant_in_code` scans `reference_model.py` AST and rejects EVERY numeric literal (`int`/`float`) except `0` and `1`. Put all integer constants (leap divisors `4/100/400`, `28`, `60`, `80`, `2026`, `20190401`, `20230331`) in `pack.json` and read via `Params`.
- `T3_Meta.test_no_float_no_clock_no_random` asserts `imports == {"decimal", "json", "os", "re", "sys"}` in `reference_model.py`. Never add `datetime`, `typing`, or other module imports to `reference_model.py`.
- `T3_Meta.test_every_legal_parameter_and_reading_is_used_by_the_code`, `test_vocabulary_is_complete_and_exercised`, `test_scope_codes_are_all_reachable`, and `test_spec_names_every_parameter_and_code` enforce 1:1 coverage across `pack.json`, `reference_model.py`, `scenarios.json`, and `SPEC.md`.
- `test_integration_contracts.py` loads frozen `ICI_0_1` and `RETURN_INPUT_V1` contract files read-only by path and skips cleanly (`unittest.SkipTest`) when run inside an unpacked standalone pack zip where `rulepacks/_contracts/` is absent.
- `ASSEMBLER_FY2526` callers continue passing internal `"0.1.0"` input to `Engine.run(...)`; Section 8 adapters operate alongside it cleanly without breaking any of the 16 repo integration suites.

## 5. Files Modified or Created
- `rulepacks/DEDVIA_FY2526/reference_model.py` (`h_80eeb`, `_v_date`/`DATE_STR`, `F-DED-04` `preventive_kept`, `F-DED-05` `_MissingParameterError` -> `MISSING_PARAMETER`, Section 8 `from_return_input` & `to_ici_part`)
- `rulepacks/DEDVIA_FY2526/pack.json` (`0.2.0` M2, `80EEB` moved from `unsupported_sections` to `sections`, `L_80EEB_*`, `MONTH_MAX_DAYS`, `PP_*` date/DOB params, `INPUT_DATE_FORMAT`, `MISSING_PARAMETER`)
- `rulepacks/DEDVIA_FY2526/sources.json` (`0.2.0`, `OFFICIAL_SUMMARY_READ`, `SRC_ITD_80EEB`, `CIT_80EEB`)
- `rulepacks/DEDVIA_FY2526/scenarios_src.py` & `scenarios.json` (`+15` M2 vectors -> `167` total; `80EEB` in `LINE_ORDER`)
- `rulepacks/DEDVIA_FY2526/make_examples.py` & `examples/{valid,invalid}` (`E01..E07`, `I01..I07`)
- `rulepacks/DEDVIA_FY2526/test_pack.py` (`T5_M2FixesAndAdapters`, `Fraction` oracle + `220` trials, `F-DED-04`/`05` + adapters -> `229` tests)
- `rulepacks/DEDVIA_FY2526/test_integration_contracts.py` (new; `3` real `ICI_0_1`/`RETURN_INPUT_V1` contract integration tests -> `235` total in repo)
- `rulepacks/DEDVIA_FY2526/check_mutations.py` (`115` mutants via parallel worker pool, prints `"mutants planted: 115, killed: 115"`)
- `rulepacks/DEDVIA_FY2526/make_manifest.py` & `MANIFEST.sha256` (`EXTRA = []`, `--check` mode, `44` files)
- `rulepacks/DEDVIA_FY2526/{SPEC,DESIGN,DECISIONS,GAPS,CHANGELOG}.md`

## 6. Three Most Important Things for Reviewer to Check
1. `CIT_80EEB.act_2025` is marked `UNMAPPED (NEEDS_VERIFICATION)` and `CIT_80EEB.act_1961` is `OFFICIAL_SUMMARY_READ`; verify against primary statute PDF (`s.80EEB` ITA 1961 and ITA 2025 `s.132`).
2. `from_return_input` mapping for `ICI_0_1` `DUAL` documents where `by_regime.NEW.deductions` and `by_regime.OLD.deductions` list disjoint sections (currently unioned into DEDVIA's shared `claims` map; `G-29`).
3. Structured claims for `80EEB`/`80G`/`80GG`/`80E`/`80DD`/`80DDB`/`80U`/`80GGC`/`80CCD_1` rely on `RETURN_INPUT_V1.deductions.chapter_via` until `RETURN_INPUT_V2` promotes them (`G-01`).
