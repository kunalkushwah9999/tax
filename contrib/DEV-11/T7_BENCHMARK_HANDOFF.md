# T7 — Honest Loopback Benchmark Handoff (DEV-11 / Neon)

Date: 2026-12-16
Branch: `neon/work`
Status: **COMPLETE** (`NOT_REPRESENTATIVE`).

## What Landed

1. **`integration/platform/benchmark.py` & `integration/platform/test_t7_benchmark.py`:** Repeatable stdlib loopback runner + tests integrating `ops/loadtest/load_runner.py` (`collect_hardware_info`, `run_loadtest`, `assert_no_capacity_overclaim`) alongside warm compute (`50x`), parallel burst compute (`30x`), sequential & concurrent `600,000`-iteration PBKDF2 `register`/`login`, and concurrent `GET /api/v1/me` stall measurement.
2. **Performance Fixes (`integration/platform/{store.py,router.py}`):**
   - Released `TaxDeskStore._lock` during CPU-heavy `verify_password()` / `hash_password()` with atomic post-hash re-validation (`8` concurrent logins `5,706.54 ms -> 1,372.38 ms` wall time; `/me` max latency during logins `5,640.76 ms -> 10.47 ms`).
   - Added `_project_openapi_fast()` in `EngineWorkerPool` keeping full `COMPUTE_RESULT_V1.validate()` checking while removing recursive `copy.deepcopy()` overhead on single-owner IPC JSON (burst-30 wall `627.56 ms -> 547.82 ms`, warm p50 `32.96 ms -> 29.08 ms`).
3. **Verification:**
   - `test_t7_benchmark.py`: `3/3` OK; `check_t7_mutations.py`: `20/20` mutants killed.
   - `check_mutations.py`: `32/32` killed; `check_result_export_mutations.py`: `22/22` killed; `prepush.cmd`: `PREPUSH: PASS`.

## Next Item / Held Queue (`DEV-11`)

All self-queued `U0.1..U0.4`, `U2..U5`, `T1..T5`, `T7` items are complete on `neon/work`. Remaining items stay strictly on HOLD until external triggers land:
- **`U00`:** Await scan-fixed SHA of `dev-04/work` (`CGSTCG`/`CGOTHER` etc.) before re-intaking.
- **`U1`:** Await CG packs landing on `origin/main`.
- **`T6`:** Await Team Lead `"freeze v1.1"` signal.
- **`N6`:** Await founder `"pack <NAME> landed on main"`.
