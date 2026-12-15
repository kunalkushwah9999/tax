# SALEXEMP_FY2526 Changelog

## 0.2.0 (M2 - 2026-12-15, DEV-01)

### Confirmed Step 0 Defect Fixes (with Before/After)
- **F-SAL-01 (Missing parameter fail-closed):**
  - Before (`0.1.0`): `run(doc, params={})` raised unhandled `KeyError: 'supported_period'` / `'max_json_bytes'`.
  - After (`0.2.0`): `_req_param` raises `PackInputError("MISSING_PARAMETER", ...)` caught by `run()` / `run_json()`, returning `status="INPUT_REJECTED"`, `error.code="MISSING_PARAMETER"`.
- **F-SAL-02 (HRA `basic_plus_da > gross` validation):**
  - Before (`0.1.0`): `basic_plus_da="5000.00"` with `gross="1000.00"` and `hra_received="1000.00"` returned `CALCULATED_UNAPPROVED` with `hra_exempt="1000.00"`.
  - After (`0.2.0`): Returns `status="INPUT_REJECTED"`, `error.code="HRA_BASIC_EXCEEDS_GROSS"`. Existing `V01..V14` and all 30 golden cases remain identical (`basic_plus_da <= gross`).
- **F-SAL-03 (Missing Section 8 adapters):**
  - Before (`0.1.0`): No `from_return_input` or `to_ici_part`.
  - After (`0.2.0`): Implemented both pure adapters and verified against real `RETURN_INPUT_V1` examples and `ICI_0_1` validator.
- **F-SAL-04 (Dual ICI validation + M2 exemptions):**
  - Before (`0.1.0`): DUAL golden cases did not validate through `ICI_0_1` (`DUAL` skipped), and LTA/Gratuity/Leave Encashment/Commuted Pension/VRS were unmodelled (`UNKNOWN_FIELD`).
  - After (`0.2.0`): Added parameter-driven s.10(5) LTA, s.10(10) Gratuity, s.10(10AA) Leave Encashment, s.10(10A) Commuted Pension, s.10(10C) VRS, Form 16 breakup validation, and DUAL `ICI_0_1` parity for all 30 golden cases.
- **F-SAL-05 (Multi-employer HRA & overlapping employment dates warning):**
  - Before (`0.1.0`): Multiple employers claiming HRA emitted no check warning.
  - After (`0.2.0`): Emits `MULTI_EMPLOYER_HRA_CHECK` and `OVERLAPPING_EMPLOYMENT_DATES` warnings without failing calculation.

### Added in 0.2.0
- `params/FY2025-26.json` mirrored 1:1 with `rules.json` (plus `sources.json` updated with `SECONDARY_SOURCE` citations for M2).
- Form 16 breakup (`salary_17_1`, `perquisites_17_2`, `profits_in_lieu_17_3`, `tds_deducted`) and employer count test coverage for `1, 2, 5, 20 (max), 21 (limit+1)`.
- Explicit regime-availability breakdown and `SAL-{reg}-REGIME` workings entries.
- 26 new hand-derived M2 scenarios (`40` total), 21 new valid examples (`35` total), 5 new invalid examples (`21` total), `220` seeded trials per property, and `40` killed mutants (`0` surviving).

## 0.1.0 (M1 - DEV-11)
- Initial baseline pack implementing s.16(ia) standard deduction, s.16(iii) professional tax, and s.10(13A)/Rule 2A HRA.
