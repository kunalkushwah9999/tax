# DESIGN - integration/platform

- `ids.py`: 128-bit monotonic Crockford Base32 IDs (`Ids.java` parity), secure bearer token hashing (SHA-256), PBKDF2-SHA256 password hashing (loaded from `app/config/params.json`), and stdlib RFC 6238 TOTP.
- `strict_json.py`: Single-pass size/depth/BOM/duplicate-key/float-free JSON parser plus recursive schema validator directly backed by `app/api/openapi.json` schemas (`fullmatch` semantics).
- `store.py`: SQLite WAL persistence implementing multi-tenant isolation `(tenant_id, id)`, HMAC-signed filter-bound cursors, idempotency ledger, append-only DPDP consents & cooling-off erasure requests, audit hash chain, and per-IP/user rate limiter.
- `router.py`: Framework-independent REST dispatch implementing all 36 `app/api/openapi.json` endpoints, RBAC enforcement via `app/api/permissions.json`, `ENGINE_PROTOCOL_V1` compute pool delegation, and same-origin static UI serving.
- `server.py`: Hardened `ThreadingHTTPServer` wrapper with read timeout (Slowloris defense), `Content-Length` cap BEFORE body read, security headers on every response, and graceful shutdown.
