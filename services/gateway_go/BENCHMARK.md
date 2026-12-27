# Polyglot Compute & Concurrency Benchmark (`NOT_REPRESENTATIVE`)

> **Hardware / Honesty Label:** `NOT_REPRESENTATIVE` — measured on a 12-core local Linux dev host (`g++ 16.2.0 -O3`, `go 1.27.5 -race`). Do NOT quote as a production SLA or capacity claim until re-run on target OCI VM (`H-6`).

| Benchmark | Command / Workload | Measured Result | Notes |
|---|---|---|---|
| **C++20 Pure Engine (1 core, `-O3`)** | `tax_engine --params params_fy2526.json --bench 50000` (BOTH regimes, salary + HRA + interest + let-out HP + STCG 111A + LTCG 112A + VDA + 80C/80D/80CCD1B + surcharge/cess) | **`95,832 us` (`95.83 ms`)** total (`~1.9 us`/return, `~521k` returns/sec) | `__int128` exact paise, zero float, zero GC |
| **Go 1.27 HTTP + 4x Persistent C++20 Daemons (`-race` ON)** | `POST /api/v3/batch` with `400` parallel complex multi-head returns (`go test -race -v ./...`) | **`17,926 us` (`17.93 ms`)** total (`~44.8 us`/return end-to-end incl. JSON + pipe IPC) | Zero data races, zero third-party Go deps |

All outputs remain `draft_only: true`, `ca_approved: false` (`0/30` golden & `0/12` ITR).
