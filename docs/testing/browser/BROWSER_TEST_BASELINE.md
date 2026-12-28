# Browser Test Baseline (`docs/testing/browser/BROWSER_TEST_BASELINE.md`)

**Date:** `2026-12-24`  
**Branch / Start Tag:** `feat/blocker-closure-b1-b7` (tag `phase-33-exhaustive-browser-start` at `06e0b24`)  
**Sealed `taxdesk/` Tree SHA-1:** `d7a3622e...` (`739` files, read-only regression target)

## 1. Applications Tested
| App | Live URL | Root / HEAD | Stack & Role | Availability |
|---|---|---|---|---|
| **Sealed Java `5.5.0`** | `http://127.0.0.1:8788/` | `GET /` `200`, `HEAD /` `405` | Java `25` + sealed `5.5.0` JAR (scratch data dir) | Live (read-only) |
| **Slice 1 Workbench** | `http://127.0.0.1:8790/` | `GET /` `200`, `HEAD /` `200` | `integration/platform/` + `web/` (SQLite WAL) | Live + isolated temp server |
| **AutoCA Phase 33** | `http://127.0.0.1:8795/` | `GET /` `200`, `HEAD /` `200` | `autoca/` Python + C++20 `__int128` daemon + SQLite WAL | Live + isolated temp server |

## 2. Host, Browsers & Automation Framework
- **OS:** Linux kali `7.3.7+kali.3-amd64` x86_64
- **Selenium:** `4.31.1` (active runner; Debian `playwright 1.55.0+ds` failed because `/usr/bin/node` is absent)
- **Chromium:** `156.0.8078.149` + ChromeDriver `156.0.8078.149` (CDP enabled for offline/fault emulation & perf timings)
- **Firefox:** `153.8.0esr` + geckodriver `0.33.0` (note: desktop headless min inner width `488px`)
- **WebKit / Safari:** `NOT_RUN` (unavailable on Linux host)
- **Real mobile devices:** `NOT_RUN` (viewport emulation only)

## 3. Synthetic Test Accounts (Isolated Temp SQLite Only)
- AutoCA: `firm_a@example.invalid` (`FIRM_OWNER`), `staff_a@example.invalid` (`STAFF`), `firm_b@example.invalid` (`FIRM_OWNER` cross-tenant probe), `neha@example.invalid` (existing `browser_qa.py` `STAFF`).
- Slice 1: `taxpayer_p33@example.invalid` (`INDIVIDUAL`), `ops_p33@example.invalid` (`PLATFORM_OPS` bootstrapped via `bootstrap_platform_ops` with ephemeral `secrets.token_hex(6)`).
- Sealed `8788`: `nonexistent_p33` (invalid-login probe only; zero mutation of sealed code).
- Zero real PANs, Aadhaar, bank numbers, or production credentials used.

## 4. Security Headers Verified on Live Ports
- **`8795` (AutoCA):** `Content-Security-Policy` (incl. `manifest-src 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin`, `Cache-Control: no-store`.
- **`8790` (Slice 1):** Same strict headers + `X-Request-Id`.
- **`8788` (Sealed `5.5.0`):** `default-src 'none'; script-src 'self'; style-src 'self'`, `X-frame-options: DENY`, `X-content-type-options: nosniff`, `Permissions-policy`, `Referrer-policy: no-referrer`, `Cache-control: no-store`.

## 5. Initial Navigation Performance Baseline (Localhost, NOT Production SLA)
| App | DCL (`ms`) | Load (`ms`) | FCP (`ms`) | Resources | External Requests | JS Heap (`MB`) |
|---|---:|---:|---:|---:|---:|---:|
| `8788` Sealed | `211` | `219` | `244` | — | `0` | — |
| `8790` Slice 1 | `242` | `255` | `256` | `11` | `0` | `1.13` |
| `8795` AutoCA | Recorded in JSON | Recorded in JSON | Recorded in JSON | Recorded in JSON | `0` | Recorded in JSON |
