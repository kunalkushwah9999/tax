# ENGINE_PROTOCOL_V1 Design

## 1. Wire Framing Symmetry (Java <-> Python)

`app/perf/engine_bench/EngineBench.java` writes `ByteBuffer.allocate(4).putInt(req.length)` followed by raw UTF-8 JSON bytes and expects `struct.pack(">I", len(data)) + data` back on `stdout`. `ENGINE_PROTOCOL_V1` preserves this exact framing (`read_frame` / `write_frame`), adding:
- Bounded `read_exact` chunk loop (`read_chunk_bytes`),
- Pre-allocation size enforcement (`1 <= length <= max_frame_bytes` before reading payload),
- Strict JSON validation (`parse_strict_json`: no floats, NaN, duplicate keys, BOM, depth > 32),
- Symmetric request/response validation (`validate_request`, `validate_response`),
- Strict `request_id` correlation & op matching (`correlate_exchange`),
- Reference in-memory / pipe stream server loop (`serve_stream`) exercising `PING`, `COMPUTE`, `SHUTDOWN`, clean EOF, and error containment without crashing the worker process.
