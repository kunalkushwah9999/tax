# T3 — Platform HTTP & Security Hardening Handoff (DEV-11 / Neon)

Date: 2026-12-16
Branch: `neon/work`
Status: **COMPLETE** (pending `DEV-06` `app/redteam/patches/` arrival, if any in future).

## What Changed

1. **`integration/platform/server.py`**
   - Enforced `http.max_header_bytes` (`16384`) via `_BoundedHeaderReader` (`431 HEADER_TOO_LARGE`).
   - Rejected all `Transfer-Encoding` headers, multiple `Content-Length` headers, and non-zero/malformed `Content-Length` on `GET`/`HEAD`/`DELETE` (`400 BAD_REQUEST`).
   - Handled incomplete reads (`len(body) != cl` -> `400`), `TimeoutError` (`408 REQUEST_TIMEOUT`), unexpected errors (`500 INTERNAL`), and `send_error` cleanly as `application/problem+json` with security headers (never HTML or tracebacks).
   - Defaulted `TaxDeskHTTPServer(..., trust_proxy=False)` to `self.client_address[0]` instead of trusting unauthenticated `X-Real-IP`.
   - Verified raw HTTP/1.1 `204` logout framing (`Content-Length` omitted per RFC 9110 §15.3.5, clean persistent connection reuse on `GET /api/v1/me` -> `401`).
2. **`integration/platform/router.py` & `integration/platform/store.py`**
   - Issued hardened `__Host-td_sid` cookies (`Path=/; HttpOnly; Secure; SameSite=Strict`; cleared via `Max-Age=0` on logout) and enforced CSRF (`X-Requested-With` / `X-CSRF-Token`, `Sec-Fetch-Site`, `Origin`/`Host`) when requests authenticate via Cookie, without breaking Bearer auth (`web/` / API tests).
   - Closed session fixation on `/api/v1/auth/login` by revoking any presented `prior_token_hash` atomically.
   - Scrubbed internal paths/tracebacks in `_problem()` and sensitive keys + unanchored PAN/email strings in `_append_audit()`.
3. **Tests & Mutants**
   - `integration/platform/test_rest_attacks.py`: `5/5` tests PASS.
   - `integration/platform/check_mutations.py`: `32/32` mutants killed (`strict_json`, `store`, `router`, `server`).

## Next Item (`DEV-11`)

- **`T4` — SQLite Operations:** online `.backup()` & verified restore (`integrity_check`, WAL `TRUNCATE` checkpoint, `audit_chain` verify), forward-only checksummed migrations, per-tenant encrypted-blob + key-destruction erasure test, CLI `integration/platform/backup.py`, `>= 20` mutants.
