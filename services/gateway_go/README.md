# `services/gateway_go` — High-Concurrency Go + C++20 Tax Gateway

Loopback-default HTTP gateway wrapping a persistent pool of warm C++20 `__int128` `tax_engine --daemon` worker subprocesses.

> **Benchmark & Approval Notice:** All timings printed by tests (`NOT_REPRESENTATIVE`) are local sandbox numbers only, NOT target-VM SLA claims. Every computation returns `draft_only: true` and `ca_approved: false`.

## Build & Test

```bash
# 1. Build the C++20 engine first (from repo root)
make -C autoca/cpp_engine

# 2. Vet & race-checked test suite
cd services/gateway_go
go vet ./...
go test -race -v ./...

# 3. Build gateway binary
go build -o gateway_go .
```

## Run (Loopback Default)

```bash
./gateway_go \
  -addr 127.0.0.1:8796 \
  -bin ../../autoca/cpp_engine/tax_engine \
  -params ../../autoca/cpp_engine/params_fy2526.json \
  -workers 4
```

## Endpoints

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness + `draft: true` marker |
| `GET` | `/metrics` | Zero-PII atomic counters (`workers`, `engine_calls`, `engine_errors`, `engine_in_flight`) |
| `POST` | `/api/v3/compute` | Single JSON object (`<= 256 KiB`, `application/json`, rate-limited) |
| `POST` | `/api/v3/batch` | `1..500` JSON objects (`<= 2 MiB`, `application/json`, concurrent fan-out) |

## Hardening Properties

- Worker pool clamped to `1..64` (`maxPoolSize`), recycled automatically on crash or `PING` failure.
- Race-free timeout abort via `atomic.Pointer[os.Process]`.
- NDJSON newline/CR injection rejected before IPC.
- Graceful `SIGINT`/`SIGTERM` drain (`10s`).
- Security headers: `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`. Zero permissive CORS.
