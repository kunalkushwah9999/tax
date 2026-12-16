# U0.4 Report - DEDVIA_FY2526 M2 Intake Audit (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Done

Completed `U0.4` by running the read-only `integration/engine/pack_intake.py` gate and standalone pack verification on `rulepacks/DEDVIA_FY2526` (`v0.2.0` M2, owned by `DEV-01`) and recording the exact failure output without editing `rulepacks/DEDVIA_FY2526/**` and without wiring M2 `80EEB` features:

- Created `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md` with verbatim `pack_intake.py` JSON + table output (`overall_ok: false`, exit `1`), passing pack test/mutant/manifest results (`235` tests OK, `115/115` mutants killed, `44` manifest files OK), and exact failure root causes (`5_NO_FLOAT_OR_NET_EXEC` + `6_RUN_HOSTILE_INPUTS`).
- Preserved `rulepacks/DEDVIA_FY2526/**` byte-for-byte untouched.

## 2. Files Added or Modified

- Added: `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md`, `contrib/DEV-11/U0_DEDVIA_INTAKE_REPORT.md`, `contrib/DEV-11/U0_DEDVIA_INTAKE_HANDOFF.md`.
- Modified: `contrib/DEV-11/PROGRESS.md`.
- Untouched: `rulepacks/DEDVIA_FY2526/**`, `taxdesk/**`, `legacy/**`, `rulepacks/_contracts/ICI_0_1/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...`) | Result |
|---|---|---|
| `DEDVIA_FY2526` intake gate | `integration\engine\pack_intake.py rulepacks\DEDVIA_FY2526` | Exit `1` (`FAIL`: `5_NO_FLOAT_OR_NET_EXEC`, `6_RUN_HOSTILE_INPUTS`; expected per `U0.4`) |
| `DEDVIA_FY2526` unit suite | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 235 tests in 6.235s` -> `OK` |
| `DEDVIA_FY2526` mutants & manifest | `rulepacks\DEDVIA_FY2526\check_mutations.py` & `make_manifest.py --check` | `mutants planted: 115, killed: 115`; `manifest OK: 44 file(s)` |
| Full test suite | `integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. What I Did NOT Do

- Did not edit `rulepacks/DEDVIA_FY2526/**` (`R18` / `F-A`).
- Did not wire `DEDVIA_FY2526` M2 `80EEB` while intake gate `5` and `6` fail.
