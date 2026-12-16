# U0.3 Report - Re-Intake & Wire HPOS_FY2526 M3 (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Re-verified `rulepacks/HPOS_FY2526` (`v0.3.0` M3, owned by `DEV-01`, `pack_intake.py -> PASS`) and wired remaining M3 capabilities into `ASSEMBLER_FY2526`, `RETURN_INPUT_V1/proposals/v1_1/`, and live TCP API regression tests without modifying `rulepacks/HPOS_FY2526/**`:

- **`rulepacks/ASSEMBLER_FY2526/` (`41` manifest files):**
  - Added optional `"other_sources_unmodelled_category"` (`"OTHER" | "WINNINGS_115BBJ_ONLINE_GAMING" | "IMMOVABLE_PROPERTY_GIFT"`) in `_extract_request()`, `_clean_os_block()`, and `_assemble_return_input()`, rejecting invalid enums/types or combinations with direct `ici` fail-closed.
  - Confirmed M3 2-self-occupied aggregate `200000.00` ceiling, unpaid municipal taxes, and `dividend_interest_expense` forwarding from `RETURN_INPUT_V1`.
  - Added hand-derived scenarios `V-ASM-21` (`V17_hpos_m3_two_sop_aggregate_200k.json`) and `V-ASM-22` (`V18_scope_blocked_hpos_unmodelled_osrc.json`), hostile wrapper tests, and mutant `31_skip_hpos_unmodelled_cat` (`31` mutants total).
- **`rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/` (`58` manifest files):** Extended un-frozen `other_sources_ext` draft with `unmodelled_category` enum validation (`OTHER`, `WINNINGS_115BBJ_ONLINE_GAMING`, `IMMOVABLE_PROPERTY_GIFT`).
- **`integration/platform/test_platform.py` (`integration/` `37` manifest files):** Added live TCP `POST /api/v1/compute` regression check for `V17` (`97500.00` NEW, `195000.00` OLD).

## 2. Files Added or Modified

- Added: `rulepacks/ASSEMBLER_FY2526/examples/valid/V17_hpos_m3_two_sop_aggregate_200k.json`, `rulepacks/ASSEMBLER_FY2526/examples/valid/V18_scope_blocked_hpos_unmodelled_osrc.json`, `contrib/DEV-11/U0_HPOS_REPORT.md`, `contrib/DEV-11/U0_HPOS_HANDOFF.md`.
- Modified: `rulepacks/ASSEMBLER_FY2526/{SPEC.md,reference_model.py,scenarios.json,test_pack.py,check_mutations.py,MANIFEST.sha256}`, `rulepacks/_contracts/RETURN_INPUT_V1/proposals/v1_1/{PROPOSAL.md,proposal_validator.py,test_v1_1_proposal.py}`, `rulepacks/_contracts/RETURN_INPUT_V1/MANIFEST.sha256`, `integration/platform/test_platform.py`, `integration/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `rulepacks/HPOS_FY2526/**`, `taxdesk/**`, `legacy/**`, `rulepacks/_contracts/ICI_0_1/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...`) | Result |
|---|---|---|
| `HPOS_FY2526` tests & mutants | `rulepacks\HPOS_FY2526\check_mutations.py` & `-m unittest discover -s rulepacks\HPOS_FY2526 -p "test*.py"` | `baseline tests run: 118, failures 0, errors 0`; `mutants planted: 47, killed: 47` |
| `ASSEMBLER_FY2526` mutants & manifest | `rulepacks\ASSEMBLER_FY2526\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 31, killed: 31`; `manifest OK: 41 file(s)` |
| `RETURN_INPUT_V1` v1.1 & mutants & manifest | `-m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1\proposals\v1_1 -p "test*.py"`, `check_mutations.py`, `make_manifest.py --check` | `Ran 2 tests ... OK`; `mutants planted: 29, killed: 29`; `manifest OK` (`58` files) |
| Full test suite | `integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. Hand-Derived Vectors Added

- `V-ASM-21` (`V17`): Salary `1500000.00` + two `SELF_OCCUPIED` properties (`SOP_1` int `150000.00`, `SOP_2` int `120000.00`). `NEW`: SOP interest disallowed -> net `1425000.00` = TI -> slab `93750` + 4% `3750` = `97500.00`. `OLD`: aggregate SOP cap `200000.00` -> HP `-200000.00` (`loss_carry_forward_candidate = 0.00`) -> GTI `1250000.00` -> slab `187500` + 4% `7500` = `195000.00`.
- `V-ASM-22` (`V18`): Wrapper `other_sources.has_unmodelled_receipts = true` + `other_sources_unmodelled_category = "WINNINGS_115BBJ_ONLINE_GAMING"` -> `SCOPE_BLOCKED` (`UNMODELLED_OTHER_SOURCES`, reason includes `WINNINGS_115BBJ_ONLINE_GAMING deferred to OSRC developer pack`).

## 5. What I Did NOT Do

- Did not edit `rulepacks/HPOS_FY2526/**` or frozen `RETURN_INPUT_V1` `1.0` schema (`R18` / `T6`).
- Did not yet complete `U0.4` (`contrib/DEV-11/INTAKE_DEDVIA_FY2526.md`) — that is the immediate next commit.
