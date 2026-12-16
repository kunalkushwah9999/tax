# T7 — Honest Loopback Benchmark & Bottleneck Optimization Report (DEV-11 / Neon)

Date: 2026-12-16 (`measured_on`: `2026-12-16T12:27:00Z` / `2026-12-16T12:32:02Z`)
Branch: `neon/work`
Status: **NOT_REPRESENTATIVE** (synthetic localhost measurement on developer laptop; never extrapolates production capacity).

## 1. Environment & Methodology

- **OS:** Windows 11 (`Windows-11-10.0.26300-SP0`)
- **Python:** `Python 3.12.10` (`-I -B`)
- **CPU:** `12th Gen Intel(R) Core(TM) i5-1235U` (`12` logical cores)
- **RAM:** `21,130,235,904` bytes (~`19.7 GiB`)
- **Target:** `127.0.0.1` loopback against real `integration/platform/server.py` (`TaxDeskHTTPServer`) backed by WAL SQLite temp DB (`pbkdf2_iterations=600000` default for benchmark, `warm_workers=True` with `EngineWorkerPool(size=4)`).
- **Tools used:** `ops/loadtest/load_runner.py` v1.1.0 (unmodified read-only) and repeatable harness `integration/platform/benchmark.py`.

## 2. Profiling Findings & Optimizations Applied (`DEV-11` Paths Only)

1. **`TaxDeskStore.login()` & `change_password()` (`integration/platform/store.py`):**
   - **Bottleneck:** Coarse store mutex `self._lock` was previously held across CPU-bound `verify_password()` / `hash_password()` (`600,000` PBKDF2-HMAC-SHA256 iterations taking ~`660–725 ms`), serializing concurrent logins on SQLite's lock and blocking fast token-authenticated calls (`GET /api/v1/me`) behind auth traffic.
   - **Fix:** Moved `verify_password()` and `hash_password()` outside `self._lock`, re-acquiring `self._lock` afterward to atomically re-validate `locked_until_ms`, `ip_hits`, active status, and `password_hash` freshness (`409` on concurrent password change) before committing.
2. **`EngineWorkerPool.run_compute()` (`integration/platform/router.py`):**
   - **Bottleneck:** `cProfile` on 20 warm `POST /api/v1/compute` calls showed `to_openapi_envelope()` consuming ~`19 ms / 48 ms` (~40% of total parent-side request time), driven by ~`11.3 ms` of recursive `copy.deepcopy()` across ~50,000 dict/list nodes per call on already freshly deserialized worker IPC JSON.
   - **Fix:** Added `_project_openapi_fast()` preserving full `COMPUTE_RESULT_V1.validate(cr_doc)` contract checking and forced-false `claims`, while projecting the single-owner IPC JSON cleanly without redundant `copy.deepcopy()`.

## 3. Observed Measurements (`NOT_REPRESENTATIVE`)

### Before vs. After (Same Machine, `600,000` PBKDF2 Iterations, WAL SQLite)

| Workload | Before | After | Observed Change |
|---|---:|---:|---|
| 8 Concurrent Logins (wall time) | `5,706.54 ms` | `1,372.38 ms` (final `benchmark.py`) / `1,127.78 ms` (direct run) | Concurrent PBKDF2 scales across CPU cores instead of serializing |
| 8 Concurrent Logins (`p50` / `max`) | `2,755.68` / `5,702.46 ms` | `1,080.37` / `1,366.48 ms` | Tail latency cut by >4x |
| `GET /api/v1/me` probe max during 8 logins | `5,640.76 ms` | `10.47 ms` (`7.49 ms` direct run) | Token lookups no longer block behind PBKDF2 auth |
| Warm Keep-Alive Compute (`n=50`) | `p50=32.96 ms`, `p95=40.38 ms`, `max=119.05 ms` | `p50=29.08 ms`, `p95=36.16 ms`, `approx_rps=32.6` | Eliminated `copy.deepcopy` tail spikes |
| Parallel Burst-30 Computes (`30/30` HTTP `200`) | `wall=627.56 ms`, `p95=547.30 ms`, `max=564.08 ms` | `wall=547.82 ms`, `p50=262.53 ms`, `p95=441.56 ms`, `max=472.37 ms` | Clean `30/30` success with lower tail variance |
| Sequential Register (`n=8`, 600k PBKDF2) | `p50=674.57 ms` (`n=5`) | `p50=661.99 ms`, `p95=694.02 ms` | Single-request OWASP `600k` PBKDF2 CPU baseline |
| Sequential Login (`n=5`, 600k PBKDF2) | `p50=677.04 ms` | `p50=665.31 ms`, `p95=723.28 ms` | Single-request OWASP `600k` PBKDF2 CPU baseline |

### `ops/loadtest/load_runner.py` Verification

1. **`python -I -B ops\loadtest\load_runner.py --self-test --self-test-seconds 5`** (`2026-12-16T12:27:00Z`, `pbkdf2_iterations=1000`, `concurrency=2`, `think_ms=2200`): `total_requests=30`, `error_count=0`, `rate_limited_429_count=0`, `status="NOT_REPRESENTATIVE"`; `anonymous_compute` p50 `61 ms`, `return_compute` p50 `63 ms`, `returns_list` p50 `0 ms`.
2. **Integrated `ops_loadtest_stage` inside `benchmark.py`** (`2026-12-16T12:32:02Z`, `pbkdf2_iterations=600000`, `concurrency=2`, `iterations_per_worker=2`, `think_ms=0` after prior 8 registrations on `127.0.0.1`): `total_requests=14`, `error_count=0`, `rate_limited_429_count=2` (honestly hitting `ratelimit.register_per_ip_per_hour=10` on loopback after 10 cumulative IP registrations); `anonymous_compute` `p50=30 ms`, `return_compute` `p50=46 ms`, `returns_list` `p50=0 ms`, `login` `p50=875 ms` (at 600k PBKDF2), `register` `p50=0 ms` / `p95=938 ms`.

## 4. Tests, Mutations & Gate Checks (Observed After Final Edit)

- `python -I -B integration\platform\test_t7_benchmark.py` -> `Ran 3 tests in 5.377s OK` (contract schema, `NOT_REPRESENTATIVE` + `assert_no_capacity_overclaim`, 30/30 burst, concurrent wrong-password lockout safety under lock-free PBKDF2, fast projection claims-false check).
- `python -I -B integration\platform\check_t7_mutations.py` -> `mutants planted: 20, killed: 20`.
- Existing platform regression & security suites: `test_platform` (`3/3`), `test_rest_attacks` (`5/5`), `test_e2e_regression` (`2/2`), `test_result_export` (`2/2`), `check_mutations.py` (`32/32` killed), `check_result_export_mutations.py` (`22/22` killed).
- `integration\prepush.cmd` -> `PREPUSH: PASS` (`16/16` suites PASSED, `14/14` manifests OK, `scan_repo: CLEAN`, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact).

## 5. Boundaries

- Zero edits to `ops/`, `taxdesk/`, `app/`, `web/`, or external rulepacks.
- All product/approval flags remain `false` (`0/30` golden, `0/12` ITR CA-approved; `SNAPSHOT_NOT_EXPECTED_VALUE`; benchmark `NOT_REPRESENTATIVE`).
