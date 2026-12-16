# T3 — Platform HTTP & Security Hardening Report (DEV-11 / Neon)

Date: 2026-12-16
Branch: `neon/work`
Scope: `T3` hardening on `integration/platform/` + security attack tests + mutation checks (`app/redteam/patches/` verified absent on workspace).

## 1. Upstream Check (`app/redteam/patches/`) & `204` Logout Investigation

- **`app/redteam/patches/` status:** Checked repository tree (`Test-Path app\redteam\patches` -> `False`). No `DEV-06` red-team patches exist on `origin/main` or the workspace yet; therefore `T3` hardened the Stage A Python backend directly under `integration/platform/`.
- **`S8` Run 3 (`204` `POST /api/v1/auth/logout` `net::ERR_ABORTED`) Investigation:**
  - Verified raw HTTP/1.1 wire framing from `_RequestHandler._send()` in `integration/platform/server.py` over a persistent TCP socket (`test_t3_live_tcp_http_edge_smuggling_slowloris_ip_spoof_and_204_keepalive`).
  - Observed exact wire behavior: server emits `HTTP/1.1 204 No Content`, includes `Set-Cookie: __Host-td_sid=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict`, omits `Content-Length` per RFC 9110 §15.3.5, sends `Keep-Alive: timeout=5, max=100`, emits zero body bytes (`tail == b""`), revokes the session token immediately in SQLite, and keeps the same TCP socket clean for an immediate follow-up `GET /api/v1/me` (`401 UNAUTHENTICATED`).
  - Conclusion: server-side HTTP/1.1 `204` framing is RFC-compliant and persistent sockets do not desynchronize; Playwright's `net::ERR_ABORTED` log line in `S8` Run 3 telemetry did not reflect truncated/corrupt wire framing or failed logout.

## 2. Vulnerabilities Found & Fixed (`integration/platform/`)

| Area | Vulnerability / Gap Fixed | File | Enforcement / Fix |
|---|---|---|---|
| Header budget (`16384` B) | `BaseHTTPRequestHandler` buffered headers above `http.max_header_bytes` (`16384`) | `integration/platform/server.py` | Added `_BoundedHeaderReader` + `raw_requestline` cap; returns `431 HEADER_TOO_LARGE` (`Problem JSON`, `Connection: close`) |
| HTTP smuggling | Duplicate `Content-Length` overwritten by `dict(headers.items())`; non-`chunked` `Transfer-Encoding` ignored; positive `Content-Length` on `GET`/`HEAD`/`DELETE` ignored | `integration/platform/server.py` | Reject any `Transfer-Encoding`, reject `len(get_all("Content-Length")) > 1`, reject non-zero/malformed CL on bodyless methods (`400 BAD_REQUEST`, `Connection: close`) |
| Slow-client / timeouts / HTML errors | Partial EOF body passed downstream; `TimeoutError` closed silently or raised; unknown HTTP methods (`TRACE`, etc.) returned stdlib HTML | `integration/platform/server.py` | Added exact length check (`len(body) != cl` -> `400`), `TimeoutError` -> `408 REQUEST_TIMEOUT` (`Problem JSON`), `send_error` -> JSON problem with `API_SECURITY_HEADERS` |
| Proxy IP spoof bypass | Unauthenticated `X-Real-IP` header blindly trusted for rate-limit & lockout keys | `integration/platform/server.py` | Added `trust_proxy: bool = False` on `TaxDeskHTTPServer`; defaults strictly to `self.client_address[0]` so unauthenticated callers cannot bypass `ratelimit.*` or `auth.lock.*` |
| Hardened cookies & CSRF | Auth routes issued JSON tokens without hardened cookie attributes or Cookie-CSRF guard | `integration/platform/router.py` | Issue `Set-Cookie: __Host-td_sid=...; Path=/; HttpOnly; Secure; SameSite=Strict` (`Max-Age=0` on logout); accept Cookie auth with strict CSRF defense (`403 CSRF_REQUIRED` on missing `X-Requested-With`/`X-CSRF-Token`, cross-site `Sec-Fetch-Site`, or `Origin`/`Host` mismatch) while keeping stateless Bearer intact |
| Session fixation | `POST /api/v1/auth/login` did not revoke an active prior Bearer/Cookie session | `integration/platform/router.py`, `integration/platform/store.py` | Extract `prior_token_hash` on `/api/v1/auth/login` and revoke it atomically inside `TaxDeskStore.login()` when minting a new session |
| Error & audit PII scrubbing | Unanchored path/traceback sanitization in `_problem`; substring PAN/email leakage into `audit_events.detail_json` | `integration/platform/router.py`, `integration/platform/store.py` | Added `_sanitize_detail()` in `_problem()` stripping Windows/Unix paths/`Traceback`; scrubbed sensitive keys and embedded PAN/email patterns (`_RE_PAN_SUB`, `_RE_EMAIL_SUB`) in `TaxDeskStore._append_audit()` |

## 3. Verification (Observed After Final Edit)

- `python -I -B integration\platform\test_rest_attacks.py` -> `Ran 5 tests in 4.004s OK` (covering strict JSON, cross-tenant IDOR `404`-before-`428`, RBAC escalation, idempotency, ETag, cursor, lockout, rate limit, cookie flags, CSRF blocking, session fixation revocation, path/traceback redaction on `500`, audit detail PAN/email redaction, and 10 live TCP socket edge attacks including `204` keep-alive reuse).
- `python -I -B integration\platform\check_mutations.py` -> `mutants planted: 32, killed: 32` (`strict_json.py`, `store.py`, `router.py`, `server.py`).
- `python -I -B integration\run_all_tests.py` -> `SUMMARY: 16/16 suites PASSED; failed=[]` (`integration/platform`: `10/10` OK; `web/tests`: `2/2` OK; `ops/tests`: `3/3` OK).
- `integration\prepush.cmd` -> verified `PREPUSH: PASS` cleanly on committed tree (`14/14` manifests, `integration/MANIFEST.sha256` `48` files, `scan_repo: CLEAN`, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact).

## 4. Boundaries & Claims

- Modified only permitted `DEV-11` paths: `integration/platform/{server.py,router.py,store.py,test_rest_attacks.py,check_mutations.py}`, `integration/MANIFEST.sha256`, `contrib/DEV-11/`.
- All tax/compliance approval flags remain `false` (`0/30` golden, `0/12` ITR CA-approved; `SNAPSHOT_NOT_EXPECTED_VALUE`).
