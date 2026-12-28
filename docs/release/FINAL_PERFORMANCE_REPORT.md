# Final Performance Report (Phase 26)

> **Disclaimer:** **`NOT_REPRESENTATIVE_LOCALHOST_EPHEMERAL`**. Measured on `Linux kali 7.3.7` (`12th Gen Intel i5-1235U`, `12` CPUs, `19Gi` RAM, Python `3.14.11`), loopback TCP, SQLite `:memory:` / temp file. Do NOT extrapolate to production multi-node TLS/KMS/MySQL workloads.

## Verified Measured Benchmarks

| Workload | Duration / Latency | Throughput / Memory | Source Phase |
| --- | --- | --- | --- |
| Live C++20 `FY2025-26` IPC (`8795`) | `avg_ipc_us = 343` (`0.343 ms`) | `pool_size=2` (`total_calls=10`) | Phase 26 live `/api/v2/stats` |
| `prepare_gstr1` (10,000 B2B invoices, clean) | `161.36 ms` | `61,975` inv/s | Phase 24 (`cProfile`: `0.196 s`) |
| `reconcile_gstr2b_and_3b` (10k + 10k, clean) | `77.03 ms` | `129,818` rows/s | Phase 24 (tuple cache `-11.5%`) |
| `tds_recon.reconcile_tax_credits` (10k + 10k, clean) | `43.10 ms` | `232,029` rows/s | Phase 24 |
| GST 10k separate `tracemalloc` peak | — | `8,893.5 KB` (`~8.7 MiB`) | Phase 24 |
| DAG cold vs warm cache (`dag_orchestrator.py`) | cold `p50=3.737 ms` / hit `p50=0.178 ms` (~`21×`) | `8t`: `1,096.2 RPS` | Phase 22 |
| `simulate_1950_cases.py` (`1,950` HTTP cases) | `p50=9.183 ms`, `p95=20.909 ms`, `p99=101.807 ms` | `100.2 RPS`, `17.94 MiB` peak | Phase 25 |
| `audit_tax_domains_p24.py` (`1,650` HTTP cases) | `GST p95=2.242 ms`, `TDS p95=2.416 ms`, `ITR p95=14.29 ms`, `COMPLEX_COMBO p95=21.194 ms` | `8.006 s` total | Phase 25 |

## Known Scaling Limits

- Single-process Python `ThreadingHTTPServer` + SQLite WAL is suited for local/small pilot usage only; public multi-tenant scaling requires WSGI/ASGI workers behind Nginx + managed Oracle MySQL `8.4` + Redis-backed rate limiting & DAG cache.
- Future lever if GST batch sizes exceed 50k rows: convert `gst_engine.py` internal accumulators from `Decimal` to integer paise (like `tds_recon.py`).
