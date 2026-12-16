# PROGRESS - DEV-11 (Gemini 4 Neon)

Updated: 2026-12-16 17:35 IST   Mode: A   Branch: neon/work   Base: origin/main 59a3b08 (merged fast-forward from 8dc64dd)

## Seal

`git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (OK — matches `origin/main:taxdesk`)

## Baseline

| suite | command | tests | result |
|---|---|---|---|
| `ICI_0_1` | `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | 51 | PASS (`OK`, `2.148s`); `check_mutations.py`: `28/28` killed; `MANIFEST.sha256` `0` mismatches |
| `DEDVIA_FY2526` | `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | 211 | PASS (`OK`, `7.306s`); `check_mutations.py`: `101/101` killed; `make_manifest.py --check` `40` files |
| `SETOFF_FY2526` (discover) | `python -I -B -m unittest discover -s rulepacks\SETOFF_FY2526 -p "test*.py"` | 0 | exit `1` (`NO TESTS RAN` — expected baseline; custom runner) |
| `SETOFF_FY2526` (direct) | `python -I -B rulepacks\SETOFF_FY2526\test_pack.py` | 164 | PASS (`164/164`; sandbox p95 `4.151 ms` DUAL); `check_mutations.py`: `54/54` killed; `contract_probe.py`: exit `3` (`V08` `ici.credits`); `MANIFEST.sha256` `0` mismatches |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate` | 17 (+12 self-tests) | PASS (`17/17` vectors, `75` reading fields, `12/12` self-tests, `15/15` killed, `9` manifest files verified) |
| `app` (S1) | `python -I app\tests\run_all.py` | 181 | FAIL (`127` passed, `1` failed `T-HYG-03`, `53` skipped `SKIPPED_NO_JDK`); `mutations_s1.py`: `93/127` killed (`34` Java-only survived); `make_manifest.py --check` `manifest OK` |
| `docs/security` | `python -I docs\security\tests\run_all.py` | 350 | FAIL (`342` passed, `1` failed CRLF byte length, `7` `[WinError 1314]` symlink errors); `test_checker.py` `244/244`; `--docs` mutations `46/46`; `check_threat_model.py` `--no-baseline` `80/81` killed (`1` equiv `M072`); default `check_mutations.py` exit `2` on baseline; `verify_source_claims.py --repo .` exit `1`; `make_manifest.py --verify` `RESULT: OK` |
| `qa` | `python -I -B -m unittest discover -s qa\tests -p "test*.py"` | 80* (+hang) | `test_properties.py` `11/11` PASS; `test_hostile.py` `27/27` PASS; `test_units.py` `38/39` (`1` fail Windows path sep); `test_verify_delivery.py` `3` PASS then hung on `vd_run.py` `taskkill` in sandbox; `check_mutations.py --validate` `97` edits OK (full execution NOT RUN due to baseline hang); `verify_delivery.py . --static-only` `REJECT` (`S1:29 S2:4 S3:5 W:1`) |

## Session 2 start

Date: 2026-12-16 13:15 IST   Python: `Python 3.12.10`   Merged: `origin/main` `59a3b08` (fast-forward from `8dc64dd`; clean merge, 0 conflicts).
*(Note: prior uncommitted `qa/` modifications on `dev-03/work` from `2026-12-15` preserved untouched in local `git stash@{0}` before switching to `neon/work`.)*

