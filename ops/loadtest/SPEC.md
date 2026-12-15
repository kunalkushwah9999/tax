# SPEC - TaxDesk Stdlib Load Test Kit (`ops/loadtest/`)

Status: **NOT_REPRESENTATIVE** (`DEV-10` synthetic benchmark harness; does NOT substantiate production capacity targets).

## 1. Purpose

Provide a zero-dependency Python standard library HTTP load generator covering TaxDesk's five user-journey operations (`anonymous_compute`, `register`, `login`, `return_compute`, `returns_list`) with ramp stages, think time, deterministic fixed seeding, separate HTTP `429` rate-limit counting, optional Linux `/proc/<pid>` CPU/RSS sampling, honest hardware metadata, and an automated capacity-claim sentence guard.

## 2. Scenarios Executed Per Worker Iteration

1. `anonymous_compute`: `POST /api/v1/compute` with sample valid `ICI` document.
2. `register`: `POST /api/v1/auth/register` creating deterministic synthetic user (`lt_*@example.invalid`).
3. `login`: `POST /api/v1/auth/login` obtaining tenant-scoped bearer token.
4. `return_compute`: `POST /api/v1/returns` (idempotent) followed by `POST /api/v1/returns/{id}/compute`.
5. `returns_list`: `GET /api/v1/returns?limit=10` paginated listing.

Legacy compatibility aggregate key `register_login` (`register + login` summed latency) is also emitted alongside individual `register` and `login` scenario entries so existing `ops/tests/test_ops.py` callers continue working cleanly.

## 3. Output Report Schema

Mandatory top-level keys:
- `schema_version`: `"1.1"`
- `status`: `"NOT_REPRESENTATIVE"` (default whenever `--target-hardware-note` is not provided), or `"TARGET_HARDWARE_MEASURED"` ONLY with explicit `--target-hardware-note` (still never asserting unmeasured user capacity).
- `disclaimer`: `"Synthetic benchmark run only; never states or guarantees user capacity targets."`
- `measured_on`: UTC ISO timestamp (`YYYY-MM-DDTHH:MM:SSZ`).
- `tool`: `"ops/loadtest/load_runner.py (stdlib)"`
- `tool_version`: semantic version string (`"1.1.0"`).
- `target`: `"localhost"` or `"remote"`.
- `hardware`: `{cpu_model, logical_cores, ram_bytes, platform}`.
- `seed`, `think_ms`, `concurrency`, `iterations_per_worker`, `ramp_stages`.
- `total_requests`, `error_count`, `error_rate`, `rate_limited_429_count`, `errors`.
- `server_process`: `{status, cpu_seconds, rss_kb}` (`MEASURED` on Linux `/proc/<pid>`, `SKIPPED_NO_PROC` otherwise).
- `scenarios`: per scenario (`anonymous_compute`, `register`, `login`, `register_login`, `return_compute`, `returns_list`) holding `count`, `error_count`, `rate_limited_429_count`, `p50_ms`, `p95_ms`, `p99_ms`, `max_ms`.

## 4. Forbidden Text Invariant (Hard Guard)

The report generator MUST NEVER emit phrases claiming supported user scale (such as `supports N users`, `handles N concurrent users`, `can handle ... users`). A strict regex sentence guard verifies the serialized report before output and rejects any matching violation.
