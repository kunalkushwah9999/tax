# DEV-11 S1.4 Report: `PACK_MANIFEST_V1` Contract

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Contract Directory:** `rulepacks/_contracts/PACK_MANIFEST_V1/`
- **Also Updated (`S1.0` fix):** `integration/scan_repo.py` (`HASH_CONTEXT_RE` fixed so underscore-joined hash keys such as `bundle_sha256` and `entrypoint_sha256` match hash context cleanly instead of using word-boundary `\b`), `integration/MANIFEST.sha256` rebuilt & verified (`9` files OK, `30/30` mutants killed)
- **Status:** `DRAFT_UNAPPROVED` (0 of 30 golden cases and 0 of 12 ITR-form cases independently CA approved; all 8 claim flags strictly `false`)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Deliverables Built (`PACK_MANIFEST_V1`: 43 files + MANIFEST.sha256)

- Documentation & Metadata: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `pack.json`, `sources.json`
- Schema & Verifier: `pack_manifest.schema.json` (with `x-parameters`), `reference_model.py` (`parse_strict_json`, `compute_bundle_sha256`, `validate`, `validate_json`, `verify_repo_bindings`, `build_entry_from_dir`, `to_openapi_pack_manifest`, `to_compute_result_manifest`, `run`, `run_json`), `make_manifest.py`
- Vectors & Tests: `scenarios.json` (12 hand-derived scenarios), `examples/valid/V01..V12` (12 valid fixtures), `examples/invalid/I01..I18` (18 invalid fixtures), `test_pack.py` (7 test methods including tempdir file-tamper / unpinned-file / `pack.json` drift / claim-elevation traps, OpenAPI & compute-result projections, 30 seeded order-swap trials, and live repo verification across `ICI_0_1`, `RETURN_INPUT_V1`, `COMPUTE_RESULT_V1`, `ICI_0_1_1`, `SETOFF_FY2526`, and `DEDVIA_FY2526`), `check_mutations.py` (26 single-change mutants)

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `PACK_MANIFEST_V1` unit/tamper/live tests | `-m unittest discover -s rulepacks\_contracts\PACK_MANIFEST_V1 -p "test*.py"` | `Ran 7 tests in 0.170s`, `OK` |
| `PACK_MANIFEST_V1` mutation harness | `rulepacks\_contracts\PACK_MANIFEST_V1\check_mutations.py` | `mutants planted: 26, killed: 26` |
| Manifest generate & verify (local & central) | `make_manifest.py --check` & `integration\make_manifest.py --dir ... --check` | `manifest OK: 43 file(s)` (both tools) |
| `integration` tool tests + mutations | `unittest discover -s integration\tests` & `check_mutations.py` & `make_manifest.py --check` | `Ran 20 tests in 1.390s, OK`; `mutants planted: 30, killed: 30`; `9 file(s) OK` |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |
| `RETURN_INPUT_V1` tests | `-m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"` | `Ran 6 tests in 0.039s`, `OK` |
| `COMPUTE_RESULT_V1` tests | `-m unittest discover -s rulepacks\_contracts\COMPUTE_RESULT_V1 -p "test*.py"` | `Ran 7 tests in 0.123s`, `OK` |
| `ICI_0_1_1` tests | `-m unittest discover -s rulepacks\_contracts\ICI_0_1_1 -p "test*.py"` | `Ran 8 tests in 0.057s`, `OK` |
| `ICI_0_1` tests (frozen) | `-m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | `Ran 51 tests in 0.277s`, `OK` |
| `DEDVIA_FY2526` tests | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 211 tests in 2.285s`, `OK` |
| `SETOFF_FY2526` tests | `rulepacks\SETOFF_FY2526\test_pack.py` | `TESTS: passed 164/164` (`p95 0.678 ms` single-thread compute only; NOT VM claim) |

## 3. Gaps & What I Did NOT Do

- See `rulepacks/_contracts/PACK_MANIFEST_V1/GAPS.md` (`G-PM-01`..`G-PM-04`).
- **What I did NOT do:**
  - Did NOT run synthetic OS symlink creation tests (Windows sandbox lacks `SeCreateSymbolicLinkPrivilege`).
  - Did NOT pin scratch `HPOS_FY2526` or `LIABILITY_FY2526` into a repository startup manifest before their `S2` promotion into `rulepacks/`.
  - Did NOT modify `taxdesk/`, `app/`, `qa/`, or frozen `rulepacks/_contracts/ICI_0_1/`.
