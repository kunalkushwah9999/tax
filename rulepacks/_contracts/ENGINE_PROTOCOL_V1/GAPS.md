# ENGINE_PROTOCOL_V1 Gaps

## High
- **G-EP-01:** Pipe workers in production (`ADR-013`) must execute under an unprivileged account with OS process timeouts (`compute.deadline_ms`), `RLIMIT_AS` 512 MiB, and `PR_SET_PDEATHSIG` on Linux; Windows dev sandbox tests framed binary streams and `serve_stream()` in process without POSIX `resource` limits (`S4`/`S5`).

## Medium
- **G-EP-02:** `PING` carries `pack_manifest_sha256` at startup, while full per-run `COMPUTE` integration with the S3 pipeline orchestrator (`HPOS` -> `SETOFF` -> `DEDVIA` -> `LIABILITY`) is wired in `S3` and Java `EngineAdapter` in `S4`/`S5`.

## Low
- **G-EP-03:** `max_frame_bytes` (`1048576` = 1 MiB) and `max_calls_per_worker` (`10000`) are stored in `engine_protocol.schema.json` `x-parameters` and may need tuning once large multi-schedule ITR-3 payloads are benchmarked (`OQ-EP-01`).
