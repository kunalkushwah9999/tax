# U0.2 Report - Re-Intake & Wire SALEXEMP_FY2526 M2 (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Re-verified `rulepacks/SALEXEMP_FY2526` (`v0.2.0` M2, owned by `DEV-01`, `pack_intake.py -> PASS`) and updated `ASSEMBLER_FY2526` + `RETURN_INPUT_V1/proposals/v1_1/` + API regression tests to support the new M2 salary exemption schedules without touching `rulepacks/SALEXEMP_FY2526/**`:

- **`rulepacks/ASSEMBLER_FY2526/` (`39` manifest files):**
  - Added optional `"salary_exemptions"` list in `_extract_request()` / `_index_salexemp_override()` forwarding `lta_details`, `gratuity_details`, `leave_encashment_details`, `commuted_pension_details`, `vrs_details`, `form16_details`, and `employment_period` per employer `id` into `SALEXEMP_FY2526` (and into `SALPERQ` ADR-011 alternative recomputation).
  - Updated `_build_salexemp_input()` so scalar `lta_claimed` / `other_exemptions` only trigger `has_unmodelled_exemptions_or_perquisites` when detailed `lta_details` / retirement schedules are absent.
  - Updated `_flatten_pack_workings()` for `SALEXEMP_FY2526` to surface `lta_exempt`, `gratuity_exempt`, `leave_encashment_exempt`, `commuted_pension_exempt`, `vrs_exempt`, `total_s10_exempt`, and `gross_after_exemptions`.
  - Added hand-derived scenario `V-ASM-20` (`V16_salexemp_m2_lta_gratuity_form16.json`), hostile `salary_exemptions` unit tests, and mutant `30_skip_salexemp_m2_forward` (`30` mutants total).
- **`rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/` (`58` manifest files):** Added un-frozen `v1.1` additive block `salary_exemptions_ext` covering all `7` M2 `SALEXEMP_FY2526` schedules with strict money/date/enum/bool checks.
- **`integration/platform/test_platform.py`:** Added live TCP `POST /api/v1/compute` regression test for `V16` (`67600.00` NEW, `192500.00` OLD).

## 2. Files Added or Modified

- Added: `rulepacks/ASSEMBLER_FY2526/examples/valid/V16_salexemp_m2_lta_gratuity_form16.json`, `contrib/DEV-11/U0_SALEXEMP_REPORT.md`, `contrib/DEV-11/U0_SALEXEMP_HANDOFF.md`.
- Modified: `rulepacks/ASSEMBLER_FY2526/{SPEC.md,reference_model.py,scenarios.json,test_pack.py,check_mutations.py,MANIFEST.sha256}`, `rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/{PROPOSAL.md,proposal_validator.py,test_v1_1_proposal.py}`, `rulepacks/_contracts/RETURN_INPUT_V1/MANIFEST.sha256`, `integration/platform/test_platform.py`, `integration/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `rulepacks/SALEXEMP_FY2526/**`, `taxdesk/**`, `legacy/**`, `rulepacks/_contracts/ICI_0_1/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...`) | Result |
|---|---|---|
| `SALEXEMP_FY2526` intake | `integration\engine\pack_intake.py rulepacks\SALEXEMP_FY2526` | `PACK INTAKE: SALEXEMP_FY2526 -> PASS` (7/7 gates, `71` files) |
| `SALEXEMP_FY2526` tests & mutants | `-m unittest discover -s rulepacks\SALEXEMP_FY2526 -p "test*.py"` & `check_mutations.py` | `Ran 10 tests ... OK`; `mutants planted: 40, killed: 40` |
| `ASSEMBLER_FY2526` mutants & manifest | `rulepacks\ASSEMBLER_FY2526\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 30, killed: 30`; `manifest OK: 39 file(s)` |
| `RETURN_INPUT_V1` mutants & manifest | `rulepacks\_contracts\RETURN_INPUT_V1\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 29, killed: 29`; `manifest OK` (`58` files) |
| Full test suite | `integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` (`260` tests) |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. Hand-Derived Vector Added

- `V-ASM-20` (`V16`): Gross `2000000.00` + `LTA` (`60000`/`55000`/`48000` -> `48000.00` OLD only) + `COVERED_POGA` gratuity (`10y7m` -> `11y * 104000 * 15/26 = 660000.00` BOTH). `NEW`: `TI = 1265000.00` -> slab `69750` with `87A` marginal relief `4750` -> `65000 + 4% = 67600.00`. `OLD`: `TI = 1242000.00` -> `185100 + 4% = 192504 -> 192500.00`.

## 5. What I Did NOT Do

- Did not edit `rulepacks/SALEXEMP_FY2526/**` or `RETURN_INPUT_V1` `1.0` schema (`R18` / `T6`).
- Did not yet run `U0.3` (`HPOS_FY2526` M3 wiring check) or write `U0.4` (`INTAKE_DEDVIA_FY2526.md`) — those are next.
