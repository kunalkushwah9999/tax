# S4/S5 Report - Platform HTTP API, SQLite Multi-Tenant Store & Security (`DEV-11`)

Date: 2026-12-15   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; Java suite `SKIPPED_NO_JDK` per `Q11-001`).

## 1. Deliverables Built (`integration/platform/`)

1. **`ids.py`:** 128-bit monotonic Crockford Base32 IDs matching `Ids.java`, PBKDF2-HMAC-SHA256 password hashing (loaded from `app/config/params.json`), SHA-256 session token digests, HMAC-signed filter/tenant-bound keyset cursors, and RFC 6238 stdlib TOTP.
2. **`strict_json.py`:** Fail-closed HTTP/JSON ingestion rejecting BOM, invalid UTF-8, duplicate keys (`400 DUPLICATE_KEY`), floats/exponents/`NaN`/`Infinity`/`-0` (`400 BAD_NUMBER`), nesting `> 32` (`400 BAD_JSON`), unknown/server-owned fields (`422 VALIDATION_FAILED`), and non-`fullmatch` money/ID/PAN formats.
3. **`store.py`:** Thread-safe SQLite WAL multi-tenant store implementing tenants (`INDIVIDUAL`, `FIRM`, `PLATFORM`), live-rechecked sessions & idle/absolute expiry, account lockout (`5` failures / 15m), append-only DPDP consents, export + cooling-off erasure & cancellation requests, `FIRM_OWNER`/`FIRM_ADMIN`/`STAFF` RBAC constraints (`STAFF` auto-assign + last-owner guard), CSV client import (`dry_run` + commit), returns with `v1` default empty inputs, immutable `compute_runs`, document metadata, `Idempotency-Key` state machine (`IN_PROGRESS`/`REPLAY`/`REUSED`/`24h TTL`), and per-tenant SHA-256 hash-chained `audit_events` + anchor verification.
4. **`router.py` & `server.py`:** Complete dispatch across all `36` paths in `app/api/openapi.json` controlled dynamically by `app/api/permissions.json`, `EngineWorkerPool` executing calculations via `integration/engine/worker.py` (`ENGINE_PROTOCOL_V1`), `ETag`/`If-Match` concurrency (`404` existence check BEFORE `428`/`412`), RFC 9457 problem details, zero CORS headers, strict security headers, `ThreadingHTTPServer` Slowloris timeout + early `Content-Length` rejection, and same-origin static UI serving (`web/`) with strict CSP.

## 2. Verification Results

| Check | Command | Result |
|---|---|---|
| Platform manifest | `python -I -B integration/make_manifest.py integration --check` | `manifest OK: 28 file(s)` |
| Platform functional & REST attacks | `python -I -B -m unittest discover -s integration/platform -p "test*.py"` | `6` tests OK (`2.457s`: live HTTP TCP server, all 36 endpoints, REST attacks, TOTP, RBAC, idempotency, ETags, cursors, audit tamper, rate limit) |
| Platform mutations | `python -I -B integration/platform/check_mutations.py` | `mutants planted: 24, killed: 24` |
| Integration helper tests | `python -I -B -m unittest discover -s integration/tests -p "test*.py"` | `20` tests OK (`2.046s`) |
| Security & hygiene scan | `python -I -B integration/scan_repo.py integration` | `scan_repo: CLEAN (0 findings)` |
| Seal check | `git rev-parse "HEAD^{tree}:taxdesk"` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact |

## 3. What I Did NOT Do

- Did not compile or execute pre-existing `app/src/` Java files (`SKIPPED_NO_JDK` — `java`/`javac` absent on host per `Q11-001`).
- Did not provision a live MySQL 8 database; verified persistence locally against SQLite WAL schema aligned with `app/db/schema_mysql8.sql` semantics.
- Did not touch protected `app/`, `taxdesk/`, `qa/`, `legacy/`, `.github/`, or `team/`.
