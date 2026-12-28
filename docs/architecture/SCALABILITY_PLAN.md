# Scalability & Capacity Plan — ReduceTaxPe

> **Honest Label:** All sandbox timings (`12–15 ms` for 400 complex returns via Go 1.27 + 4× C++20 workers) are **`NOT_REPRESENTATIVE`** local measurements. Capacity targets below are **planning objectives to validate on real target OCI hardware (`H-6`)**.

## 1. Planning Traffic Scenarios (Hypothetical — NOT Current Traffic)

| Scenario | Registered Users | Peak Concurrent | Peak RPS | Compute / DB Strategy |
| --- | --- | --- | --- | --- |
| **Beta** | 1,000 | 50 | 25 | 1× OCI VM (4 vCPU), SQLite WAL + Go/C++20 sidecar (4 workers) |
| **Growth** | 10,000 | 500 | 150 | 1–2× app nodes, managed MySQL 8.4 / HeatWave (`REPEATABLE READ`), Nginx cache |
| **Scale** | 100,000 | 3,000 | 1,000 | Stateless autoscale app tier + Go/C++20 compute pool + DB read replica + job queue |
| **National Spike (July 31 / GSTR-3B 20th)** | 1,000,000 | 25,000 | 8,000+ | Multi-AZ load balancer, Redis/memcached rate limits, async durable queue, object storage lifecycle + CDN |

## 2. Engineering Objectives (Unverified Until Target-VM Load Test)
- Availability objective: **99.9%** (requires multi-AZ/failover + automated health recovery).
- Common read API latency objective: **p95 < 300 ms** under agreed target-VM load.
- Cross-tenant data leakage: **0** (verified via automated AuthZ matrix + red team + DB scoping tests).
- Backpressure & DoS controls already implemented:
  - Per-IP sliding-window rate limiter + `maxPoolSize=64` Go worker cap.
  - Strict body caps (`256 KiB` single Go compute, `2 MiB` batch, `8 MiB` AutoCA upload).
  - Graceful `SIGINT`/`SIGTERM` drain (`10s`), `cap_drop: [ALL]`, `pids_limit: 256`, `mem_limit: 1g`.
- Required before claiming scale: run `ops/loadtest/load_runner.py` on actual OCI VM matching production DB, TLS, and CPU/RAM.
