# Performance Benchmarks (`docs/testing/PERFORMANCE_BENCHMARKS.md`)

**Label:** **`NOT_REPRESENTATIVE`** (ephemeral localhost laptop measurements only; NOT a production SLA or cloud VM capacity claim).

## Environment
- Host: `12th Gen Intel(R) Core(TM) i5-1235U` (`12` logical CPUs), `19 GiB` RAM, Linux
- Runtime: `Python 3.14.11` + C++20 `-O3` (`pool_size=4` per period), `:memory:` SQLite, no TLS proxy, fresh TCP `HTTPConnection` per request (no keep-alive pooling)

## Simulation Run Summary (`simulate_1950_cases.py`, seed `20261224`)
- Total requests/cases: **`1,950`** (`1,950` passed, `0` failed)
- Wall time: **`19.162 s`** (`101.8 RPS` overall, incl. PBKDF2 auth registration & 10-thread concurrency batch)
- Overall HTTP latency: **`p50 = 8.411 ms`**, **`p95 = 18.697 ms`**, **`p99 = 107.366 ms`**
- Peak Python `tracemalloc`: **`17.8 MB`**

## Measured Bottleneck Observed
- `concurrency` (`50` mixed DAG + verified requests across `10` concurrent threads): `p50 = 101.872 ms`, `p95 = 128.603 ms`, `p99 = 136.498 ms`.
  - Root cause: `pool_size=4` C++ workers queued behind `10` threads + Python GIL contention on `py_verifier_v2.py` + per-request TCP handshake without HTTP keep-alive.
- Micro-benchmarks (`docs/tax-engine/PERFORMANCE.md`):
  - `very_high_complexity_cold`: `p50 = 3.737 ms`, `p95 = 10.815 ms`
  - `vhc_full_cache_hit`: **`p50 = 0.178 ms` (~21× faster)**
  - `tds_recon_10k_rows` (`20,000` total records): **`69.36 ms`** (`O(N)`)

## Recommended Production Tuning (Measure on Target VM)
- Match C++ worker pool size to container CPU cores and use multi-worker process model behind Nginx TLS keep-alive.
- Never bypass input validation, tenant-scoped cache keys, or dual-engine verification for latency.
