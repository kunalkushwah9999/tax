# TaxDesk Offline Stdlib Load Test Kit (`ops/loadtest/`)

**Status: NOT_REPRESENTATIVE (`DEV-10` synthetic benchmark harness, Python stdlib only).**

Executes TaxDesk HTTP scenarios (`anonymous_compute`, `register`, `login`, `return_compute`, `returns_list`) using stdlib `http.client`, `concurrent.futures`, and `random.Random(seed)`.

- Supports `--ramp-stages` (e.g. `1:2s,2:8s`), `--think-ms`, `--seed`, `--server-pid` (reads Linux `/proc/<pid>` CPU/RSS; `SKIPPED_NO_PROC` on non-Linux hosts), `--target-hardware-note`, and `--self-test`.
- Reports `p50_ms`, `p95_ms`, `p99_ms`, `max_ms`, `error_rate`, separate `rate_limited_429_count`, `measured_on`, `hardware` (`cpu_model`, `logical_cores`, `ram_bytes`), `tool_version`, and `target` (`localhost` vs `remote`).
- Marks every report `NOT_REPRESENTATIVE` unless `--target-hardware-note` is supplied, and enforces an automated capacity-claim sentence guard rejecting `"supports N users"` phrasing.
