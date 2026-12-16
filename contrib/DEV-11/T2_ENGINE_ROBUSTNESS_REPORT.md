# T2 Report - Engine Robustness & Crash Recovery (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Fixed & Verified

Hardened `ENGINE_PROTOCOL_V1` worker lifecycle and added named robustness tests covering all 7 `T2` failure scenarios:

- **`integration/engine/worker.py`:**
  - Enforced configurable `request_timeout_ms` (`15000` default, `max(compute.deadline_ms, 5000)` in pool, configurable down to ms in tests) via background IO thread + `t.join(timeout)`: hung workers are force-killed (`self.close(force=True)` + `t.join(0.5)`), raise `ProtocolError("WORKER_TIMEOUT", ...)`, and respawn cleanly on subsequent calls.
  - Fixed `SHUTDOWN` flush pipe (`proc.stdin.flush()` replacing incorrect `proc.stdout.flush()`).
  - Closed dead subprocess pipes inside `start()` when respawning after an external crash (`0` ResourceWarnings / leaked descriptors), alongside `pid` & `is_alive()` helpers.
- **`integration/platform/router.py` (`EngineWorkerPool`):**
  - Tracks all created `self._clients` so `close()` guarantees termination of every worker process including in-flight ones during shutdown, and `finally:` closes any client returned after pool close.
- **`integration/engine/test_robustness.py` (7 named tests):**
  1. `test_worker_crash_mid_request_recovers_on_next_call`
  2. `test_hung_worker_timeout_kills_process_and_respawns`
  3. `test_pool_exhaustion_returns_503_without_deadlock`
  4. `test_oversized_and_malformed_frames_fail_closed`
  5. `test_graceful_shutdown_kills_workers_zero_orphans`
  6. `test_restart_after_external_worker_kill`
  7. `test_manifest_tamper_at_startup_refused` (standard 2-col & legacy 3-col manifests)
- **`integration/engine/check_mutations.py` (`26` mutants):** Expanded orchestrator + worker mutants from `22` to `26` (`26/26` killed).

## 2. Files Added or Modified

- Added: `integration/engine/test_robustness.py`, `contrib/DEV-11/T2_ENGINE_ROBUSTNESS_REPORT.md`, `contrib/DEV-11/T2_ENGINE_ROBUSTNESS_HANDOFF.md`.
- Modified: `integration/engine/{worker.py,check_mutations.py}`, `integration/platform/router.py`, `integration/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `taxdesk/**`, `legacy/**`, `rulepacks/**`, `web/**`, `ops/**`, `docs/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...` / `cmd.exe`) | Result |
|---|---|---|
| Robustness unit tests | `integration\engine\test_robustness.py -v` | `Ran 7 tests in ...s` -> `OK` (`0` warnings) |
| Orchestrator/worker mutants | `integration\engine\check_mutations.py` | `mutants planted: 26, killed: 26` |
| Full prepush gate | `cmd /d /c integration\prepush.cmd` | `PREPUSH: PASS` (`16/16` suites, `14/14` manifests, `scan_repo: CLEAN`, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`) |

## 4. What I Did NOT Do

- Did not change `ENGINE_PROTOCOL_V1` wire format or tax computation rules.
- Did not adjust `app/config/params.json` (`app/` is outside `DEV-11`).
