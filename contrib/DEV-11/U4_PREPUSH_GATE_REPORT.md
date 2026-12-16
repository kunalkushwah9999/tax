# U4 Report - Local Pre-Push Gate (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Built the automated local pre-push verification gate (`integration/prepush.py` + pure `cmd.exe` launcher `integration/prepush.cmd`) with unit tests and a `22`-mutant kill suite:

- **`integration/prepush.py`:** Implements all 6 Stage A pre-push gates in Python stdlib:
  1. `git_clean` (`git status --porcelain`; optional `--allow-dirty` flag for pre-commit smoke checks)
  2. `taxdesk_seal` (`git rev-parse HEAD:taxdesk == d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`)
  3. `dev11_namespace` (`git diff --name-only origin/main...HEAD` enforcing strict `DEV-11` write boundaries: rejects `taxdesk/`, `legacy/`, `ICI_0_1/`, `integration/contract_tests/`, external rulepacks, `web/`, `ops/`, `docs/`, `app/`, `qa/`, `.github/`, `team/`, and root files)
  4. `manifests` (verifies every `MANIFEST.sha256` across all `14` packs, contracts, and `integration/`)
  5. `scan_repo` (`integration/scan_repo.py --base origin/main`)
  6. `run_all_tests` (`integration/run_all_tests.py`, `16/16` suites)
- **`integration/prepush.cmd`:** Pure `cmd.exe` entrypoint (zero PowerShell, ASCII, LF/CRLF-safe) locating Python 3.10+ (`TAXDESK_PYTHON`, standard install paths, `py -3`) and printing `PREPUSH: PASS` / `PREPUSH: FAIL`.
- **`integration/tests/test_prepush.py` (`integration/tests` `26` tests):** Covers allowed vs forbidden paths, failure propagation for all 6 gates, live repo manifest/seal checks, and real `cmd.exe` execution under both LF and CRLF line endings.
- **`integration/tests/check_prepush_mutations.py`:** Plants and kills `22` logic mutants (`22/22`).

## 2. Files Added or Modified

- Added: `integration/prepush.py`, `integration/prepush.cmd`, `integration/tests/test_prepush.py`, `integration/tests/check_prepush_mutations.py`, `contrib/DEV-11/U4_PREPUSH_GATE_REPORT.md`, `contrib/DEV-11/U4_PREPUSH_GATE_HANDOFF.md`.
- Modified: `integration/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `taxdesk/**`, `legacy/**`, `rulepacks/**`, `web/**`, `ops/**`, `docs/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...` / `cmd.exe`) | Result |
|---|---|---|
| Prepush mutation suite | `integration\tests\check_prepush_mutations.py` | `mutants planted: 22, killed: 22` |
| Prepush & integration unit tests | `-m unittest discover -s integration\tests -p "test*.py"` | `Ran 26 tests in 4.495s` -> `OK` |
| Live `cmd.exe` gate | `cmd /d /c integration\prepush.cmd` | `PREPUSH: PASS` (`14/14` manifests, seal, namespace, `scan_repo`, `16/16` suites) |
| Repo scan & seal | `integration\scan_repo.py` & `git rev-parse HEAD:taxdesk` | `scan_repo: CLEAN (0 findings)`; seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` |

## 4. What I Did NOT Do

- Did not wire any server/CI hooks under `.github/` (`DEV-09` boundary).
- Did not alter `taxdesk/` or any pack outside `DEV-11` scope.
