# CHANGELOG - ICI_0_1

## 0.1.0 - frozen 2026-12-08 (IST) - DEV-04

First frozen version. It elaborates the skeleton of STANDARDS section 5; every key of the skeleton is kept with the same name and meaning. Decisions taken by the contract owner (each can be reversed only through an ADR):

1. **Two document kinds.** The skeleton is the SINGLE document. The DUAL document (`by_regime` with `NEW` and `OLD`, period/taxpayer/credits shared) is the input shape that the task for `LIABILITY_FY2526` asks for. Exactly one of `regime` / `by_regime`.
2. **Age categories** are `BELOW_60`, `SENIOR`, `SUPER_SENIOR` (the skeleton showed only `BELOW_60`). The category is derived from `dob` and the last day of the period with the preceding-day attainment rule, and the validator rejects a mismatch.
3. **Sign policy.** Only the three loss fields (`house_property.net`, `business_profession.net`, `business_profession.speculative_net`) may be negative; everything else is non-negative.
4. **Heads before or after set-off.** Negative loss fields mean "before inter-head set-off". Such a document is valid with warning `SET_OFF_PENDING`; consumers without set-off logic return `SCOPE_BLOCKED`. Negative plus a non-empty `set_off.applied` is an error. The owner of set-off is open question 1.
5. **Buckets per head.** `capital_gains.special` accepts `STCG_111A, LTCG_112A, LTCG_112_NO_INDEX, LTCG_112_INDEXED_OPTION, VDA_115BBH`; `other_sources.special` accepts `WINNINGS_115BB`; each bucket at most once per list.
6. **Deductions.** `chapter_via_allowed` may not exceed the sum of `by_section`; a lower total only warns. A guard warns about non-zero new-regime amounts outside the allowed list (never changes a number).
7. **No free keys.** Unknown keys are errors everywhere so that a typo can never silently become zero. `set_off` map names are `UPPER_SNAKE` but their vocabulary is not frozen.
8. **Periods.** `ITA_1961` and `ITA_2025` shapes are both accepted structurally; Sprint 1 packs build only `ITA_1961` FY 2025-26.
9. **Parameters live in the schema file.** Enumerations and legal parameters (age thresholds, attainment rule, allowed new-regime sections, signed fields, bucket lists) are in `ici.schema.json` under `x-parameters` with `effective_from`, `effective_to`, `source`; `reference_model.py` reads them at import time, so no legal constant is hard-coded in code.
10. **Findings are data, not exceptions.** `validate` never raises on content; only a non-object passed to `compute` raises `PackInputError`.

Delivered: `ici.schema.json`, `SPEC.md`, `reference_model.py`, `test_pack.py`, `check_mutations.py`, `mutation_results.json`, 17 valid and 22 invalid examples, `scenarios.json`, `sources.json`, `OPEN_QUESTIONS.md`, `README.md`, `pack.json`, `MANIFEST.sha256`.
