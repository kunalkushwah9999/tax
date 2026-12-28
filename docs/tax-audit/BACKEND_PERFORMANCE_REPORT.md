# Backend Performance & Profiling Report (Phase 24)

> **Environment Disclaimer:** `NOT_REPRESENTATIVE_LOCALHOST_EPHEMERAL`. Measured on developer Linux laptop (`12th Gen Intel i5-1235U`, `12` logical CPUs, `19 GiB` RAM, Python `3.14.11`), ephemeral SQLite `:memory:` server over loopback TCP. Do NOT extrapolate to production multi-node MySQL/KMS hardware.

## Optimization Applied (`autoca/backend/gst_engine.py`)

- Added per-call `buyer_gstin_valid_cache` inside `prepare_gstr1` (eliminates repeated Mod-36 regex/checksum evaluations for repeat B2B buyers, with zero unbounded cross-request memory).
- Added ASCII-alnum uppercase fast path in `_norm_inv` to avoid regex substitution on already-normalized invoice numbers.
- Converted `reconcile_gstr2b_and_3b` `idx_2b` cache values from dicts to `(invoice_no, igst, cgst, sgst)` tuples, eliminating repeated `_d()` parsing during purchase-book matching.

## Measured Batch Throughput (10,000 Rows, Exact Decimal/Paise)

| Workload | Clean Time (no `tracemalloc`) | Throughput | Notes |
| --- | ---: | ---: | --- |
| `prepare_gstr1` (10,000 B2B invoices) | **`161.36 ms`** | **`61,975` inv/s** | First run with `tracemalloc` active was `867.87 ms` (pure `tracemalloc` overhead; `cProfile` clean pass `196 ms`) |
| `reconcile_gstr2b_and_3b` (10k books + 10k 2B) | **`77.03 ms`** | **`129,818` rows/s** | With `tracemalloc`: `645.41 ms` -> `571.49 ms` post-tuple-index (-11.5%) |
| `tds_recon.reconcile_tax_credits` (10k + 10k) | **`43.10 ms`** | **`232,029` rows/s** | Integer paise arithmetic |
| Separate `tracemalloc` peak (10k GST prepare + recon) | — | — | **`8,893.5 KB`** (~`8.7 MiB`) |

## Real-HTTP Audit Latencies (`audit_tax_domains_p24.py` — 1,650 Cases in `7.551 s`)

| Domain | Cases | `p50` (ms) | `p95` (ms) |
| --- | ---: | ---: | ---: |
| `GST` | 300 | `1.433` | `1.873` |
| `TDS` | 250 | `1.690` | `2.266` |
| `CG` (`broker-csv`) | 200 | `1.820` | `2.723` |
| `ITR` (`export/itr-draft` + `eri/preflight`) | 300 | `9.537` | `12.500` |
| `COMPLEX_COMBO` (3 sequential HTTP calls/case) | 150 | `14.570` | `19.662` |

*Note:* `BIZ_44AD`, `REGIME_PERIOD`, and `CLASSIFICATION_INVALID` did not record per-request `latencies_ms` in `audit_tax_domains_p24.py` (reported `0.0` in raw JSON — NOT zero latency).

## Regression Simulation (`simulate_1950_cases.py` — 1,950 Cases)

- Wall time: **`17.242 s`** | Throughput: **`113.1 RPS`** | `p50=7.646 ms` | `p95=19.601 ms` | `p99=94.894 ms` | Peak `tracemalloc`: **`18.05 MiB`**.

## `cProfile` Top Hotspots (`prepare_gstr1`, 10k Invoices, `0.196 s`)

1. `prepare_gstr1` loop body: `0.074 s`
2. `_m` (Decimal `ROUND_HALF_UP` formatting × 60,013 calls): `0.027 s`
3. `_d` (Decimal parsing × 30,000 calls): `0.027 s`
4. `Decimal.quantize` (100,013 calls): `0.022 s`

Future optimization lever (not needed now): switching `gst_engine.py` internal accumulators to exact integer paise (like `tds_recon.py` at `232k` rows/s) can cut `prepare_gstr1` by ~3–4× if batch sizes >50k ever become necessary.
