# HPOS_FY2526 M3 Handoff (DEV-01)

- Pack: `rulepacks/HPOS_FY2526` (`v0.3.0`, `DRAFT_UNAPPROVED`, `0/30` golden cases approved, all `claims.* == false`).
- Zip: `DEV-01_HPOS_FY2526_M3_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/HPOS_FY2526 -p "test*.py"
python3 -I -B rulepacks/HPOS_FY2526/check_mutations.py
python3 -I -B rulepacks/HPOS_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year
1. Copy `rules.json` parameter blocks for the new assessment year (`effective_from`, `effective_to`) or load an external period mapping (`supported_income_fy`, `supported_assessment_year`, `supported_act`).
2. Populate `ita_2025` citations (currently `UNMAPPED`) before turning on `ITA_2025`.

## 3. Section 8 Adapters
- `from_return_input(return_input: dict, regime: str | None = None) -> dict`: pure adapter stripping `None` from optional `RETURN_INPUT_V1` fields while keeping nullable `construction_year_end`; flags `has_unmodelled_receipts: true` when `fact_status` is `UNKNOWN`.
- `to_ici_part(result: dict, return_input: dict | None = None, regime: str = "OLD", params: dict | None = None) -> dict`: emits `ICI_0_1` `house_property` + `other_sources` heads fragment, or full validated `ICI_0_1` doc.

## 4. Known Traps
- `check_mutations.py` relies on exact string patterns in `reference_impl.py` and `test_pack.py` asserts `PACK["claims"]` matches the 5-key set (`independent_ca_approved`, `official_utility_verified`, `filing_ready`, `public_release_authorized`, `measured_scale_claim`) and runs `sorted(names) == sorted(ri._DEFAULT_PARAMS)`.
- `test_code_has_no_forbidden_calls_or_floats` scans `reference_impl.py` for forbidden tokens including `"float("`; strict JSON float rejection therefore belongs in `reference_model.py`.
- Two `SELF_OCCUPIED` properties share aggregate s.24(b) `2,00,000.00` headroom sequentially (`V-HPOS-032` corrected from `-210000.00` to `-200000.00`).

## 5. Files Modified That Already Existed
- `rulepacks/HPOS_FY2526/reference_impl.py` (`localcontext`, strict regexes `\Z`, `sop_rem` 2-SOP aggregate ceiling, `_check_required_params`, `unmodelled_category` pointer, bumped `0.3.0`)
- `rulepacks/HPOS_FY2526/reference_model.py` (`parse_strict_json` in `run_json`, cyclic depth guard, Section 8 `from_return_input` / `to_ici_part`)
- `rulepacks/HPOS_FY2526/rules.json` (status `NEEDS_VERIFICATION` on fragment-sourced rules, operational params added under `R-HPOS-01`, `R-HPOS-08` clarified)
- `rulepacks/HPOS_FY2526/sources.json` (downgraded 4 fragment entries from `PRIMARY_TEXT_READ` to `OFFICIAL_SUMMARY_READ`)
- `rulepacks/HPOS_FY2526/pack.json` (bumped `0.3.0`, `milestone: M3`, scope_out winnings/gift deferral note)
- `rulepacks/HPOS_FY2526/vectors.json`, `scenarios.json`, `test_pack.py`, `check_mutations.py`, `MANIFEST.sha256`, and `{SPEC,DESIGN,DECISIONS,GAPS,OPEN_QUESTIONS}.md`

## 6. Three Most Important Things for Reviewer to Check
1. `V-HPOS-032` correction (`-210000.00 -> -200000.00`) and mixed-cap 2-SOP priority question `Q-17` in `OPEN_QUESTIONS.md`.
2. `sources.json` / `rules.json` honest downgrades (`F-HPOS-07`) and bare-Act CA sign-off needed on `Q-01..Q-17`.
3. `unmodelled_category` (`WINNINGS_115BBJ_ONLINE_GAMING`, `IMMOVABLE_PROPERTY_GIFT`) deferral boundary vs existing `WINNINGS_115BB` / money gifts kept green for `96` M1/M2 tests.
