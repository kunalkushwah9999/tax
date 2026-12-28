# SURCHARGE_FY2526 M1 - HANDOFF (DRAFT_UNAPPROVED)

## 1. How to Run
From the repository root (or an unpacked fresh copy):
```text
python3 -I -B -m unittest discover -s rulepacks/SURCHARGE_FY2526 -p 'test*.py' -v
python3 -I -B rulepacks/SURCHARGE_FY2526/check_mutations.py
python3 -I -B rulepacks/SURCHARGE_FY2526/make_manifest.py --check
```
Runtime entrypoints in `rulepacks/SURCHARGE_FY2526/reference_model.py`:
- `run(doc, params=None, readings=None) -> dict` (`compute` alias)
- `run_json(raw_json, params=None, readings=None) -> dict` (strict JSON parser rejecting floats, NaN/Infinity, duplicate keys, excessive depth/bytes)
- `from_return_input(return_input, tax_context=None) -> dict`
- `to_ici_part(result, template_ici=None) -> dict`

## 2. How to Extend to Another Tax Year
1. Add a new parameter file under `rulepacks/SURCHARGE_FY2526/params/FY2026-27.json` (and update `sources.json` with verified reading levels and dates). Do NOT hardcode new rates or thresholds in `reference_model.py`.
2. Update `P_EXPECTED_PERIOD`, `P_EXPECTED_ACT` (`ITA_2025` if governed by the Income-tax Act, 2025 from 01 April 2026), `L_SURCHARGE_BANDS_BY_REGIME`, `L_NEW_SURCHARGE_MAX_RATE`, `L_CAPPED_15_BUCKETS`, and `L_UNCAPPED_SPECIAL_BUCKETS`.
3. Pass the new `params` dictionary to `run(doc, params=new_params)`. Zero Python logic changes are required unless a new structural cap tier is enacted.

## 3. Adapters & Downstream Integration
- **`to_ici_part(result, template_ici=None)`:** `ICI 0.1.0` represents pre-tax heads (`salary`, `house_property`, `capital_gains`, `other_sources`, `chapter_via`). When `template_ici` is passed, `to_ici_part` preserves the ICI document untouched; otherwise it returns a clean metadata fragment (`surcharge_amount`, `marginal_relief`, `claims`).
- **`from_return_input(return_input, tax_context=None)`:** Normalizes `RETURN_INPUT_V1` (`period.income_fy` -> `"FY2025-26"`, `taxpayer.type` -> `"INDIVIDUAL"`). Because `RETURN_INPUT_V1` holds screening/input figures rather than upstream slab/special taxes, calling without `tax_context` produces `SCOPE_BLOCKED` (`UPSTREAM_TAX_INPUT_MISSING`) rather than guessing tax values.
- **`LIABILITY_FY2526` integration:** `LIABILITY_FY2526` passes exact `tax_at_thresholds` (`50L`, `1Cr`, `2Cr`, `5Cr`) and `capped_15_income` so `RD-SUR-01` and `RD-SUR-02` never become `ORDER_DEPENDENT` in full pipeline runs.

## 4. Known Traps & Design Invariants
1. **Never bypass `_floor_frac_to_dec` cap at marginal relief edges:** Post-rounding (`ROUND_HALF_UP`) can otherwise push `total_basic_tax + surcharge` by `0.01` above `boundary_payable + excess_income`, breaking monotonicity by 1 paisa (`D-SUR-01`).
2. **Finance Act 2Cr/5Cr exclusion proviso (`D-SUR-02`, `OQ-SUR-03`):** Check `total_income - capped_15_income` against every threshold in `L_SURCHARGE_BANDS_BY_REGIME` above `L_CAPPED_15_MAX_RATE`, AND keep uncapped boundary marginal relief across the proviso transition (`TI_excl_capped > 2Cr`/`5Cr`) so payable never jumps discontinuously.
3. **`VDA_115BBH` and `WINNINGS_115BB` are uncapped:** Unlike `STCG_111A`, `LTCG_112A`, `LTCG_112*`, and `DIVIDEND`, section `115BBH` and `115BB` streams attract full `25%` / `37%` surcharge when thresholds are exceeded.

## 5. Top 3 Things for Lead / CA Review
1. **`OQ-SUR-01` (`L_NEW_SURCHARGE_MAX_RATE`):** Confirm FY2025-26 `s.115BAC(1A)` 25% surcharge ceiling above Rs 5 crore (`OFFICIAL_SUMMARY_READ`, bare Finance Act PDF still needs human sign-off).
2. **`OQ-SUR-03` (Dual-threshold proviso marginal relief):** Confirm exact statutory method when `normal > 2Cr` (`+1,000`) combined with `112A > 0` pushes `TI_excl_capped` across `2Cr` while total income is already above `2Cr`.
3. **`OQ-SUR-02` / `OQ-SUR-04` (`RD-SUR-01`, `RD-SUR-02`):** Confirm standalone default heuristics (`ESTIMATE_CAPPED_INCOME_FROM_TAX`, `NORMAL_ON_TOP`) when upstream tax breakdown at boundaries is omitted.
