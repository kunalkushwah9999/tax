# SALEXEMP_FY2526 - Design and Failure-Mode Analysis (M2)

## 1. Architecture and Data Flow

- Pure stdlib module `reference_model.py` loads all legal and operational constants from `rules.json` (mirrored identically in `params/FY2025-26.json`) with zero I/O during computation.
- Pipeline inside `compute()`:
  1. Parameter extraction via `_req_param` (fail-closed `MISSING_PARAMETER`).
  2. Top-level structural, period, act, regime, and depth validation.
  3. Per-employer parsing (`id`, `gross`, `pt`, optional `hra_details`, `lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, `employment_period`), ensuring receipts never exceed gross.
  4. Overlap / multi-employer warning synthesis (`OVERLAPPING_EMPLOYMENT_DATES`, `MULTI_EMPLOYER_HRA_CHECK`).
  5. Taxpayer-level LTA block check and cumulative ceiling allocation (`gratuity` `2000000.00`, `leave_encashment` `2500000.00`, `vrs` `500000.00`).
  6. Regime loop (`NEW`, `OLD`) computing section 10 total, section 16(ia) standard deduction, section 16(iii) professional tax, and `heads.salary.net >= 0.00`, with explicit workings rows `SAL-{reg}-01` and `SAL-{reg}-REGIME`.

## 2. Ten Silent Failure Modes and Test Protections

1. **Missing legal parameter silently falling back to hardcoded default**: `_req_param` raises `MISSING_PARAMETER`; tested by `test_missing_parameter_fails_closed` deleting every parameter key on the exact branch that reads it.
2. **HRA `basic_plus_da` exceeding employer gross salary (`F-SAL-02`)**: rejected with `HRA_BASIC_EXCEEDS_GROSS`; tested by `I17` and mutated by `M13`.
3. **Gratuity POGA `> 6` vs `>= 6` off-by-one**: exact boundary `6` months vs `7` months tested in `V20`/`V21` and killed by `M26`.
4. **Gratuity premature ratio rounding**: `15/26` and `15/30` rounded once after multiplying `last_drawn * eff_years`; cross-checked against `fractions.Fraction` oracle in `220` seeded trials.
5. **Double counting lifetime gratuity / leave / VRS ceilings across multiple employers**: `_apply_cumulative_cap` decrements taxpayer headroom in employer order after deducting prior claims; tested in `V23`/`V24` and killed by `M28`.
6. **Allowing HRA/LTA/PT exemptions under `NEW` regime**: `flags["NEW"]` strictly disables `hra`, `lta`, and `professional_tax` from params; tested in `V13`/`V15`/`V35` and killed by `M05`/`M06`/`M07`.
7. **LTA lump-sum split guess when multiple journeys exceed remaining block slots**: returns `SCOPE_BLOCKED LTA_BLOCK_SPLIT_REQUIRED` instead of guessing; tested in `V18` and killed by `M25`.
8. **Leave encashment during active service treated as exempt**: `on_retirement_or_separation: false` yields `0.00` exempt even for govt employees; tested in `V27` and killed by `M29`.
9. **Trailing newline, leading zero, BOM, or Unicode digits accepted in money fields**: `RE_MONEY` (`\Z`, `fullmatch`) + length cap `max_money_chars` + BOM rejection in `parse_strict_json`; tested in `test_hostile_inputs`.
10. **Negative zero `-0.00` or rounding half-even drift**: `_q()` uses `ROUND_HALF_UP` and normalizes `ZERO`; tested in `V31` (`1/3` of `100000`) and killed by `M21`.
