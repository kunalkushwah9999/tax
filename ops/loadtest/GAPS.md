# GAPS - TaxDesk Stdlib Load Test Kit (`ops/loadtest/`)

| ID | Severity | Description | Impact | Next Step |
|---|---|---|---|---|
| `G-LT-01` | **H** | Local runs execute over loopback against Python `ThreadingHTTPServer` + SQLite WAL on developer hardware (`NOT_REPRESENTATIVE`), NOT Oracle Cloud Always Free VM (`2 OCPU`, `12 GB`), Nginx TLS, or MySQL 8. | Targets (`100,000` users, `30` concurrent, `p95 <= 300 ms`) remain unmeasured on target infrastructure. | Founder runs `load_runner.py --target-hardware-note "..."` against deployed Oracle VM + Nginx. |
| `G-LT-02` | **M** | Linux `/proc/<pid>` CPU & RSS telemetry was verified against mock `/proc` fixtures on Windows host (`SKIPPED_NO_PROC` live path on Windows). | Live kernel `/proc` tick scaling (`sysconf("SC_CLK_TCK")`) awaits validation on Linux host. | Re-run `--server-pid` against Linux process on target VM. |
| `G-LT-03` | **M** | Closed-loop stdlib `ThreadPoolExecutor` client sleeps inside request threads; under severe server stall, coordinated omission applies. | Tail latency under saturation reflects closed-loop virtual users rather than open-loop Poisson arrivals. | Document concurrency as closed-loop virtual workers in every report. |
| `G-LT-04` | **L** | `error_rate` and timing values use integer `ms` (`max(0, int(...))`), saturating sub-millisecond loopback responses to `0 ms`. | Very fast cached responses round down to `0 ms`. | Report `p50/p95/p99` honestly as whole milliseconds. |
