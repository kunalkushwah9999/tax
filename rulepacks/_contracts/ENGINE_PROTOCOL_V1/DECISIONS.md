# ENGINE_PROTOCOL_V1 Decisions

## DEC-EP-01: Align Wire Framing Byte-for-Byte with `worker.py` and `EngineBench.java`

- **Decision:** Use 4-byte big-endian unsigned integer framing (`>I`) capped at `1 MiB` (`1048576` bytes), identical to `app/perf/engine_bench/worker.py` and `EngineBench.java`.
- **Why:** Zero protocol impedance mismatch when S4/S5 replaces the S1 bench stub with the real S3 pipeline worker.

## DEC-EP-02: Separate Message Wrapper Validation vs Wire Framing Tests

- **Decision:** Provide both `validate(envelope)` (`examples/{valid,invalid}` JSON test cases wrapping `{kind: "REQUEST"|"RESPONSE", message: {...}}`) AND binary pipe functions (`encode_frame`, `decode_frame`, `read_frame`, `write_frame`, `serve_stream`) tested directly over `BytesIO` / chunked binary streams.
- **Why:** Allows standard static JSON fixtures + manifests while thoroughly testing binary framing attacks (2 GiB length header OOM trap, 0-length frame, mid-header EOF, mid-payload EOF, partial chunked reads).

## DEC-EP-03: Request-Response Correlation Verification

- **Decision:** Require `correlate_exchange(req, resp)` to confirm exact `request_id` equality and compatible `op` response shape (`PING` -> `pack_manifest_sha256`, `COMPUTE` -> `result`/`error`, `SHUTDOWN` -> `BYE`).
- **Why:** Prevents silent mix-ups across reused pipe buffers if a timed-out call leaks late bytes on a recycled stream (ADR-013 supervisor destroys workers on timeout; correlation catches any stray response).
