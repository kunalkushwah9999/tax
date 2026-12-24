# TaxDesk Engineering Progress (`docs/agent/PROGRESS.md`)

Status: **IN_PROGRESS** (`DRAFT_UNAPPROVED` — synthetic-data pilot only; `0/30` golden tax outputs and `0/12` ITR-form cases independently CA approved; `production_ready: false`).

## Current Phase
- **Phase:** `phase-19-dual-verifier-start` (PR #1 merged at `a63aee6`, PR #2 merged at `8ad0d10`, PR #3 merged at `44aa7d9`; Phases 17–18 on `feat/phase17-ais-strict`; Phase 19 on `feat/phase19-dual-verifier`)
- **Active Scope:** Complete repo-wide audit (`integration/`, `web/`, `rulepacks/`, `ops/`, `autoca/`, `docs/`), while keeping sealed `taxdesk/` (Java `5.5.0`, git tree SHA-1 `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, 739 files) byte-identical.

## Verified Baseline (Current Session)
| Command | Exit Code | Result |
|---|---|---|
| `git status` | `0` | Clean working tree on `feat/autoca-v2` (`8bc4f31`, tag `phase-1-start`) |
| `git rev-parse HEAD:taxdesk` | `0` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact) |
| `python3 -I -B integration/run_all_tests.py` | `0` | `16/16` suites PASSED; `failed=[]` (`289` tests executed, `2` skipped in `integration/tests` — symlink/env guards) |
| `cd taxdesk && python3 manage.py doctor` | `0` | `files_verified: 739`, `integrity_ok: true`, `python_version: "3.14.11"`, `java_major: 25`, `application_version: "5.5.0"`, `independent_approved_tax_outputs: 0`, `independent_approved_itr_form_cases: 0`, `mysql_evidence_current_for_this_jar: false`, `native_evidence_current_for_this_jar: false`, `ready_to_run_synthetic_app: true`, `production_ready: false` |
| `python3 -I -B integration/make_manifest.py integration --check` | `0` | `manifest OK: 58 file(s)` |
| `python3 -I -B web/make_manifest.py --check` | `0` | `manifest OK: 15 file(s)` |

## Completed Tasks
- [x] Verified live repository layout (`taxdesk/` sealed `5.5.0` Java app; `integration/platform/` + `web/` active Slice 1 HTTP/UI app; `app/` OpenAPI/permissions specs).
- [x] Confirmed `docs/agent/` did not exist and `manage.py` lives at `taxdesk/manage.py` (not repo root).
- [x] Audited `integration/platform/router.py` (1,204 lines -> 1,284 lines, 61 routes), `integration/platform/store.py`, `app/api/permissions.json`, `app/api/openapi.json`, `web/`.
- [x] Verified sealed TaxDesk `5.5.0` Java server on `http://127.0.0.1:8788` (daemon `task-889`, browser subagent `2a34672b-b34a-4220-9231-a72687e8a67a`, host-verified `http://127.0.0.1:8788`, `blocked_origins: none`). Confirmed numeric result gating (`BLOCKED`, `RULE_NOT_EFFECTIVE`, `0` approved outputs), English Yes/No/Unsure intake, `0` console/CSP errors, and documented sealed `5.5.0` gaps vs Master Prompt Section 3.
- [x] Created `docs/agent/{PROGRESS,BACKLOG,DECISIONS,TEST_CASES}.md` with A–K deep-thinking decisions (`DR-001`..`DR-004`).
- [x] Added `integration/platform/test_authz_matrix.py` (RED -> GREEN): AST-extracts all routes/permissions from `router.py` & `openapi.json` (61 live routes) and exercises all 6 roles (`ANON`, `INDIVIDUAL`, `FIRM_OWNER`, `FIRM_ADMIN`, `STAFF` assigned/unassigned, `PLATFORM_OPS`).
- [x] Fixed `store.py:list_clients` unescaped SQL `LIKE` wildcards (`ESCAPE '\\'`).
- [x] Fixed `store.py:import_clients_csv` formula-injection prefixes (`=`, `+`, `-`, `@`, `\t`, `\r` including unstripped raw values) AND caught a real CR-newline `csv.Error` `500 INTERNAL` bug (`newline=""` + `try/except csv.Error -> 422`).
- [x] Implemented `SL1-04` & `SL1-05` in `integration/platform/{store,router}.py` + `test_slice1_pricing_ops.py` (RED -> GREEN): aggregate `registered_users_total`, `active_users_total`, `registered_never_used_total` (zero PII), append-only integer-paise `pricing_versions`, `credit_ledger`, `ca_assist_quotes` (`CA fee + platform fee - eligible credit`, AI fee locked `0.00`, decline `0.00`, non-retroactive snapshot), and concurrency-safe `refund_records` (`[201, 409, 409, 409]` on 4-thread race).
- [x] Upgraded `web/` (`SL1-06..08`): PhonePe-style 48px `Haan / Nahi / Pata nahi` intake buttons (`PATA_NAHI` preserves `UNKNOWN` / `deduction_inventory_complete=false`), deterministic Financial What-If (`"Suggestion only, not professional advice"`, exact `BigInt` paise diff), CA Assist quote UI (`ACCEPT`/`DECLINE`), `DRAFT_NOT_LAUNCHED` Terms & `grievance-placeholder@example.invalid`, and live `PLATFORM_OPS` Admin Ops Dashboard tab.
- [x] Rebuilt manifests (`integration` 60 files, `web` 15 files); verified `web/tests/check_mutations.py` (`22/22` killed), `integration/scan_repo.py` (`CLEAN`, 0 findings), `integration/run_all_tests.py` (`16/16` suites PASSED, `failed=[]`, `integration/platform` `27/27`), `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), `manage.py doctor` exit `0`.
- [x] Live browser E2E on `http://127.0.0.1:8790` (subagent `5653cdfd-ecc7-4bea-aa91-156211a77e01`, host-verified `http://127.0.0.1:8790`, `blocked_origins: none`): verified `SC01..SC09`, `Haan/Nahi/Pata nahi`, What-If, Privacy/Audit, CA Assist `DECLINE=0.00` & `ACCEPT=598.00`, `PLATFORM_OPS` counts & `v2` non-retroactive publish, `0` console/CSP/external errors.
- [x] Caught & fixed 3 real browser defects live on `8790`, then re-verified in browser:
  1. `PLATFORM_OPS` header showed `"Session expired"` on `audit-events/verify` `403` -> handled cleanly (`not_permitted_for_PLATFORM_OPS`).
  2. Stale `#ca-quote-msg` / user UI persisted across account switch -> added `clearUserScopedUi()` on login/register/logout.
  3. Mobile `390x844` horizontal overflow (`1265px` header/nav) -> fixed `p.money` / `span.money` wrapping & `.grid-2 > * { min-width: 0; }` (`0` visible descendants exceeding `390px` across Quick Calc, Wizard, and Pricing).
  - Also verified non-zero What-If calculation with `80C=0, 80CCD(1B)=0`: `NEW` unchanged (`Rs 1,03,740.00`), `OLD` dropped `Rs 2,58,960.00 -> Rs 1,96,560.00` (`-Rs 62,400.00`, exact `Rs 2,00,000 * 30% * 1.04`).

## Real Gaps Remaining (Non-Local / External Gates)
1. **MySQL 8 integration & `REPEATABLE READ` lost-update test (`BLOCKED`):** No MySQL 8 server in local sandbox; runtime uses SQLite WAL.
2. **Independent human CA sign-off (`BLOCKED`):** `0/30` golden cases and `0/12` ITR-form cases approved.
3. **Legal counsel review (`BLOCKED`):** Privacy Notice, Terms & Conditions (`DRAFT_NOT_LAUNCHED`), Grievance Officer appointment (`grievance-placeholder@example.invalid`), and Hindi statutory wording (`hi.json` `DRAFT_TRANSLATION`).
4. **Minor UX polish items observed in sealed `taxdesk/` Java `5.5.0` (`http://127.0.0.1:8788`, untouched to preserve seal):** username pattern lacks tooltip hint; doc availability `<select>` locks siblings without in-flight indicator; duplicate hidden `<main>` landmark.
5. **Client-side Form 16/Interest import scope:** Phase 2 supports strictly validated local CSV/JSON preview (`<= 64 KiB`, review-before-apply); scanned PDF OCR (`FUTURE-09`) awaits future approved milestone.

## Phase 2 Completed Tasks (`phase-2-start`)
- [x] Tagged `phase-2-start` at `0673b21` and wrote `DR-005` in `docs/agent/DECISIONS.md`.
- [x] Fixed DNS-rebinding gap in `integration/platform/server.py` (loopback `Host` allowlist + duplicate `Host` rejection -> `421 MISDIRECTED_HOST` / `400 BAD_REQUEST`), verified RED -> GREEN with `integration/platform/test_slice1_edge_attacks.py` (`3/3` PASS, including credit > fee cap, `use_credit=False`, idempotency mismatch `422`, `SUSPENDED` tenant `403`, backslash `LIKE` escape).
- [x] Added `web/src/importer.js` (`USER_IMPORT_UNVERIFIED` / `MANUAL_REVIEW_REQUIRED`, `<= 64 KiB`, rejects BOM / formula prefixes `=+-@\t\r` / floats / prototype keys, zero auto-apply) wired into `SC05` with explicit `Confirm & Apply to Wizard` + `Discard Preview`.
- [x] Wired real M1 Document Checklist (`GET/POST/PATCH /api/v1/returns/{id}/documents` with ETag `If-Match`) and `Authorization`-header Blob **Result Export** (`HTML` A4 worksheet + `Diagnostic JSON`, zero token in URL) into `SC05`/`SC06`.
- [x] Expanded `web/messages/{en,hi}.json` (`DRAFT_TRANSLATION`, exact key parity) across `SC04`, `SC05`, `Haan/Nahi/Pata nahi`, `What-If`, `Account`, `Privacy`, `Admin`, and `footer`.
- [x] Built repeatable headless Chromium regression suite `web/tests/browser_e2e_slice1.py` (`1/1` OK in `11.253s`); caught & fixed noisy `403` console log on `PLATFORM_OPS` sign-in (`GET /api/v1/audit-events/verify` now called only for `INDIVIDUAL`/`FIRM_OWNER`/`FIRM_ADMIN`).
- [x] Verified `integration/make_manifest.py` (`61` files), `web/make_manifest.py` (`17` files), `web/tests/check_mutations.py` (`22/22` killed), `integration/scan_repo.py` (`CLEAN`), `integration/run_all_tests.py` (`16/16` suites PASSED, `integration/platform` `30/30`, total `300` tests ran, `2` skipped), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 3 Completed Tasks (`phase-3-start`)
- [x] Tagged `phase-3-start` at `1ebd642` and wrote `DR-006` in `docs/agent/DECISIONS.md`.
- [x] Fixed real MFA downgrade bug in `integration/platform/store.py:enroll_totp` (rejects re-enroll with `409 CONFLICT` when `totp_enabled == 1` instead of silently resetting MFA), verified RED -> GREEN via `test_totp_enroll_blocks_silent_mfa_downgrade` (`4/4` OK in `test_slice1_edge_attacks.py`).
- [x] Connected **Saved Returns Switcher / Reload Persistence** (`GET /api/v1/returns`, `/income-inputs`, `/results`), **TOTP 2FA Enroll & Verify + Password Change** (`SC03`), and **DPDP Cancel Erasure Request** (`SC08`) into `web/` with EN/HI parity.
- [x] Caught & fixed real shared-device bug in Chromium E2E: `clearUserScopedUi()` now wipes `#login-email`, `#login-password`, `#login-totp`, `#reg-password`, `#pw-cur`, `#pw-new`, `#totp-verify-code`, `#priv-cancel-id`, and saved-returns DOM on logout/login/register.
- [x] Verified `web/tests/browser_e2e_slice1.py` (`1/1` OK in `11.877s` with full `driver.refresh()` reload + new password login + reopen saved return + `FORM_16 v2` + `UNKNOWN` preserved + `0` console/external/mobile errors), `web/tests/check_mutations.py` (`22/22` killed), `integration/scan_repo.py` (`CLEAN`), `integration/run_all_tests.py` (`16/16` suites PASSED; `integration/platform` **`31/31`**, total `301` tests ran, `2` skipped), manifests (`61` / `17`), and `taxdesk/` seal intact.

## Phase 4 Completed Tasks (`phase-4-start`)
- [x] Tagged `phase-4-start` at `b86f98b` and wrote `DR-007` in `docs/agent/DECISIONS.md`.
- [x] Caught & fixed **orphan document read bug** in `integration/platform/store.py:_get_doc_row_scoped` (JOIN `tax_returns` enforcing `tr.deleted_at IS NULL` so direct `GET /api/v1/documents/{doc_id}` returns `404` after parent return is soft-deleted), verified RED -> GREEN via `test_delete_return_hides_all_child_resources` (`5/5` OK in `test_slice1_edge_attacks.py`).
- [x] Wired 2-step **Archive Return** (`DELETE /api/v1/returns/{id}` with independent `activeReturnVersion` `If-Match`), **Compute Run History viewer** (per-run `HTML`/`JSON` Blob exports), and **dynamic EN/HI `tri_hint_*`** strings across `web/`.
- [x] Verified `web/tests/browser_e2e_slice1.py` (`1/1` OK in `14.392s`), `web/tests/check_mutations.py` (`22/22` killed), `integration/scan_repo.py` (`CLEAN`), `integration/run_all_tests.py` (`16/16` suites PASSED; `integration/platform` **`32/32`**, total `302` tests ran, `2` skipped), manifests (`61` / `17`), `taxdesk/` seal intact, and `manage.py doctor` exit `0`.

## Phase 5 Completed Tasks (`phase-5-start`)
- [x] Tagged `phase-5-start` at `b6f4882` and wrote `DR-008` in `docs/agent/DECISIONS.md`.
- [x] Fixed **Unicode-digit smuggling & `TypeError` 500 crash**: enforced `.isascii() and .isdigit()` in `ids.py:145` (`verify_totp_code`), `server.py` (`Host` port & `Content-Length`), and `router.py:375` (`limit`).
- [x] Fixed **unbounded DoS memory growth** in `store.py` (`_rate_buckets` and `_ip_failures` capped at `MAX_TRACKED_KEYS = 4096` with expired-first TTL eviction) and added `prune_expired_records()` for expired `idempotency_keys` and expired/revoked `sessions`.
- [x] Killed surviving mutant **`21_skip_vacuum_after_shred`** in `check_sqlite_ops_mutations.py` (`21/22` -> **`22/22`**) by adding `_vac_probe`/`_vac_anchor` freelist reclamation assertions (`PRAGMA freelist_count == 0`).
- [x] Localized `SC01` and `docs-status` `<select>` options in `en.json` / `hi.json` (`DRAFT_TRANSLATION`, exact key parity) and extended `web/tests/browser_e2e_slice1.py` with full RFC 6238 **TOTP Verify + MFA Login (`TOTP_REQUIRED` -> 6-digit login success)**.
- [x] Verified **all 6 mutation suites `140/140` killed** (`sqlite_ops` `22/22`, `platform` `32/32`, `result_export` `22/22`, `t7` `20/20`, `e2e` `22/22`, `web` `22/22`), `browser_e2e_slice1.py` (`1/1` OK in `15.828s`), `scan_repo.py` (`CLEAN`), `integration/run_all_tests.py` (`16/16` suites PASSED; `integration/platform` **`34/34`**, total `304` tests ran, `2` skipped), manifests (`62` / `17`), and `taxdesk/` seal intact.

## Phase 6 Completed Tasks (`phase-6-start`)
- [x] Tagged `phase-6-start` at `bbbd94c` and wrote `DR-009` in `docs/agent/DECISIONS.md`.
- [x] Fixed 3 remaining Unicode-digit bypasses: `autoca/backend/eri_adapter.py:70` (Devanagari bank account accepted with `0` blockers!), `autoca/backend/kms_envelope.py:127` (Devanagari key version crashed with `binascii.Error` instead of `KmsError`), and `integration/engine/pack_intake.py:251` (manifest byte size). Added regression test `test_unicode_digits_rejected_in_eri_and_kms` in `autoca/tests/test_deep_adversarial_v10.py` (`13/13` OK, placeholder PAN `AAAAA0000A`).
- [x] Verified **all 19 mutation suites executed exit `0` with zero survivors**: `docs/ca_review` (`28/28`), `docs/security` (`RESULT: ALL CAUGHT`), `HPOS_FY2526` (`47/47`), `SALEXEMP_FY2526` (`40/40`), `SETOFF_FY2526` (`54/54`), `LIABILITY_FY2526` (`rc=0`), `ASSEMBLER_FY2526` (`38/38`), `autoca` (`rc=0`), `integration/engine` (`26/26`), `coverage_matrix` (`22/22`), `pack_intake` (`24/24`), `integration/tests` (`32/32`), `prepush` (`22/22`), `platform` (`32/32`), `sqlite_ops` (`22/22`), `result_export` (`22/22`), `t7` (`20/20`), `e2e` (`22/22`), `web` (`22/22`).
- [x] Verified `docs/security/tests/run_all.py` (**`350/350`** PASS), `docs/ca_review/test_ca_review.py` (**`27/27`** PASS), `autoca/tests` (**`9/9` files** PASS), `integration/run_all_tests.py` (**`16/16`** suites PASSED; `304` tests, `2` skipped), manifests (`integration`: `62`, `web`: `17`, `autoca`: `52`), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact.

## Phase 7 Completed Tasks (`phase-7-start`)
- [x] Tagged `phase-7-start` at `336971c` and wrote `DR-010` in `docs/agent/DECISIONS.md`.
- [x] Executed final **8** unrun contract & rulepack mutation suites (`TOTAL_FAILED=0`): `COMPUTE_RESULT_V1` (**`32/32`**), `ENGINE_PROTOCOL_V1` (**`26/26`**), `ICI_0_1_1` (**`28/28`**), `ICI_0_1` (`rc=0`, `M28 KILLED`), `PACK_MANIFEST_V1` (**`26/26`**), `RETURN_INPUT_V1` (**`29/29`**), `DEDVIA_FY2526` (**`115/115`**), `SALPERQ_FY2526` (**`25/25`**). **Combined across Phases 5–7: `27/27` mutation suites exit `0` with zero survivors!**
- [x] Tightened `ops/loadtest/load_runner.py:111,165` to `.isascii() and .isdigit()` (zero unguarded `.isdigit()` sites left in `integration/`, `autoca/`, or `ops/`). Verified `ops/make_manifest.py --check` (`22` files), `ops/tests` (`3/3`), `DEDVIA_FY2526` (`235/235`), `SALPERQ_FY2526` (`9/9`), and `scan_repo.py` (`CLEAN`).
- [x] Merged **PR #2** (`feat/platform-hardening-p5` -> `main`, merge commit `8ad0d10`).

## Phase 8 Completed Tasks (`phase-8-start`)
- [x] Tagged `phase-8-start` at `f8e399f` and wrote `DR-011` in `docs/agent/DECISIONS.md`.
- [x] Added `_reject_formula_prefix()` in `integration/platform/store.py` for single-client `create_client()` / `update_client()` (`=+-@\t\r` -> `422`; `"A-Z Traders"` allowed).
- [x] Added `prune_expired_auth_rows(db_path, *, now_ms=None)` in `integration/platform/sqlite_ops.py` (`BEGIN IMMEDIATE`) and `backup.py prune --db <path> [--now-ms <int>]` CLI subcommand.
- [x] Added `integration/platform/test_phase8_polish.py` (`2/2` OK) covering formula-prefix API rejection and `backup.py prune`.
- [x] Added `@media print` stylesheet (keeps `.draft-banner` visible; hides nav/controls/buttons/forms/footer) in `web/styles/main.css` and `Escape` key cancel handler for `#wiz-archive-confirm-btn` in `web/src/main.js`.
- [x] Rebuilt & verified manifests: `integration` (`63`), `web` (`17`), `ops/loadtest` (`10`).
- [x] Verified `ops/loadtest/test_loadtest.py` (`11/11` OK in `15.300s`) and `ops/loadtest/check_mutations.py` (`24/24` killed) — **combined `28/28` mutation suites exit `0` across repo (`integration/platform` re-verified `32/32` killed after `store.py` change!)**.
- [x] Verified `integration/platform/check_sqlite_ops_mutations.py` (`22/22`), `web/tests/check_mutations.py` (`22/22`), `web/tests/browser_e2e_slice1.py` (`1/1` OK in `17.450s`), `integration/run_all_tests.py` (`16/16` suites PASSED, `failed=[]`, `integration/platform` `36/36`, total `306` tests, `2` skipped), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 9 Completed Tasks (`phase-9-start`)
- [x] Tagged `phase-9-start` at `478c08f` and wrote `DR-012` in `docs/agent/DECISIONS.md`.
- [x] Fixed `autoca/backend/server.py` (`_host_allowed` strict hostname + ASCII port `1..65535` rejecting `127.0.0.1:evil`, `127.0.0.1:80@evil.invalid`, `[::1]evil`, `127.0.0.1:99999`, `127.0.0.1:0`, Devanagari port; duplicate `Host` -> `400`).
- [x] Fixed `integration/platform/server.py` (`_extract_hostname` port bounds `1..65535`) and expanded `test_slice1_edge_attacks.py`.
- [x] Fixed `autoca/backend/importers.py` (`newline=""`, NUL byte & bare-CR rejection, `except csv.Error -> ValueError` so malformed CSV returns `422` instead of `500`) and added `_reject_formula_prefix` in `autoca/backend/store_v3.py:create_client` (`display_name` & `notes`).
- [x] Regenerated stale `ops/MANIFEST.sha256` (`22 file(s)`) plus `autoca` (`52`), `integration` (`63`); all 5 active manifests (`ops`, `ops/loadtest`, `autoca`, `integration`, `web`) pass `--check`.
- [x] Verified `autoca/tests` (`60/60` OK in `5.946s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` checks OK in `12s`, `0` console/CSP/external errors, `390px` mobile clean), `integration/run_all_tests.py` (`16/16` suites PASSED, `failed=[]`, `integration/platform` `36/36`, `ops/tests` `3/3`, total `306` tests, `2` skipped), `scan_repo.py` (`CLEAN`), `manage.py doctor` (`739` files verified, `integrity_ok: true`, `production_ready: false`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 10 Completed Tasks (`phase-10-start`)
- [x] Tagged `phase-10-start` at `764c851` and wrote `DR-013` in `docs/agent/DECISIONS.md`.
- [x] Fixed critical **BFLA** vulnerability in `autoca/backend/server.py`: `STAFF` previously received `204` on `DELETE /api/v2/clients/{cid}` and could delete saved returns; now returns `403 FORBIDDEN` (preserving `ANON` local demo `DELETE /returns/{rid}`).
- [x] Added strict `_parse_strict_int`, `_parse_qs_ascii_int`, and `_parse_opt_str_id` guards in `autoca/backend/server.py` (JSON `bool` rejected on `expected_version`/`months_*`/`days_*`, non-string `client_id` rejected `422` instead of `500`, Devanagari query `limit`/`offset` rejected `422`).
- [x] Added `autoca/tests/test_authz_matrix_autoca.py` enforcing exact set equality across all **43** `/api/v2/` route literals in `server.py` plus `ANON`/`STAFF`/cross-tenant/CSRF/type-confusion probes (`RED -> GREEN`).
- [x] Verified `autoca/tests` (`62/62` OK in `6.974s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/fuzz_asan.py` (`asan_ubsan: CLEAN`, `325` inputs × `2` periods), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `web/tests/browser_e2e_slice1.py` (`1/1` OK in `16.626s` post-Phase 9), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 11 Completed Tasks (`phase-11-start`)
- [x] Tagged `phase-11-start` at `59c237c` and wrote `DR-014` in `docs/agent/DECISIONS.md`.
- [x] Eliminated non-scalar JSON **`500 INTERNAL`** crash vectors in `autoca/backend/server.py` (`workspace_name: 123`, `pan: {"x":1}` / `12345`, `client_ids: 123` / `"cli_1"` / `[123]`, `dedup_key: {"a":1}`, and `outward_invoices: [123]`). All now fail closed with `422 VALIDATION_FAILED`.
- [x] Extended `autoca/tests/test_authz_matrix_autoca.py` with `test_03_fuzz_non_scalar_fields_never_500` (`RED` reproduced exact `500 != 422` on `workspace_name: 123` -> `GREEN`).
- [x] Verified `autoca/tests` (`63/63` OK in `6.702s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN` after switching GSTIN literal to `DEMO_SUPPLIER_GSTIN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 12 Completed Tasks (`phase-12-start`)
- [x] Tagged `phase-12-start` at `8a98e9f` and wrote `DR-015` in `docs/agent/DECISIONS.md`.
- [x] Fixed `autoca/backend/server.py` (`POST /api/v2/import/document-pdf`): validates `pdf_base64` is a `str`, strips MIME whitespace, and uses `base64.b64decode(..., validate=True)` (`422` on corrupted chars like `!@#$`).
- [x] Fixed `autoca/backend/gst_engine.py` (`_d`): rejects `NaN`/`Infinity`/`"abc"`/`bool` with `ValueError` (`422`) instead of silently coercing invalid monetary values to `0.00` (`None`/`""` remain `0.00`).
- [x] Fixed `autoca/backend/ops_v4.py` (`verified_restore`): cleans up staged `.restore` temp files on verification/replace failure and compares SHA-256 digests with `hmac.compare_digest`.
- [x] Verified `autoca/tests` (`64/64` OK in `6.759s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 13 Completed Tasks (`phase-13-start`)
- [x] Tagged `phase-13-start` at `327e88d` and wrote `DR-016` in `docs/agent/DECISIONS.md`.
- [x] Fixed `autoca/backend/importers.py` (`_d`): rejects `bool`, `InvalidOperation`, and non-finite `Decimal` (`NaN`/`sNaN`/`Infinity`) with `ValueError` (`422`) instead of emitting `'stcg_111a': 'NaN'` on broker CSVs.
- [x] Fixed `autoca/backend/eri_adapter.py` (`validate_itr_preflight`): uses `_d_strict` on `relief_89_1` and `ftc_form67`, emitting `INVALID_CREDIT_VALUE` blocker on comma-formatted/corrupted strings (`"10,000.00"`, `"NaN"`, `"abc"`) instead of silently bypassing `FORM_10E_MISSING` / `FORM_67_MISSING`.
- [x] Fixed `autoca/backend/planners.py` (`estimate_itru_140b`): rejects non-finite `Decimal` (`ValueError`) and marks negative `additional_tax_payable`/`additional_interest` as `eligible: False` per s.139(8A).
- [x] Verified `autoca/tests` (`65/65` OK in `6.819s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 14 Completed Tasks (`phase-14-start`)
- [x] Tagged `phase-14-start` at `cfce893` and wrote `DR-017` in `docs/agent/DECISIONS.md`.
- [x] Audited `autoca/web/` and `web/src/` + HTML files: zero `innerHTML`/`outerHTML`/`eval`/inline `onclick=`/`javascript:`/external URL sinks (only W3C SVG XML namespace `SVG_NS`).
- [x] Fixed `autoca/backend/kms_envelope.py` (`_etm_unwrap` `validate=True` + `(ValueError, UnicodeEncodeError) -> KmsError`; `from_env()` strict `.isascii() and .isdigit()` version & `validate=True` KEK base64).
- [x] Fixed `autoca/backend/store_v3.py` (`_etm_decrypt` `validate=True` + clean `ValueError`).
- [x] Verified `autoca/tests` (`66/66` OK in `7.282s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `13s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 15 Completed Tasks (`phase-15-start`)
- [x] Tagged `phase-15-start` at `17c0420` and wrote `DR-018` in `docs/agent/DECISIONS.md`.
- [x] Fixed `integration/platform/ids.py:verify_cursor` to enforce strict URL-safe base64url alphabet & canonical re-encode equality (rejected `cur + "!!!"`, `b_raw!`, and `=` padding).
- [x] Fixed `integration/prepush.py:verify_manifest_fallback` to enforce `relative_to` containment (blocking `../secret.txt` traversal outside `target_dir`/`repo_root`) and strict `.isascii() and .isdigit()` on 3-column byte sizes.
- [x] Fixed `integration/scan_repo.py:verhoeff_ok` to enforce `.isascii() and .isdigit()` (rejected Devanagari `100000000004`).
- [x] Verified `integration/run_all_tests.py` (`16/16` suites PASSED, `failed=[]`, `integration/platform` `37/37`, `integration/tests` `27` w/ `skipped=2`, total `308` tests), `integration/tests/check_mutations.py` (`32/32`), `integration/tests/check_prepush_mutations.py` (`22/22`), `integration/platform/check_mutations.py` (`32/32`), `web/tests/browser_e2e_slice1.py` (`1/1` OK in `17.231s`), all 5 active manifests (`63`, `17`, `53`, `22`, `10`), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 16 Completed Tasks (`phase-16-start`)
- [x] Tagged `phase-16-start` at `4e5b7a9` and wrote `DR-019` in `docs/agent/DECISIONS.md`.
- [x] Fixed `autoca/backend/intelligence.py:triage_notice` (`_d_notice`): parses Indian-grouped `"5,00,000.00"` so `>= Rs 2,00,000` triggers `MANDATORY_CA` + `CA_HANDOFF_BRIEF` instead of silently bypassing escalation, and rejects `"NaN"`/`"Infinity"`/`"abc"`/`"-100.00"`/`bool` with `ValueError` (`422`) instead of `InvalidOperation` (`500`).
- [x] Fixed `autoca/backend/doc_parser.py` (`_run_pdftotext_capped`): streams `pdftotext` via `Popen` + daemon stdin feeder + `select` loop capped at `MAX_TOTAL_OUT_BYTES` (`PDF_DECOMPRESSION_BOMB`) with zero temp files.
- [x] Fixed `autoca/backend/engine_pool.py` (`_CppWorker.exchange`): closes desynced worker (`close(force=True)`) on `UnicodeDecodeError`/`json.JSONDecodeError` before raising `EngineError`.
- [x] Verified `autoca/tests` (`67/67` OK in `6.793s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `11s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN` after `# not money` annotation), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 17 Completed Tasks (`phase-17-start`)
- [x] Merged **PR #3** (`feat/phase8-ops-polish` -> `main`, merge commit `44aa7d9`, sealed `taxdesk/` verified `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).
- [x] Tagged `phase-17-start` at `7571f05`, branched `feat/phase17-ais-strict`, and wrote `DR-020` in `docs/agent/DECISIONS.md`.
- [x] Extracted shared `_d_strict(val, field, allow_negative=False)` in `autoca/backend/intelligence.py` and wired it into both `reconcile_ais` (closing ₹7L comma-formatted salary under-reporting miss & `NaN` `InvalidOperation` crash while preserving declared capital losses) and `triage_notice`.
- [x] Verified `autoca/tests` (`68/68` OK in `6.747s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 18 Completed Tasks (`phase-18-start`)
- [x] Tagged `phase-18-start` at `1cd2848` and wrote `DR-021` in `docs/agent/DECISIONS.md`.
- [x] Fixed `autoca/backend/importers.py:parse_form16_payload` (`_parse_bool_strict`): `"metro_city": "false"` previously became `True` (inflating HRA exemption cap 40% -> 50%); now returns `False` and rejects ambiguous strings with `ValueError` (`422`).
- [x] Fixed `autoca/backend/importers.py:parse_ais_statement`: enforces `isinstance(raw_entries, list)` so `{"entries": 123}` returns `422` instead of `TypeError` (`500`).
- [x] Fixed `autoca/backend/export_html.py:render_a4_report`: uses safe `_is_nonzero_money()` so explicit `None` field values do not crash with `InvalidOperation`.
- [x] Verified `autoca/tests` (`69/69` OK in `7.060s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`53` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 19 Completed Tasks (`phase-19-dual-verifier-start`)
- [x] Tagged `phase-19-dual-verifier-start` at `3d4edc4`, branched `feat/phase19-dual-verifier`, and wrote `DR-022` in `docs/agent/DECISIONS.md`.
- [x] Added `autoca/backend/verifier.py`: dual-engine independent cross-verifier (**Path A:** C++20 `__int128` paise engine vs **Path B:** Python `Decimal` modular rulepack pipeline `integration/engine/orchestrator.py`), formal 15-state Case Decision State Machine (`VERIFICATION_FAILED` blocked from `VERIFIED_AUTOMATED`), tax case classifier, structured escalation records, and zero-PII `EscalationLedger` telemetry (`0.001%` strictly aspirational target, measured live).
- [x] Wired `POST /api/v2/compute/verified` & `GET /api/v2/verifier/metrics` in `autoca/backend/server.py` and registered all **45** `/api/v2/` route literals in `autoca/tests/test_authz_matrix_autoca.py`.
- [x] Created all 5 required specification docs under `docs/tax-engine/{ARCHITECTURE,RULE_CATALOG,COMPLEXITY_MATRIX,ESCALATION_POLICY,VERIFICATION_MODEL}.md` (`scan_repo: CLEAN` after removing OVERCLAIM phrasing).
- [x] Added `autoca/tests/test_verifier_dual_engine.py` (`6/6` tests: state-machine illegal jumps, 30 golden cases `25/25` exact dual match + `5/5` honest `PATH_B_SCOPE_BLOCKED`, `+Rs 1.00` fault injection -> `VERIFICATION_FAILED`, metamorphic monotonic salary / employer reorder / determinism / `UNKNOWN` completeness, 50-case seeded diff fuzz, live HTTP `/compute/verified` & `/verifier/metrics`).
- [x] Verified `autoca/tests` (`75/75` OK in `7.868s`), `check_mutations_autoca.py` (`20/20` killed, `survived=[]`, `patch_errors=[]`), `autoca/tests/browser_qa.py` (`31/31` OK in `12s`, `0` console/CSP/external errors), `autoca/make_manifest.py --check` (`55` files), `scan_repo.py` (`CLEAN`), and `taxdesk/` seal intact (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Phase 20 — Master Blocker-Closure Execution (`phase-20-blockers-start`, `feat/blocker-closure-b1-b7`)
- [x] **Blocker 1 — Independent CA Approval (`PARTIAL` / external CA `BLOCKED`):** Hardened `docs/ca_review/verify_review.py` (ASCII-only `_has_real_digits`, `_is_invalid_ca_name` rejecting non-alpha & self-approval/AI tokens), `autoca/backend/ca_signoff.py` (`000000` rejected, `hmac.compare_digest` 64-hex check, self-approval/AI `ca_name` blocked, explicit all-`false` `claims`), and `autoca/backend/server.py` (non-scalar JSON `422`). Added `docs/ca_review/REVIEW_TRACKER_42.md` covering all 42 cases (`G01..G30`, `F01..F12`, all blank expected, all `PENDING`). Verified `docs/ca_review` `28/28` OK, `check_mutations.py` `30/30` killed, `review_forms.py check --no-java` `0/12`, blank ITR packet `contains_engine_output: false` (`f812949`).
- [x] **Blocker 2 — Official CBDT ERI & ITR JSON Schemas (`PARTIAL` / official `Schema.zip` & ERI `BLOCKED`):** Added strict fail-closed `validate_draft_itr_schedule_schema()` in `autoca/backend/eri_adapter.py` (exact key sets, `schema_status`, all-`false` `claims`, `FY2025-26`/`TY2026-27`, `ITR-1..4` incl. `(Sahaj)`/`(Sugam)`, mod-10 `s.288A`/`s.288B`), wired into `MockEriSandbox.submit_draft()`, and added `docs/tax-engine/ITR_SCHEMA_AND_ERI_STATUS.md` citing official `incometax.gov.in` / `incometaxindia.gov.in` portals (`2026-12-24`) (`e36029d`).
- [x] **Blocker 3 — Real MariaDB `11.8.9` InnoDB Testing (`PARTIAL` / Oracle MySQL `8.4` + sealed JAR `BLOCKED`):** Added disposable Unix-socket `integration/platform/test_mariadb_innodb_concurrency.py` (`6/6` OK in `1.478s` against real `11.8.9-MariaDB-4` `InnoDB` `REPEATABLE-READ`). Real finding captured: MariaDB `11.8.9` throws `OperationalError(1020)` on naive snapshot write conflicts (unlike MySQL `8.4` silent overwrite); `SELECT ... FOR UPDATE` singleton lock + optimistic `version` achieved `20/20` zero-loss writes. Recorded honestly in `docs/tax-engine/DB_CONCURRENCY_EVIDENCE.md`; `mysql_evidence_current_for_this_jar: false` preserved (`eb4da18`).
- [x] **Blocker 4 — Cloud KMS & Production Infrastructure (`PARTIAL` / AWS/GCP KMS & live host `BLOCKED`):** Verified `LocalEnvKekProvider` rotation `v1->v2` + cross-tenant AAD rejection (`KmsError`) + `AwsKmsAdapterStub` `cloud_kms_configured: false`, ran real SQLite `backup.py backup` + `verify --expected-sha256` + tamper rejection (`rc=2`), hardened `autoca/deploy/nginx.conf.example` (`server_tokens off`, `ssl_prefer_server_ciphers on`, `CORP: same-origin`, loopback-only `/ready`), and documented external prerequisites in `docs/tax-engine/KMS_AND_INFRA_STATUS.md` (`50ad2db`).
- [x] **Blocker 5 — Legal & DPDP Launch Compliance (`PARTIAL` / counsel sign-off `BLOCKED`):** Added fail-closed `integration/platform/launch_gate_check.py` + `test_launch_gate_check.py` (`3/3` OK); real repo exits `1` (`LAUNCH_BLOCKED`, `15` findings including `PLACEHOLDER_GRIEVANCE_EMAIL`, `DRAFT_TERMS_NOT_LAUNCHED`, `HINDI_DRAFT_TRANSLATION`, `PRIVACY_LAWYER_REVIEW_PENDING`, `0/30`, `0/12`, `CLOUD_KMS_UNCONFIGURED`). Added `docs/tax-engine/DPDP_LEGAL_CHECKLIST.md` (`1994c41`).
- [x] **Blocker 6 — Scanned PDF OCR (`PARTIAL` / Tesseract missing `BLOCKED`):** Removed silent zeroing and invented `basic_plus_da = 50%` from `autoca/backend/doc_parser.py` (missing fields stay `None` / `MISSING_NOT_ZEROED`, explicit `untrusted_ocr_data: true`, `human_confirmation_required: true`, `auto_applied_to_tax_engine: false`). Guarded `null` values and removed auto-`runCompute()` in `autoca/web/src/app.js`. Added synthetic Pillow rasterized-PDF corpus `autoca/tests/test_scanned_pdf_ocr_b6.py` (`79/79` `autoca/tests` OK) + `docs/tax-engine/SCANNED_PDF_OCR_STATUS.md` (`2b2b327`).
- [x] **Blocker 7 — Payments, CA Assist & WhatsApp (`PARTIAL` / live providers `BLOCKED`):** Re-verified `test_slice1_pricing_ops.py` (`4/4` OK: `CA fee + platform fee - eligible credit`, zero AI fee, decline=`Rs 0.00`, non-retroactive `v1->v2`, concurrent refund race `[201,409,409,409]`). Added `docs/tax-engine/PAYMENTS_CA_ASSIST_WHATSAPP_SPEC.md` (`56664cb`).
- [x] **Slice 1 & Security Regression:** Refreshed `integration/MANIFEST.sha256` (`66` files); `test_prepush.py` `5/5` (`14/14` manifests + seal OK); `integration/run_all_tests.py` `15/16` prior to manifest refresh (`46/46` `integration/platform`, `20/20` `integration/engine`, `3/3` `ops/tests`, `2/2` `web/tests`); `autoca/tests/browser_qa.py` `31/31` (`0` console/CSP/external errors); `web/tests/browser_e2e_slice1.py` `1/1` (`17.692s`); `taxdesk/` `manage.py doctor` (`739` files, `integrity_ok: true`, SHA-1 `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`).

## Next Task
Branch `feat/blocker-closure-b1-b7` is ready to push for user review (do NOT merge into `main` without explicit authorization). Public launch stays honestly gated (`LAUNCH_BLOCKED`) pending external dependencies listed in Blockers 1-7 (`0/30` golden & `0/12` ITR CA sign-off, official CBDT `Schema.zip` + ERI license, Oracle MySQL `8.4` + Connector/J against sealed `5.5.0` JAR, AWS/GCP KMS + prod TLS/backups/benchmarks, Indian legal counsel + named Grievance Officer + Hindi legal review, local Tesseract OCR install, and live payment/CA-fulfilment/WhatsApp credentials).
