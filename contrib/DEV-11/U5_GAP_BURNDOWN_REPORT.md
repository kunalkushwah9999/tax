# U5 Report - Known-Gap Burn-Down (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. H/M Gaps Fixed Inside `DEV-11` Boundaries

1. **`G-INT-02` [M] (`integration/scan_repo.py`):**
   - Tightened secret scanning: extended `ASSIGNMENT_RE` down to `6`-character values plus `signing_key`, `master_key`, `encryption_key`, `passphrase`, and `auth_token`; added `Bearer` and `Basic` credential detection; restricted hex hash context exemptions to the same line and base64 exemptions to explicit SRI/integrity patterns (`M31`, `M32` added to `integration/tests/check_mutations.py`; updated `integration/GAPS.md`).
2. **`G-ENG-01` [M] (`integration/engine/pack_intake.py`):**
   - Fixed Gate 6 (`6_RUN_HOSTILE_INPUTS`) so `examples/invalid/*.json` fixtures with raw-text duplicate JSON keys are detected via `_parse_json_strict` and routed through `reference_model.run_json()` (or flagged explicitly when `run_json` is absent) instead of being silently collapsed by dict parsing (`24/24` intake mutants killed).
3. **`G-ENG-02` & `G-PLT-01` [M] (`integration/engine/worker.py`, `integration/platform/server.py`):**
   - Replaced unread `stderr=subprocess.PIPE` in `EngineWorkerClient` with `stderr=subprocess.DEVNULL` to eliminate OS stderr buffer deadlock hazards, and changed `create_server(..., warm_workers=True)` default so pooled `ENGINE_PROTOCOL_V1` subprocesses warm before serving concurrent loopback load tests (eliminating intermittent startup `503 OVERLOADED`).
4. **`integration/tests/test_prepush.py` isolation fix:** Made `PrepushGateTests` self-contained inside isolated `check_mutations.py` temp copies (`32/32` integration mutants killed).

## 2. Out-of-Scope H/M Gaps & Proposal Files (`contrib/DEV-11/PROPOSALS/`)

- **`DEV01_DEDVIA_INTAKE_AND_M2_FIX.md`:** Concrete fix list for `DEV-01` (`DEDVIA_FY2526` `# not money` annotations + `run_json` entrypoint) to unblock M2 (`80EEB`) intake.
- **`EXTERNAL_H_M_GAPS_DEV07_DEV09_DEV06.md`:** Proposals for `docs/security/` Windows CRLF/symlink/`verify_source_claims.py` (`DEV-07`), `qa/tests` Windows `taskkill` hang & path separator checks (`DEV-09`), JDK 21 CI setup (`DEV-06`/`app/`), CA review signoff (`taxdesk/` `0/30` + `0/12`), and pending M2/M3 rulepacks (`DEV-02..05`).
- Updated `contrib/DEV-11/SELF_AUDIT.md` with Session 2 `U5` re-check entries while preserving historical `SNAPSHOT_NOT_EXPECTED_VALUE` tables.

## 3. Files Added or Modified

- Added: `contrib/DEV-11/PROPOSALS/DEV01_DEDVIA_INTAKE_AND_M2_FIX.md`, `contrib/DEV-11/PROPOSALS/EXTERNAL_H_M_GAPS_DEV07_DEV09_DEV06.md`, `contrib/DEV-11/U5_GAP_BURNDOWN_REPORT.md`, `contrib/DEV-11/U5_GAP_BURNDOWN_HANDOFF.md`.
- Modified: `integration/{scan_repo.py,GAPS.md,MANIFEST.sha256}`, `integration/tests/{test_scan_repo.py,test_prepush.py,check_mutations.py}`, `integration/engine/{pack_intake.py,test_pack_intake.py,check_pack_intake_mutations.py,worker.py}`, `integration/platform/server.py`, `contrib/DEV-11/{SELF_AUDIT.md,PROGRESS.md}`.
- Untouched: `taxdesk/**`, `legacy/**`, `rulepacks/_contracts/ICI_0_1/**`, `web/**`, `ops/**`, `docs/**`, `qa/**`, all external developer rulepacks.

## 4. Verification Summary

| Check | Command (`python -I -B ...` / `cmd.exe`) | Result |
|---|---|---|
| Integration scan & manifest mutants | `integration\tests\check_mutations.py` | `mutants planted: 32, killed: 32` |
| Pack intake mutants | `integration\engine\check_pack_intake_mutations.py` | `mutants planted: 24, killed: 24` |
| Engine worker mutants | `integration\engine\check_mutations.py` | `mutants planted: 22, killed: 22` |
| Platform HTTP/auth mutants | `integration\platform\check_mutations.py` | `mutants planted: 24, killed: 24` |
| Full prepush gate | `cmd /d /c integration\prepush.cmd` | `PREPUSH: PASS` (`16/16` suites, `scan_repo: CLEAN`, `14/14` manifests, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`) |

## 5. What I Did NOT Do

- Did not edit any file outside `DEV-11` write boundaries (`R18` / `F-A` / `F-C`).
- Did not alter tax rules or claim flags (`all false`).
