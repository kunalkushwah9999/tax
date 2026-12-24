# Final Performance Report (`docs/performance/FINAL_PERFORMANCE_REPORT.md`)

**Benchmark Classification:** **`NOT_REPRESENTATIVE_LOCALHOST_EPHEMERAL`** (laptop `12` CPUs, `19Gi` RAM, loopback HTTP, SQLite WAL / in-memory). Do NOT cite as production SLA.

## 1. Measured Results (Current Session — Concurrent Background Load)
| Workload | Cases | Throughput | Latency | Memory |
|---|---:|---:|---|---|
| `simulate_1950_cases.py` (HTTP `/api/v2/*`) | `1,950` | `99.3 RPS` (`194.0 RPS` solo in P29) | `p50=8.194ms`, `p95=27.623ms`, `p99=100.17ms` (`p50=4.572ms` solo) | `peak_tracemalloc_mb=17.89` |
| `audit_golden_itr_complex_p29.py` (`complex_600`) | `600` | `642.4 RPS` (`1,493.9 RPS` solo in P29) | `0.934s` total (`0.402s` solo) | — |
| `audit_tax_domains_p24.py` (8 domains) | `1,650` | — | `7.82s` total (`4.081s` solo) | — |
| `run_extreme_15_categories_p32.py` | `15` | — | `1.29ms`–`4.351ms` per endpoint | — |

## 2. Verified Optimizations Already Implemented
- Persistent warm C++20 `__int128` daemon worker pool (`CppEngineRegistry`, zero process spawn per tax computation).
- `TaxDagOrchestrator` tenant-scoped content-addressed LRU cache (`MAX_CACHE_ENTRIES=4096`) partitioned by `tenant_scope`, `period`, `ruleset_sha256`, `engine_version`, input slice SHA, and upstream hashes.
- `gst_engine.py` per-call buyer GSTIN validation cache, ASCII-alnum fast path in `_norm_inv`, and tuple `idx_2b` cache (`O(N)` reconciliation).
- `tds_recon.py` `O(N)` certificate deduplication & reconciliation.
- SQLite composite indexes on `(tenant_id, status, updated_at DESC)`, `(tenant_id, client_id)`, `(tenant_id, created_at DESC)`, `(tenant_id, user_id)`, `(expires_ms)`.

## 3. Remaining Production Bottleneck Work
- Re-benchmark on target OCI Ampere A1 / E4 Flex + managed MySQL `8.4` under realistic TLS/reverse-proxy load before publishing any SLA or scaling targets.
