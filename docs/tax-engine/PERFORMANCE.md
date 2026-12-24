# Measured Performance Benchmarks (`docs/tax-engine/PERFORMANCE.md`)

**Status:** **`NOT_REPRESENTATIVE`** (localhost development hardware only — NOT a production cloud VM or SLA claim).

## Test Environment
- **CPU:** `12th Gen Intel(R) Core(TM) i5-1235U` (`12` logical CPUs)
- **RAM:** `19 GiB`
- **Runtime:** `Python 3.14.11` + C++20 `-O3` (`autoca/cpp_engine/tax_engine`, pool size `4` per period)
- **Measured on:** `2026-12-24`

## Actual Measured Results (`TaxDagOrchestrator` + `reconcile_tax_credits`)

| Workload | Iterations | `p50` (ms) | `p95` (ms) | `p99` (ms) | Peak `tracemalloc` (KB) | Notes |
|---|---:|---:|---:|---:|---:|---|
| `small_cold` (salary ₹12L, dual-engine) | `40` | `3.144` | `5.701` | `7.065` | `1457.7` | First cold batch included Python rulepack lazy import & CPU ramp |
| `medium_cold` (2 employers + HP + interest + 80C/80D) | `40` | `1.892` | `2.475` | `3.039` | `1546.2` | Full Path A + Path B cross-check |
| `very_high_complexity_cold` (₹2.8Cr salary + LOP HP + 44AD + 44ADA + F&O + 111A + 112A + pre-2024 CII=376 + VDA + dividends, 28 fields) | `40` | `3.737` | `10.815` | `10.860` | `1699.0` | Path A C++20 vs Path B v2 exact-paise |
| `vhc_full_cache_hit` (tenant-scoped LRU hit) | `100` | `0.178` | `0.238` | `0.316` | — | ~21x faster than cold VHC |
| `concurrent_8t_80req` (`8` threads, `16` tenants, mixed cold/warm VHC) | `80` | `0.406` | `23.044` | `28.510` | — | Wall time `0.073 s` (`1096.2 RPS`) |
| `tds_recon_10k_rows` (`10,000` claimed + `10,000` auth rows) | `1` | `69.36` | — | — | — | `O(N)` dedup + PAN/TAN validation |

## Known Scaling Limits (Honest)
- `DagNodeCache` is process-local (`max_entries=4096`); multi-node production deployments need distributed version-scoped caching (if bottlenecked).
- `autoca/backend/store_v3.py` uses SQLite single-writer locking; production multi-node writes require managed MySQL `8.4` / PostgreSQL `15+` with measured connection pooling and benchmarks on target VM sizing.
- `small_cold` reflects single-process loopback IPC without TLS termination or database round trips.
