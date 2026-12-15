# ENGINE_PROTOCOL_V1 Contract Specification

- **Contract ID:** `ENGINE_PROTOCOL_V1`
- **Version:** `0.1.0`
- **Status:** `DRAFT_UNAPPROVED`
- **Period Covered:** `FY2025-26` (AY `2026-27`), resident `INDIVIDUAL`
- **Claims Status:** All 8 claim flags strictly `false`.

## 1. Purpose

`ENGINE_PROTOCOL_V1` formalizes the length-prefixed stdin/stdout pipe protocol between the JVM supervisor (`EngineAdapter` / `app/docs/ADR-013_engine-hosting.md` & `app/perf/engine_bench/`) and isolated `python -I` engine workers (`worker.py`), carrying pinned manifest digests and structured error codes cleanly without listening sockets.

## 2. Wire Framing Rules (`EP-01` .. `EP-05`)

1. **`EP-01` Frame Header:** Each frame begins with a 4-byte unsigned big-endian integer (`>I`) payload byte length `N`.
2. **`EP-02` Frame Size Guard BEFORE Allocation:** `N` MUST satisfy `1 <= N <= max_frame_bytes` (`1048576`, 1 MiB per `ADR-013`). Receivers MUST check `N` BEFORE reading or allocating the payload buffer (`OVERSIZE_FRAME` / `ZERO_LENGTH_FRAME`).
3. **`EP-03` Clean EOF vs Truncation:** Reading `0` bytes at a frame header boundary indicates clean end-of-stream (`None`). Reading `1..3` header bytes or `< N` payload bytes raises `TRUNCATED_FRAME`.
4. **`EP-04` Chunked Read Loop:** Pipe streams read `N` bytes via an exact-byte accumulation loop (`read_exact`) rather than assuming a single `read(N)` returns all bytes.
5. **`EP-05` Strict UTF-8 JSON Payload:** Frame payload MUST be valid UTF-8 JSON without BOM, floats, `NaN`/`Infinity`, duplicate keys, or nesting above `max_json_depth` (`32`).

## 3. Message & Correlation Rules (`EP-06` .. `EP-12`)

6. **`EP-06` Request Operations (`op`):**
   - `PING`: `{protocol_version: "1.0", request_id, op: "PING"}`
   - `COMPUTE`: `{protocol_version: "1.0", request_id, op: "COMPUTE", period: "FY2025-26", include_workings (bool), expected_bundle_sha256 (null|64-hex), payload (object)}`
   - `SHUTDOWN`: `{protocol_version: "1.0", request_id, op: "SHUTDOWN"}`
7. **`EP-07` Request ID Grammar:** `request_id` MUST match `^[A-Za-z0-9_-]{8,64}\Z` (matching `app/docs/API_CONVENTIONS.md` `X-Request-Id`).
8. **`EP-08` Closed Response Semantics & Claims Lock:**
   - `PING` -> `status: "OK"`, `pack_manifest_sha256` (64-hex), `calls_served` (int >= 0), `claims` (8 false flags).
   - `COMPUTE` (`status: "OK"`) -> `result` (`object`, non-null), `error` (`null`), `pack_manifest` (`list[{pack_id, pack_version}]`), `duration_ms` (int >= 0), `claims`.
   - `COMPUTE` (`status: "ERROR"`) -> `result` (`null`), `error` (`{code, detail}`), `pack_manifest` (`null` or list), `duration_ms` (int >= 0), `claims`.
   - `SHUTDOWN` -> `status: "BYE"`, `calls_served` (int >= 0), `claims`.
9. **`EP-09` Strict Correlation (`correlate_exchange`):** Response `request_id` MUST exactly equal Request `request_id`, and `op` response fields must correspond to the requested `op` (`ENGINE_CONTRACT_VIOLATION` otherwise).
10. **`EP-10` Worker Recycling Signal (`ADR-013`):** Responses include `calls_served`; values strictly `>= 0` are checked against `max_calls_per_worker` (`10000`) policy helper `should_recycle_worker()`.
11. **`EP-11` Closed Error Codes:** Allowed error codes align with `app/api/openapi.json` & rulepacks: `INPUT_REJECTED`, `ENGINE_ERROR`, `ENGINE_CONTRACT_VIOLATION`, `ENGINE_UNAVAILABLE`, `OVERLOADED`, `ENGINE_TIMEOUT`, `MANIFEST_MISMATCH`.
12. **`EP-12` Claims Lock:** Every `false`-claim key in `claims` MUST be boolean `false`; `"approved"` / `true` values are rejected immediately.
