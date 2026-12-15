# S7 Report - Privacy, Ops Templates, Cross-Contract Matrix & Proposals (`DEV-11`)

Date: 2026-12-15   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; privacy policies marked **DRAFT - needs lawyer review**; ops configs marked **UNTESTED_ON_TARGET**).

## 1. Deliverables Built & Updated

1. **DPDP Privacy Documentation (`docs/privacy/`, `7` manifest files + `MANIFEST.sha256`):**
   - Every policy file (`SPEC.md`, `PRIVACY_NOTICE.md`, `CONSENT_AND_RIGHTS.md`, `RETENTION_POLICY.md`, `BREACH_RESPONSE.md`) carries explicit `"DRAFT - needs lawyer review"` notices.
   - `retention_params.json` configures parameterized retention schedules (`8y` default, `10y` alternative) aligned with `integration/platform/` DPDP consent/export/erasure endpoints.
2. **Operations Runbook & Templates (`ops/`, `13` manifest files + `MANIFEST.sha256`):**
   - `README.md`, `oracle_vm_checklist.md`, `nginx_taxdesk.conf.template`, `systemd/taxdesk-api.service`, `systemd/taxdesk-engine.service`, `backup_restore_drill.sh`, `audit_anchor_push.sh`, `logrotate_taxdesk.conf`, `ROLLBACK.md`.
   - `loadtest/README.md` & `loadtest/load_runner.py` explicitly mark loopback smoke tests as `NOT_REPRESENTATIVE`; `ops/tests/test_ops.py` verifies template placeholders, security directives, and loopback smoke run (`3` tests OK).
3. **Cross-Contract Verification & Repository Runner (`integration/contract_tests/`, `integration/run_all_tests.py`):**
   - `test_contracts.py` exercises all `17` valid + `22` invalid frozen `rulepacks/_contracts/ICI_0_1` fixtures end-to-end across `ICI_0_1` -> `ICI_0_1_1` -> `LIABILITY_FY2526` -> `SETOFF_FY2526` -> `DEDVIA_FY2526` -> `ASSEMBLER_FY2526` -> `COMPUTE_RESULT_V1` (`CONTRACT_FINDINGS.md`).
   - Uncovered and fixed two edge bugs in `rulepacks/ASSEMBLER_FY2526/reference_model.py`:
     - Extracted `_scope_blocks_from_pack()` and updated `_normalize_pack_for_cr()` so downstream `INPUT_REJECTED` responses on already-validated `ICI_0_1` fixtures (`V07` `CG_NORMAL_RATE_UNSUPPORTED` and `V15` `ACT_MISMATCH`) promote cleanly to `COMPUTE_RESULT_V1`-compliant `SCOPE_BLOCKED` packs (`ASSEMBLER_FY2526/test_pack.py` regression test added).
     - Enforced strict Gregorian ASCII `YYYY-MM-DD` validation on `as_of` in `_extract_request()` so invalid dates like `"not-a-date"` (`I08_bad_as_of_date.json`) fail deterministically at intake with `INPUT_REJECTED`.
   - Unified all `16` test suites under `integration/run_all_tests.py` (`integration/MANIFEST.sha256` updated to `31` files).
4. **Protected-Path Maintainer Proposals (`contrib/DEV-11/PROPOSALS/`):**
   - `DEV09_QA_GATE_PROPOSAL.md` (`qa/` + `.github/` CI & allowlist proposals without touching protected R18 paths).
   - `DEV10_DOC_HYGIENE_PATCH.md` (root/`team/` documentation updates for Maintainer sweep).

## 2. Verification Results

| Check | Command | Result |
|---|---|---|
| Full repository suite (`16` suites) | `python -I -B integration/run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` (`221` tests OK) |
| `ASSEMBLER_FY2526` tests + mutations | `python -I -B -m unittest discover -s rulepacks/ASSEMBLER_FY2526 -p "test*.py"` & `check_mutations.py` | `10/10` OK (`0.483s`); `mutants planted: 26, killed: 26`; `manifest OK: 35` |
| Owned mutation suites | `integration/engine`, `integration/platform`, `web/tests` `check_mutations.py` | `22/22`, `24/24`, `22/22` killed |
| Manifest verification (`--check`) | `make_manifest.py --check` on `integration` (`--dir integration`), `docs/privacy`, `ops`, `web`, `ASSEMBLER_FY2526` | `31`, `7`, `13`, `15`, `35` file(s) OK (`0` mismatches) |
| Security & hygiene scan | `python -I -B integration/scan_repo.py rulepacks/ASSEMBLER_FY2526 integration web ops docs/privacy contrib/DEV-11` | `scan_repo: CLEAN (0 findings)` |
| Seal check | `git rev-parse "HEAD:taxdesk"` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact |

## 3. What I Did NOT Do

- Did NOT deploy or test `ops/` configs on any live Oracle Cloud VM, systemd service host, Nginx reverse proxy, or MySQL 8 instance (`UNTESTED_ON_TARGET`).
- Did NOT measure `100,000` users, `30` concurrent requests, or production `p95 <= 300 ms` on named target hardware.
- Did NOT obtain legal counsel sign-off on `docs/privacy/` DPDP drafts or independent CA sign-off on `0/30` golden / `0/12` ITR cases.
- Did NOT execute Java unit tests or builds under `app/src/` (`Q11-001`: no `java`/`javac` on host; `SKIPPED_NO_JDK`).
- Did NOT modify protected R18 paths (`taxdesk/`, `legacy/`, `qa/`, `.github/`, `team/`, root docs, `ICI_0_1/`).
- Did NOT execute live automated browser E2E testing yet — that executes next in `S8`.