| check | command | result |
|---|---|---|
| Seal check | `git rev-parse HEAD:taxdesk` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (OK) |
| Full test runner | `python -I -B integration\run_all_tests.py` | `SUMMARY: 16/16 suites PASSED; failed=[]` (`259` tests across 16 suites: `integration/tests` 22, `RETURN_INPUT_V1` 8, `COMPUTE_RESULT_V1` 9, `ICI_0_1_1` 10, `PACK_MANIFEST_V1` 7, `ENGINE_PROTOCOL_V1` 7, `HPOS_FY2526` 118, `SALEXEMP_FY2526` 10, `SETOFF_FY2526` 2, `LIABILITY_FY2526` 35, `ASSEMBLER_FY2526` 10, `integration/engine` 9, `integration/platform` 6, `integration/contract_tests` 1, `web/tests` 2, `ops/tests` 3) |
| Repo scan | `python -I -B integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |

Work order (Session 2): `U0` [complete: `SALPERQ` + `SALEXEMP` M2 + `HPOS` M3 + `DEDVIA` intake report] -> `U2` (coverage matrix) -> `U3` (`workings` model) -> `U4` (`prepush.cmd`/`prepush.py`) -> `U5` (known-gap burn-down) -> `T1` -> `T2` -> `T3` -> `T4` -> `T5` -> `T7`. Holding `U00`, `U1`, `T6`, `N6` until scan-fixed developer SHAs / main pack landings / `freeze v1.1` arrive.

- **`U0.1` Complete (`SALPERQ_FY2526` wiring):** Pushed `7be39f9` to `origin/neon/work`. Report: `contrib/DEV-11/U0_SALPERQ_REPORT.md`, `_HANDOFF.md`.
- **`U0.2` Complete (`SALEXEMP_FY2526` M2 wiring):** Pushed `598b21e` to `origin/neon/work`. Report: `contrib/DEV-11/U0_SALEXEMP_REPORT.md`, `_HANDOFF.md`.
- **`U0.3` Complete (`HPOS_FY2526` M3 wiring):** Pushed `47eaca2` to `origin/neon/work`. Report: `contrib/DEV-11/U0_HPOS_REPORT.md`, `_HANDOFF.md`.
- **`U0.4` Complete (`DEDVIA_FY2526` M2 intake audit):** Pushed `90decbd` to `origin/neon/work`. Report: `contrib/DEV-11/U0_DEDVIA_INTAKE_REPORT.md`, `_HANDOFF.md`.
- **`U2` Complete (`ASSEMBLER` coverage matrix):** Pushed `c6001b1` to `origin/neon/work`. Report: `contrib/DEV-11/U2_COVERAGE_MATRIX_REPORT.md`, `_HANDOFF.md`.
- **`U3` Complete (Explain / Workings model):** Pushed `f974bfa` to `origin/neon/work`. Report: `contrib/DEV-11/U3_WORKINGS_REPORT.md`, `_HANDOFF.md`.
- **`U4` Complete (Local Pre-Push Gate):** Pushed `6472fa6` to `origin/neon/work`. Report: `contrib/DEV-11/U4_PREPUSH_GATE_REPORT.md`, `_HANDOFF.md`.
- **`U5` Complete (Known-Gap Burn-Down):** Pushed `fa37c39` to `origin/neon/work`. Report: `contrib/DEV-11/U5_GAP_BURNDOWN_REPORT.md`, `_HANDOFF.md`.
- **`T1` Complete (E2E HTTP Regression):** Pushed `d24ca77` to `origin/neon/work`. Report: `contrib/DEV-11/T1_E2E_HTTP_REPORT.md`, `_HANDOFF.md`.
- **`T2` Complete (Engine Robustness):** Hardened `EngineWorkerClient` (`request_timeout_ms` deadline + force-kill + pipe-close respawn, `proc.stdin.flush()`) & `EngineWorkerPool.close()` (`0` orphan workers), added `integration/engine/test_robustness.py` (7 scenarios), `26/26` orchestrator/worker mutants killed, `PREPUSH: PASS`. Pushed `f4ef531` to `origin/neon/work`. Report: `contrib/DEV-11/T2_ENGINE_ROBUSTNESS_REPORT.md`, `_HANDOFF.md`.
- **`T3` Complete (Platform Hardening):** Verified `app/redteam/patches/` absent; hardened `integration/platform/{server.py,router.py,store.py}` against header-budget overflow (`431`), duplicate `Content-Length` / `Transfer-Encoding` smuggling (`400`), slow-client timeouts (`408`/`400`), `X-Real-IP` spoof bypass (`trust_proxy=False`), Cookie CSRF (`__Host-td_sid` `HttpOnly; Secure; SameSite=Strict`), login session fixation, error path leaks, and `audit_events` PAN/email leakage; verified raw HTTP/1.1 `204` keep-alive framing; `test_rest_attacks.py` `5/5`, `check_mutations.py` `32/32` killed, `16/16` suites PASS, `PREPUSH: PASS`. Report: `contrib/DEV-11/T3_PLATFORM_HARDENING_REPORT.md`, `_HANDOFF.md`.
- **Next (`T4`):** SQLite operations (`integration/platform/backup.py`, verified `.backup()` + `integrity_check` + WAL checkpoint, forward-only checksummed migrations, crypto-shred erasure test, `>= 20` mutants).

## Steps

Scope expanded on 2026-12-15 by founder instruction to cover FULL Stage A + remaining `DEV-01..DEV-10` deliverables (keeping strict dependency order and `R18` protected paths `taxdesk/`, `legacy/`, `qa/`, `.github/`, `team/`, root files, `ICI_0_1/` intact; protected-path proposals go under `contrib/DEV-11/PROPOSALS/`). Note: `S1.0..S1.5` below aligned directly with `MASTER_PROMPT.md` Section 7.

- [x] `S0` — Orientation, baseline, state files (2026-12-15, commit `d1dc9ba` / `80759f7` pushed to `origin/neon/work`, 5 files added in `contrib/DEV-11/`)
- [x] `S1.0` — Repo self-scan & manifest tools (`integration/scan_repo.py`, `integration/make_manifest.py`, `integration/tests/`: `20/20` tests, `30/30` mutants, `manifest OK: 9 files`, `scan_repo: CLEAN`, commit `d4b8f02` pushed to `origin/neon/work`)
- [x] `S1.1` — `RETURN_INPUT_V1` contract (`rulepacks/_contracts/RETURN_INPUT_V1/`: `16` valid, `24` invalid, `6/6` unittest OK covering all `30` golden cases, `29/29` mutants killed, `53` manifest files OK, `scan_repo: CLEAN`, commit `9317c4d` pushed to `origin/neon/work`)
- [x] `S1.2` — `COMPUTE_RESULT_V1` contract (`rulepacks/_contracts/COMPUTE_RESULT_V1/` + real pack envelope embedding, `7/7` tests, `32/32` mutants, `86da5bd`)
- [x] `S1.3` — `ICI_0_1_1` contract (`rulepacks/_contracts/ICI_0_1_1/`, `CHANGE_LIST.md`, 0.1->0.1.1 converter + `8/8` tests, `28/28` mutants, `91d2720`)
- [x] `S1.4` — `PACK_MANIFEST_V1` contract (`rulepacks/_contracts/PACK_MANIFEST_V1/`, `scan_repo` fix, `7/7` tests, `26/26` mutants, `9ae0d66`)
- [x] `S1.5` — `ENGINE_PROTOCOL_V1` contract (`rulepacks/_contracts/ENGINE_PROTOCOL_V1/`, `7/7` tests, `26/26` mutants, `b0fe8d8`)
- [x] `S2` — `HPOS_FY2526` + `LIABILITY_FY2526` promotion (`98e320e`), `SETOFF_FY2526` r3 (`V08->V09` fixed, `54/54` mutants) + `SALEXEMP_FY2526` (`25/25` mutants, `8ed8746`)
- [x] `S3` — `ASSEMBLER_FY2526` (`35` files, `9/9` tests across 30 golden + 12 ITR + Fraction oracle, `26/26` mutants) + `integration/engine/` (`ENGINE_PROTOCOL_V1` worker, live manifest pinning, `5/5` tests, `22/22` mutants)
- [x] `S4/S5` — Platform HTTP backend + persistence + auth/RBAC/tenancy/audit server (`integration/platform/`: `28` integration manifest files, all `36` OpenAPI endpoints, `ENGINE_PROTOCOL_V1` worker pool, `6/6` functional & REST attack suites OK, `24/24` mutants killed; Java tests `SKIPPED_NO_JDK` per `Q11-001`)
- [x] `S6` — Web UI (`web/`: `15` manifest files, strict CSP, `SC01..SC09`, bilingual `en`/`hi` `DRAFT_TRANSLATION`, Indian string formatting, `2/2` static/HTTP tests OK, `22/22` mutants killed, `scan_repo: CLEAN`)
- [x] `S7` — Security, privacy & ops (`docs/privacy/` DPDP drafts, `ops/` templates, `integration/contract_tests/`, `integration/run_all_tests.py` `16/16` suites `221` tests OK, `ASSEMBLER` `10/10` + `26/26` mutants, `PROPOSALS/` for `DEV-09`/`DEV-10`)
- [x] `S8` — (`N1`) Full-stack live E2E + automated browser QA (`3` headless Chromium runs on live server, `0` console/CSP/3rd-party/`4xx`/`5xx`, `NOT_REPRESENTATIVE` loopback concurrency benchmark on `i5-1235U`, `16/16` suites `221` tests, `124/124` owned mutants killed) — commit `69fb91c`
- [x] `N2` — Self-audit of all `14` `S0..S8` reports -> `contrib/DEV-11/SELF_AUDIT.md` (re-ran all `16` test suites, `16` mutation suites `578/578`, `13` manifests, `app/S1`, `docs/security`, `qa/` non-hanging subsets, `golden_runner`; fixed `6 -> 7` file count in `S3_PIPELINE_ENGINE_REPORT.md`; cataloged `SNAPSHOT_NOT_EXPECTED_VALUE`)
- [x] `N3` — Pack Intake Gate (`integration/engine/pack_intake.py` read-only 7-gate checker, reading-level histogram, 12-vector hostile suite, table & `--json` output, `integration/engine/PACK_WIRING_GUIDE.md`; `integration/engine` `9/9` tests, `23/23` intake mutants + `22/22` engine mutants killed)
- [x] `N4` — Contract/Pipeline Wiring Plan (`contrib/DEV-11/WIRING_PLAN.md` + `contrib/DEV-11/PROPOSALS/DEV06_M2_API_AND_PACK_HOOKS.md` + additive `v1.1` drafts under `RETURN_INPUT_V1`, `ICI_0_1_1`, `COMPUTE_RESULT_V1` `proposals/v1_1/` keeping all existing valid examples valid)
- [x] `N5` — Windows one-click runner (`integration/run_taxdesk.cmd` + CRLF/no-PowerShell test in `integration/tests/test_run_taxdesk_cmd.py`; verified live `cmd.exe --test-only` `16/16` suites / `233` tests, `30/30` mutants killed, `37` manifest files)
- [x] `U0.1` — Wired `SALPERQ_FY2526` (`v0.1.0`, `pack_intake.py` PASS) into `integration/engine/config.json`, `ASSEMBLER_FY2526` (`R-ASM-04`, per-regime `SALEXEMP` merge, `ADR-011` `OQ-PERQ-*`, `V13..V15`, `29/29` mutants, `38` manifest files), `RETURN_INPUT_V1/proposals/v1_1/` (`58` manifest files, `29/29` mutants), and `integration/platform/test_platform.py` (`16/16` suites / `260` tests PASS, `scan_repo: CLEAN`)
- [x] `U0.2` — Re-verified `SALEXEMP_FY2526` M2 (`v0.2.0`, `pack_intake.py` PASS, `40/40` mutants, `71` files), wired `"salary_exemptions"` M2 schedules + workings into `ASSEMBLER_FY2526` (`V16`, `30/30` mutants, `39` manifest files), extended `RETURN_INPUT_V1/proposals/v1_1/` (`salary_exemptions_ext`, `29/29` mutants), and added live API regression test (`16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U0.3` — Re-verified `HPOS_FY2526` M3 (`v0.3.0`, `47/47` mutants, `118/118` tests), wired `other_sources_unmodelled_category` + verified 2-SOP `200000.00` aggregate cap (`V17`, `V18`, `31/31` `ASSEMBLER` mutants, `41` manifest files), extended `RETURN_INPUT_V1/proposals/v1_1/` (`other_sources_ext.unmodelled_category`, `29/29` mutants, `58` files), and added TCP API regression test (`16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U0.4` — Recorded `DEDVIA_FY2526` (`v0.2.0`) `pack_intake.py` `FAIL` (`5_NO_FLOAT_OR_NET_EXEC` + `6_RUN_HOSTILE_INPUTS`) alongside passing `235` tests / `115/115` mutants / `44` manifest files in `contrib/DEV-11/INTAKE_DEDVIA_FY2526.md` (+ `U0_DEDVIA_INTAKE_REPORT.md`, `_HANDOFF.md`); left `DEDVIA_FY2526` untouched and held M2 `80EEB` wiring (`16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U2` — Built `integration/engine/coverage_matrix.py`, `test_coverage_matrix.py` (`13/13` engine tests), and `check_coverage_matrix_mutations.py` (`22/22` mutants), generating `contrib/DEV-11/COVERAGE_MATRIX.{md,json}` (`25/30` golden calc, `2/12` ITR calc, `0` approved, `40` manifest files, `16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U3` — Added `U3` explainability metadata (`inputs`, `outputs`, live pack `parameters` with `citations` and `reading_level`, `pii_redacted: true`, dual `HPOS` steps) to `ASSEMBLER_FY2526` `workings` with zero numeric output changes (`12/12` tests, `38/38` mutants, `41` manifest files, updated `bundle_sha256` in `COVERAGE_MATRIX.{md,json}`, `16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U4` — Built `integration/prepush.py` + `integration/prepush.cmd` (`git_clean`, `taxdesk_seal`, `dev11_namespace`, `14/14` `manifests`, `scan_repo`, `run_all_tests`), `test_prepush.py` (`26/26` tests), `check_prepush_mutations.py` (`22/22` mutants), `44` manifest files, live `PREPUSH: PASS` (`16/16` suites PASS, `scan_repo: CLEAN`)
- [x] `U5` — Burned down H/M gaps in `DEV-11` paths (`scan_repo.py` `G-INT-02` `32/32` mutants, `pack_intake.py` `G-ENG-01` `24/24` mutants, `worker.py`/`server.py` `G-ENG-02`/`G-PLT-01`, `test_prepush.py` isolation) and wrote external proposals under `contrib/DEV-11/PROPOSALS/` + updated `SELF_AUDIT.md` & `integration/GAPS.md` (`PREPUSH: PASS`)
- [x] `T1` — Built `integration/platform/e2e_regression.py`, `test_e2e_regression.py` (`8/8` platform tests), and `check_e2e_mutations.py` (`22/22` mutants) executing all `30` golden (`25` calc / `5` blocked) and `12` ITR (`2` calc / `10` blocked) cases over live TCP (`POST /api/v1/compute` + stored-return lifecycle, `ETag`/`If-Match`, `Idempotency-Key`, repeat-hash determinism, `0` floats, `claims=false`, `SNAPSHOT_NOT_EXPECTED_VALUE`, `47` integration manifest files, `PREPUSH: PASS`)
- [x] `T2` — Hardened `worker.py` (`request_timeout_ms` kill+respawn, `stdin.flush()`, clean dead-pipe reap) & `EngineWorkerPool.close()`, added `test_robustness.py` (7 scenarios: crash, timeout, `503` pool exhaustion, malformed/oversize frames, shutdown zero orphans, external kill restart, startup manifest tamper), `26/26` mutants killed, `48` integration manifest files, `PREPUSH: PASS`
- [x] `T3` — Hardened `integration/platform/{server.py,router.py,store.py}` (`431` max header budget, dup CL / TE smuggling, `408` slowloris timeout, `trust_proxy=False`, `__Host-td_sid` hardened cookie + CSRF, login session fixation revocation, path/PII redaction, verified HTTP/1.1 `204` keep-alive wire framing), `test_rest_attacks.py` (`5/5`), `check_mutations.py` (`32/32` killed), `PREPUSH: PASS`

## READY_FOR_REVIEW

`N2` (`e37dcd3`), `N3` (`859e26f`), `N4` (`ca99c89`), `N5` (`95267fc` + `tmp\taxdesk_local.db` polish) complete on `neon/work`; awaiting founder `"pack X landed on main"` before `N6`

## Deviations & Ownership Boundaries (`F-A`, `F-B`, `F-C`)

- **`F-A` Deviation (`SETOFF_FY2526` `r3`):** During `S2.2` (`8ed8746`), `DEV-11` edited existing `DEV-03` pack `rulepacks/SETOFF_FY2526/` additively to fix `contract_probe.py` (`V08->V09`). Team Lead accepted this additive fix as a one-time deviation. From `2026-12-15` (`N1`) onward, `HPOS_FY2526`, `LIABILITY_FY2526`, `SALEXEMP_FY2526`, `SETOFF_FY2526`, `DEDVIA_FY2526`, and all incoming rulepacks belong exclusively to Claude developers (`DEV-01..05`); `DEV-11` NEVER edits them directly and submits proposals under `contrib/DEV-11/PROPOSALS/`.
- **`F-B` Decision (`ADR-014` Draft):** Python stdlib HTTP + SQLite WAL + `ENGINE_PROTOCOL_V1` subprocess pool (`integration/platform/`, `integration/engine/`) is accepted as the **Stage A stack**; Java + MySQL (`app/src/`, `app/db/`) is deferred to Stage B. Recorded in `contrib/DEV-11/ADR-014_STAGE_A_PYTHON_SQLITE_DRAFT.md`.
- **`F-C` Freeze (`web/`, `ops/`, `docs/privacy/`, `integration/contract_tests/`):** After this `N1` (`S8`) push, `web/` belongs to `DEV-08`, `ops/` and `docs/privacy/` belong to `DEV-07`, and `integration/contract_tests/` belongs to `DEV-10`. Active `DEV-11` paths going forward: `rulepacks/_contracts/` (except frozen `ICI_0_1/`), `rulepacks/ASSEMBLER_FY2526/`, `integration/**` (except `integration/contract_tests/`), and `contrib/DEV-11/`.

## Decisions

- `D11-001` — Adopted reduced `ADDENDUM` scope initially in S0 (superseded by `D11-005`) — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`
- `D11-002` — Recorded `Q11-001` (missing JDK) & `Q11-002` (Windows Store Python alias); keep plain `python` in `cmd.exe` docs (`R20`) — `contrib/DEV-11/QUESTIONS.md`
- `D11-003` — Preserved all sealed and out-of-scope baseline trees untouched despite Windows baseline findings — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`
- `D11-004` — Unpacked `incoming-zips/` legacy packs only into external scratch directory outside `<repo>` — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`
- `D11-005` — Expanded `DEV-11` scope on founder instruction (`2026-12-15`) to include remaining `DEV-01..DEV-10` tasks in strict dependency order (`S1` contracts first), proposing protected-path changes under `contrib/DEV-11/PROPOSALS/` (`Q11-003`) — `contrib/DEV-11/PROGRESS.md`
- `D11-006` — Adopted Team Lead rulings `F-A` (`SETOFF` deviation logged; pack ownership freeze), `F-B` (Stage A Python+SQLite `ADR-014_STAGE_A_PYTHON_SQLITE_DRAFT.md`), and `F-C` (`web/`/`ops/`/`docs/privacy/` freeze post-`S8`) — `contrib/DEV-11/ADR-014_STAGE_A_PYTHON_SQLITE_DRAFT.md`

## Open questions

(see `contrib/DEV-11/QUESTIONS.md` for `Q11-001` through `Q11-004`)

## Top gaps

1. **H — Missing JDK (`Q11-001`):** No `java` binary exists on this machine; `53` `app/` Java tests skip (`SKIPPED_NO_JDK`) and `34` Java mutants survive (`B07`, `B08`, `J01..J32`). Blocks `S5` exit gate (`app/GAPS.md` G-17).
2. **H — Upstream ICI Contract & Pack Drift:** `SETOFF_FY2526` uses a custom runner and `contract_probe.py` exits `3` (`V08` `ici.credits`); `DEDVIA_FY2526` relies on assumed ICI paths (`G-01`); `ICI_0_1` has peer findings (`DEV-03/ICI_PEER_CHECK`).
3. **H — Zero Independent Approvals:** `0` of `30` golden cases and `0` of `12` ITR reviewer cases have CA approval; `DEDVIA` `G-04` and `SETOFF` `G-03` carry unresolved `ADR-011` rupees differences (`Rs 1,10,000 vs 70,000`, `Rs 40,000 vs 35,000`, `Rs 5,000`).
4. **M — Platform S1 Repository & Security Gaps (`app/GAPS.md`):** Strict JSON/HTTP hardening (`G-18`), audit verification (`G-07`), and escalation enforcement (`G-10`) do not exist yet; `T-HYG-03` fails at integrated repo root.
5. **M — Windows Sandbox Test Friction (`docs/security`, `qa/`):** `[WinError 1314]` symlinks + CRLF break `docs/security` baseline (`8/350`) and `qa/vd_run.py` `taskkill` hangs `test_verify_delivery.py` in this sandbox; `docs/security/GAPS.md` `G01` (`verify_source_claims.py` exit `1`) remains open.

## NEXT ACTION

- **S1.2 Complete (`COMPUTE_RESULT_V1`, commit `86da5bd`):** Built `rulepacks/_contracts/COMPUTE_RESULT_V1/` (`49` files + `MANIFEST.sha256`, `SPEC/DESIGN/DECISIONS/GAPS/OPEN_QUESTIONS`, `compute_result.schema.json` with `x-parameters`, `reference_model.py`, `14` valid + `22` invalid + `14` scenarios, `to_openapi_compute_result()`), `7` unit/oracle/hostile/live tests OK, `32/32` mutants killed, `scan_repo.py` CLEAN (0 findings), seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact. Reports: `contrib/DEV-11/S1_2_COMPUTE_RESULT_REPORT.md`, `_HANDOFF.md`.
- **S1.3 Complete (`ICI_0_1_1`, commit `91d2720`):** Built `rulepacks/_contracts/ICI_0_1_1/` (`49` files + `MANIFEST.sha256`, backwards-compatible minor extension of frozen `ICI_0_1` adding `filing_context`/R16 guard, `capital_gains.loss_remaining`, `business_profession.flags`, `STCG_NORMAL`/`ONLINE_GAMES_115BBJ`, `document_id`/`provenance`, `upgrade_from_0_1()`, and fail-closed `downgrade_to_0_1()`), `8` tests OK (upgraded all `17` valid `ICI_0_1` examples cleanly), `28/28` mutants killed, `scan_repo.py` CLEAN (0 findings), seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact. Reports: `contrib/DEV-11/S1_3_ICI_0_1_1_REPORT.md`, `_HANDOFF.md`.
- **S1.4 Complete (`PACK_MANIFEST_V1`, commit `9ae0d66`):** Built `rulepacks/_contracts/PACK_MANIFEST_V1/` (`43` files + `MANIFEST.sha256`, pinned ADR-012 stage/order validation, canonical `bundle_sha256`, `verify_repo_bindings()`, OpenAPI/result manifest projections) + fixed `integration/scan_repo.py` `HASH_CONTEXT_RE` for underscore hash keys (`30/30` integration mutants, `26/26` PM mutants, `scan_repo.py` CLEAN), verified live against repo contracts + `SETOFF_FY2526` + `DEDVIA_FY2526`. Reports: `contrib/DEV-11/S1_4_PACK_MANIFEST_REPORT.md`, `_HANDOFF.md`.
- **S1.5 Complete (`ENGINE_PROTOCOL_V1`, commit `b0fe8d8`, Stage A Complete):** Built `rulepacks/_contracts/ENGINE_PROTOCOL_V1/` (`43` files + `MANIFEST.sha256`, 4-byte `>I` framing matching `EngineBench.java` / `worker.py`, pre-allocation oversize header guard, chunked `read_exact`, `PING`/`COMPUTE`/`SHUTDOWN`, correlation checks, `serve_stream()`), `7` tests OK, `26/26` mutants killed, `scan_repo.py` CLEAN (0 findings), seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact. Reports: `contrib/DEV-11/S1_5_ENGINE_PROTOCOL_REPORT.md`, `_HANDOFF.md`.
- **S2.1 Complete (`HPOS_FY2526` & `LIABILITY_FY2526` Promotion, commit `98e320e`):** Promoted both legacy packs from scratch into full standard pack layout (`SPEC/DESIGN/DECISIONS/GAPS`, `reference_model.py`, `examples/`, `scenarios.json`, `make_manifest.py`, `MANIFEST.sha256`), fixed QA/repo-scan issues (`parse_float=Decimal`, `drive:` URLs removed, `ici_check` span bounds moved to `rules.json`, `importlib.util` sibling import, `sources.json` reading normalization, `checked_on` date support in `integration/scan_repo.py`). Verified `HPOS` `96/96` tests + `42/42` mutants, `LIABILITY` `35/35` tests + `63/63` mutants + frozen `ICI_0_1` parity, `integration` `20/20` + `30/30` mutants, live 4-pack + 6-contract `PACK_MANIFEST_V1` binding OK, `scan_repo.py` CLEAN. Reports: `contrib/DEV-11/S2_1_HPOS_LIABILITY_REPORT.md`, `_HANDOFF.md`.
- **S2.2 Complete (`SETOFF_FY2526` `r3` + `SALEXEMP_FY2526`, commit `8ed8746`):** Fixed `SETOFF_FY2526` `contract_probe.py` (`PROBE RESULT: OK`, exact `ICI_0_1` `V08->V09` reproduction) + `unittest discover` (`54/54` mutants killed), and built `SALEXEMP_FY2526` (`43` files + `MANIFEST.sha256`, `s.16(ia)` std ded, `s.16(iii)` PT, `s.10(13A)` Rule 2A HRA, `SCOPE_BLOCKED` on unmodelled perquisites, all `30` golden salary inputs + `ICI_0_1` + `Fraction` oracle + `25/25` mutants). Live 5-pack + 6-contract `PACK_MANIFEST_V1` binding OK; `scan_repo.py` CLEAN. Reports: `contrib/DEV-11/S2_2_SETOFF_SALEXEMP_REPORT.md`, `_HANDOFF.md`.

- **S3 Complete (`ASSEMBLER_FY2526` + `integration/engine/`):** Built `rulepacks/ASSEMBLER_FY2526/` (`35` manifest files, `9/9` tests OK across all 30 golden cases + 12 ITR-form cases + Fraction oracle + hostile JSON + R16/ADR-011, `26/26` mutants) and `integration/engine/` (`orchestrator.py` startup manifest verification, `worker.py` `ENGINE_PROTOCOL_V1` stdio server & `EngineWorkerClient`, `golden_runner.py`, `5/5` tests OK, `22/22` mutants, `integration/` `16` manifest files + `20/20` tests, `scan_repo: CLEAN`). Reports: `contrib/DEV-11/S3_PIPELINE_ENGINE_REPORT.md`, `_HANDOFF.md`.

- **S4/S5 Complete (`integration/platform/`, commit `cad0f87` + S4/S5):** Built runnable stdlib HTTP backend + SQLite WAL persistence implementing all `36` paths of `app/api/openapi.json`, `app/api/permissions.json` RBAC matrix, `app/config/params.json` limits, isolated `ENGINE_PROTOCOL_V1` worker pool, TOTP, PBKDF2, keyset cursors, `Idempotency-Key` state machine, `ETag`/`If-Match`, SHA-256 hash-chained `audit_events` + anchor check, same-origin `web/` static serving, `6/6` live HTTP + REST attack suites OK, `24/24` mutants killed, `scan_repo: CLEAN`. Reports: `contrib/DEV-11/S4_S5_PLATFORM_BACKEND_REPORT.md`, `_HANDOFF.md`.

### Next

- **S6 Complete (`web/`, commit `783df41` + S6):** Built vanilla ES module UI (`15` manifest files, strict CSP, zero inline script/style, `SC01..SC09`, EN/HI `DRAFT_TRANSLATION`, pure-string Indian rupee grouping, client-side R16 & `ADR-011` transparency, `2/2` static/HTTP tests OK, `22/22` mutants killed, `scan_repo: CLEAN`). Reports: `contrib/DEV-11/S6_WEB_UI_REPORT.md`, `_HANDOFF.md`.

### Next

- **S7 Complete (`docs/privacy/`, `ops/`, `integration/contract_tests/`, `ASSEMBLER` fix):** Added `docs/privacy/` (`7` manifest files, `DRAFT - needs lawyer review`), `ops/` (`13` manifest files, `UNTESTED_ON_TARGET`), `integration/contract_tests/` (`17` valid + `22` invalid frozen `ICI_0_1` matrix), `integration/run_all_tests.py` (`16/16` suites, `221` tests OK), fixed `ASSEMBLER_FY2526` `V07`/`V15` `SCOPE_BLOCKED` promotion & `as_of` date check (`10/10` tests, `26/26` mutants, `35` manifest files), and staged protected-path `PROPOSALS/`. Reports: `contrib/DEV-11/S7_PRIVACY_OPS_CONTRACTS_REPORT.md`, `_HANDOFF.md`.

### Next (`N1`..`N5` Complete -> `N6` HOLD)

- **`N1` / `S8` (`69fb91c`, merged into `origin/main`):** Fixed `web/` `payload.js`, `main.css`, `main.js`, `messages/{en,hi}.json`, `Orchestrator.__init__` eager `self.asm_mod._mods()`, and `server.py`/`router.py` (`request_queue_size=128`, `warm_all()`, `Keep-Alive: timeout=5, max=100`). Verified `16/16` suites (`221` tests), `124/124` owned mutants killed, live Chromium E2E runs (`0` console/CSP/3rd-party/`4xx`/`5xx`), and loopback benchmark (`NOT_REPRESENTATIVE`). Reports: `contrib/DEV-11/S8_E2E_BROWSER_REPORT.md`, `_HANDOFF.md`, `ADR-014_STAGE_A_PYTHON_SQLITE_DRAFT.md`.
- **`N2` (`e37dcd3`):** Audited all `14` `S0..S8` reports -> `contrib/DEV-11/SELF_AUDIT.md`; fixed `S3_PIPELINE_ENGINE_REPORT.md` file count (`6 -> 7`); re-ran `16/16` suites, `578/578` mutants across `16` suites, `13/13` manifests, and labeled self-computed numbers `SNAPSHOT_NOT_EXPECTED_VALUE`.
- **`N3` (`859e26f`):** Built read-only 7-gate `integration/engine/pack_intake.py` + `PACK_WIRING_GUIDE.md` + `test_pack_intake.py` + `check_pack_intake_mutations.py` (`integration/engine` `9/9` tests, `23/23` intake + `22/22` engine mutants killed).
- **`N4` (`ca99c89`):** Mapped Stage B/M2 packs in `contrib/DEV-11/WIRING_PLAN.md` + `PROPOSALS/DEV06_M2_API_AND_PACK_HOOKS.md` and added backward-compatible `proposals/v1_1/` drafts + tests under `RETURN_INPUT_V1` (`8/8` tests, `29/29` mutants), `ICI_0_1_1` (`10/10` tests, `28/28` mutants), and `COMPUTE_RESULT_V1` (`9/9` tests, `32/32` mutants).
- **`N5` (`95267fc` + DB path polish):** Built `integration/run_taxdesk.cmd` (default DB in gitignored `tmp\taxdesk_local.db`) + `integration/tests/test_run_taxdesk_cmd.py` (CRLF-safe/LF + no-PowerShell); verified live `cmd.exe --test-only` (`16/16` suites, `233` tests), `integration/tests` (`22/22`), `check_mutations.py` (`30/30`), and `integration/MANIFEST.sha256` (`37` files OK).
- **Next (`N6` — HOLD):** Await founder `"pack X landed on main"` before starting `N6` (`origin/main` is currently `69fb91c`; no new pack has landed).
