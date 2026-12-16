# U0.1 Report - Wire SALPERQ_FY2526 (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Wired `rulepacks/SALPERQ_FY2526` (`v0.1.0`, owned by `DEV-01`, verified read-only via 7-gate `pack_intake.py -> PASS`) ahead of `SALEXEMP_FY2526` in the Stage A TaxDesk pipeline (`RETURN_INPUT_V1 -> SALPERQ_FY2526 -> SALEXEMP_FY2526 + HPOS_FY2526 -> SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526 -> COMPUTE_RESULT_V1`):

- **`integration/engine/config.json`:** Registered `rulepacks/SALPERQ_FY2526` at `stage: "HEAD"`, `order_index: 0` (renumbering `SALEXEMP`, `HPOS`, `SETOFF`, `DEDVIA`, `LIABILITY` contiguously `1..5`).
- **`rulepacks/ASSEMBLER_FY2526/` (`38` manifest files):**
  - Updated `rules.json` `R-ASM-04` (`pipeline_pack_order`, `pack_relative_dirs`) and `reference_model.py` (`_mods`, `_build_salperq_input`, `_build_salexemp_input`, `_run_salexemp_stage`, `_flatten_pack_workings`, `_evaluate_salperq_order_dependent`).
  - Automatically runs `SALPERQ_FY2526.from_return_input()` on every `RETURN_INPUT_V1` call (catching s.17(2)(vii) employer NPS/retirement excess above `750000.00` without mutating existing `< 750000.00` golden cases), supports optional wrapper `salary_perquisites[]` (`free_meals`, `gift_vouchers`, `rpf`, `superannuation`, `other_perquisites`, `esop_or_rsu_claimed`), splits `SALEXEMP` cleanly per regime when `NEW` vs `OLD` meal exemptions differ while merging into one `COMPUTE_RESULT_V1` pack envelope, and propagates `SALPERQ` `order_dependent` (`ADR-011`) through `SALEXEMP -> SETOFF -> DEDVIA -> LIABILITY` into `open_questions[]` (`OQ-PERQ-NEW`, `OQ-PERQ-OLD`).
  - Added hand-derived scenarios `V-ASM-17`, `V-ASM-18`, `V-ASM-19`, valid examples `V13`..`V15`, `Fraction` oracle property test, hostile `salary_perquisites` tests, and `3` new semantic mutants (`27..29`).
- **`rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/` (`58` manifest files):** Extended the un-frozen `v1.1` additive draft (`salary_perquisites_ext`) with `rpf_contribution`, `superannuation_contribution`, `free_meals`, `gift_vouchers`, `other_perquisites`, `has_accretion_17_2_viia`, and `esop_or_rsu_claimed` while leaving `v1.0` closed and untouched.
- **`integration/engine/` & `integration/platform/` (`37` manifest files):** Updated `test_engine.py` (`6` packs) and `test_pack_intake.py` (`old_pipe + 1` dynamic insertion), and added live TCP `/api/v1/compute` regression assertions in `test_platform.py` for `V13` (`179400.00` OLD) and `V14` (`99680.00` NEW + `OQ-PERQ-NEW`).

## 2. Files Added or Modified

- Added: `rulepacks/ASSEMBLER_FY2526/examples/valid/V13_salperq_nps_excess_17_2_vii.json`, `V14_salperq_meals_gifts_adr011.json`, `V15_scope_blocked_salperq_esop.json`, `contrib/DEV-11/U0_SALPERQ_REPORT.md`, `contrib/DEV-11/U0_SALPERQ_HANDOFF.md`.
- Modified (all inside `DEV-11` paths): `integration/engine/config.json`, `integration/engine/test_engine.py`, `integration/engine/test_pack_intake.py`, `integration/platform/test_platform.py`, `integration/MANIFEST.sha256`, `rulepacks/ASSEMBLER_FY2526/{SPEC.md,DESIGN.md,rules.json,reference_model.py,scenarios.json,test_pack.py,check_mutations.py,MANIFEST.sha256}`, `rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/{PROPOSAL.md,proposal_validator.py,test_v1_1_proposal.py}`, `rulepacks/_contracts/RETURN_INPUT_V1/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `rulepacks/SALPERQ_FY2526/**`, `taxdesk/**`, `legacy/**`, `rulepacks/_contracts/ICI_0_1/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...`) | Result |
|---|---|---|
| `SALPERQ_FY2526` intake | `integration\engine\pack_intake.py rulepacks\SALPERQ_FY2526` | `PACK INTAKE: SALPERQ_FY2526 -> PASS` (7/7 gates, `41` files) |
| `SALPERQ_FY2526` tests & mutants | `-m unittest discover -s rulepacks\SALPERQ_FY2526 -p "test*.py"` & `check_mutations.py` | `Ran 9 tests ... OK`; `mutants planted: 25, killed: 25` |
| Full test suite | `integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` (`260` tests) |
| `ASSEMBLER_FY2526` mutants & manifest | `rulepacks\ASSEMBLER_FY2526\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 29, killed: 29`; `manifest OK: 38 file(s)` |
| `RETURN_INPUT_V1` mutants & manifest | `rulepacks\_contracts\RETURN_INPUT_V1\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 29, killed: 29`; `manifest OK` (`58` files) |
| `integration/engine` mutants | `integration\engine\check_mutations.py` & `check_pack_intake_mutations.py` | `mutants planted: 22, killed: 22`; `mutants planted: 23, killed: 23` |
| `integration/platform` mutants & manifest | `integration\platform\check_mutations.py` & `integration\make_manifest.py --dir integration --check` | `mutants planted: 24, killed: 24`; `manifest OK: 37 file(s)` |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. Hand-Derived Vectors Added

- `V-ASM-17` (`V13`): Base `1200000.00`, `basic_plus_da = 1000000.00`, `employer_nps_80ccd2 = 900000.00` -> s.17(2)(vii) excess `150000.00` -> gross `1350000.00` -> `NEW` `total_tax = "0.00"` (87A rebate on `1135000.00`), `OLD` `total_tax = "179400.00"` (`1200000.00` TI).
- `V-ASM-18` (`V14`): Base `1500000.00` + `free_meals` (100 meals, cost `10000.00`, rec `2000.00`) + non-cash `gift_vouchers = "6000.00"` -> `NEW` `99680.00` (alt `98120.00` in `OQ-PERQ-NEW`), `OLD` `260210.00` (alt `258650.00` in `OQ-PERQ-OLD`).
- `V-ASM-19` (`V15`): `esop_or_rsu_claimed: true` -> `SCOPE_BLOCKED` `ESOP_RSU_USE_ESOP_PACK`.

## 5. What I Did NOT Do

- Did not modify `rulepacks/SALPERQ_FY2526/**` or `RETURN_INPUT_V1` `1.0` schema (per `R18` / `T6`; `v1.1` stays draft under `proposals/v1_1/`).
- Did not wire `SALEXEMP` M2 extended schedules, `HPOS` M3 `unmodelled_category` updates, or write `INTAKE_DEDVIA_FY2526.md` yet — those are the next U0 commits (one commit per pack).
- Did not obtain independent CA approval (`0/30` golden, `0/12` ITR).
