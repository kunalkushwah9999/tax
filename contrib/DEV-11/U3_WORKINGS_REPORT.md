# U3 Report - Explainable Step Workings Model (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Upgraded `ASSEMBLER_FY2526`'s `workings` output (`W-0001..`) so every executed pipeline stage emits machine-readable explainability metadata (`inputs`, `outputs`, cited `parameters` with reading levels, and `pii_redacted: true`) inside the closed `COMPUTE_RESULT_V1` `workingStep` contract without changing a single computed rupee figure:

- **`rulepacks/ASSEMBLER_FY2526/reference_model.py` (`_load_param_catalog`, `_flatten_pack_workings`):**
  - Dynamically loads live parameter metadata (`id`, string `value`, `citations`, `reading_level`) directly from manifest-pinned files across all 6 wired rulepacks (`SALPERQ_FY2526`, `SALEXEMP_FY2526`, `HPOS_FY2526`, `SETOFF_FY2526`, `DEDVIA_FY2526`, `LIABILITY_FY2526`).
  - Threads `explain_ctx` (`salperq_base_total`, per-regime `hpos_by_reg`, `pre_ici`, `post_setoff_ici`) so `DUAL` runs now emit separate ordered `HPOS_FY2526` workings steps for both `NEW` and `OLD` (previously only the last regime's `HPOS` step appeared in `workings`).
  - Preserves 100% of existing scalar `values` keys (and keeps `GOLDEN` / `OPENAPI` numeric totals completely unchanged) while adding standardized `inputs`, `outputs`, `parameters`, and `pii_redacted: true` across all calculated and gate-blocked steps.
- **`rulepacks/ASSEMBLER_FY2526/test_pack.py` (`12` tests):** Added `test_u3_workings_sum_to_totals_no_float_no_pii_and_citations` testing all `30` golden cases and all calculated `examples/valid/*.json` fixtures for step sequencing, mathematical stage-by-stage reconciliation (`SALPERQ -> SALEXEMP -> HPOS -> SETOFF -> [DEDVIA] -> LIABILITY -> by_regime`), zero Python floats, zero PII leakage (DOB/PAN/email checks), non-empty parameter citations, and valid reading levels.
- **`rulepacks/ASSEMBLER_FY2526/check_mutations.py` (`38` mutants):** Added 7 explainability mutants (`32..38`) — all `38` killed cleanly (`38/38`).
- **`contrib/DEV-11/COVERAGE_MATRIX.{md,json}`:** Regenerated `bundle_sha256` cleanly with zero status or rupee shifts (`25/30` golden calc, `2/12` ITR calc).

## 2. Files Added or Modified

- Added: `contrib/DEV-11/U3_WORKINGS_REPORT.md`, `contrib/DEV-11/U3_WORKINGS_HANDOFF.md`.
- Modified: `rulepacks/ASSEMBLER_FY2526/{reference_model.py,SPEC.md,test_pack.py,check_mutations.py,MANIFEST.sha256}`, `contrib/DEV-11/{COVERAGE_MATRIX.md,COVERAGE_MATRIX.json,PROGRESS.md}`.
- Untouched: `rulepacks/_contracts/COMPUTE_RESULT_V1/**`, `rulepacks/_contracts/ICI_0_1/**`, `taxdesk/**`, `legacy/**`, `web/**`, all external developer rulepacks.

## 3. Verification Summary

| Check | Command (`python -I -B ...`) | Result |
|---|---|---|
| `ASSEMBLER_FY2526` unit suite | `-m unittest discover -s rulepacks\ASSEMBLER_FY2526 -p "test*.py"` | `Ran 12 tests in 1.653s` -> `OK` |
| `ASSEMBLER_FY2526` mutants & manifest | `rulepacks\ASSEMBLER_FY2526\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 38, killed: 38`; `manifest OK: 41 file(s)` |
| Coverage matrix check | `integration\engine\coverage_matrix.py --check` | `coverage_matrix OK: golden=25/30 calc, itr=2/12 calc` |
| Full test suite | `integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. What I Did NOT Do

- Did not alter any computed rupee totals, rounding rules, or golden/valid expectations.
- Did not edit `web/**` (`DEV-08` owns UI rendering; `web/src/render.js` already renders `st.values` JSON traces cleanly).
