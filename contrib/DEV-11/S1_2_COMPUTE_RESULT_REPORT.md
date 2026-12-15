# DEV-11 S1.2 Report: `COMPUTE_RESULT_V1` Contract

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Contract Directory:** `rulepacks/_contracts/COMPUTE_RESULT_V1/`
- **Status:** `DRAFT_UNAPPROVED` (0 of 30 golden cases and 0 of 12 ITR-form cases independently CA approved; all 8 claim flags strictly `false`)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Deliverables Built (49 files + MANIFEST.sha256)

- Documentation & Metadata: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `pack.json`, `sources.json`
- Schema & Reference Validator: `compute_result.schema.json` (with `x-parameters`), `reference_model.py` (`parse_strict_json`, `validate`, `validate_json`, `to_openapi_compute_result`, `run`, `run_json`), `make_manifest.py`
- Vectors & Tests: `scenarios.json` (14 hand-derived vectors), `examples/valid/V01..V14` (14 valid fixtures), `examples/invalid/I01..I22` (22 invalid fixtures), `test_pack.py` (7 test methods including Fraction oracle, hostile JSON/Python attacks, OpenAPI projection, 40-trial seeded property tests, and live `DEDVIA_FY2526` + `SETOFF_FY2526` envelope compatibility), `check_mutations.py` (32 non-equivalent single-change mutants)

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `COMPUTE_RESULT_V1` unit/oracle/hostile tests | `-m unittest discover -s rulepacks\_contracts\COMPUTE_RESULT_V1 -p "test*.py"` | `Ran 7 tests in 0.124s`, `OK` (14 valid, 22 invalid, 14 scenarios, 40 seeded trials, live `DEDVIA`+`SETOFF`) |
| `COMPUTE_RESULT_V1` mutation harness | `rulepacks\_contracts\COMPUTE_RESULT_V1\check_mutations.py` | `mutants planted: 32, killed: 32` |
| Manifest generate & verify (local) | `rulepacks\_contracts\COMPUTE_RESULT_V1\make_manifest.py --check` | `manifest OK: 49 file(s)` |
| Manifest verify (central tool) | `integration\make_manifest.py --dir rulepacks\_contracts\COMPUTE_RESULT_V1 --check` | `manifest OK: 49 file(s)` |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |
| `integration` tests | `-m unittest discover -s integration\tests -p "test*.py"` | `Ran 20 tests in 1.427s`, `OK` |
| `RETURN_INPUT_V1` tests | `-m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"` | `Ran 6 tests in 0.040s`, `OK` |
| `ICI_0_1` tests | `-m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | `Ran 51 tests in 0.277s`, `OK` |
| `DEDVIA_FY2526` tests | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 211 tests in 2.318s`, `OK` |
| `SETOFF_FY2526` tests | `rulepacks\SETOFF_FY2526\test_pack.py` | `TESTS: passed 164/164` (`p95 0.673 ms` single-thread compute only; NOT VM claim) |
| `app` baseline suite | `app\tests\run_all.py` | `passed=127 failed=1 errors=0 skipped=53 total=181` (known `T-HYG-03` + `SKIPPED_NO_JDK`) |

## 3. Key Contract & Interop Findings Grounded

- **Real pack envelope alignment:** Directly observed all 4 upstream packs (`DEDVIA_FY2526`, `SETOFF_FY2526`, scratch `HPOS_FY2526`, scratch `LIABILITY_FY2526`) emit the exact 7 top-level keys (`pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`), with `workings` varying between `dict` (`DEDVIA`/`SETOFF`) and `list` (`HPOS`/`LIABILITY`), and `results: null` when `HPOS`/`LIABILITY` hit `SCOPE_BLOCKED`.
- **OpenAPI boundary safety:** `to_openapi_compute_result()` converts `results: null` to `{"_scope_blocked_results_null": true}` so `app/api/openapi.json` `Envelope.results` (`type: object`) does not fail with `ENGINE_CONTRACT_VIOLATION` when upstream packs block.
- **R16 belated filer protection:** Enforced structurally (`recommendation_suppressed: true`, `cheaper_regime: null`, `difference_rupees: null`, `suppression_reason: "BELATED_REGIME_CHOICE_NEEDS_CA"`) and textually (`banned_belated_phrases` scan across `comparison.summary_lines`).

## 4. Gaps & What I Did NOT Do

- See `rulepacks/_contracts/COMPUTE_RESULT_V1/GAPS.md` (`G-CR-01`..`G-CR-04`).
- **What I did NOT do:**
  - Did NOT wire `HPOS_FY2526`, `LIABILITY_FY2526`, or the S3 pipeline orchestrator (`S2`/`S3` scope).
  - Did NOT modify `taxdesk/`, `app/`, `qa/`, `docs/security/`, or `rulepacks/_contracts/ICI_0_1/`.
  - Did NOT obtain independent CA sign-off or measure performance on the Oracle VM.
