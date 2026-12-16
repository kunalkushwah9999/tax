# SPEC - integration/platform (TaxDesk HTTP API & Persistence, S4/S5)

Status: **DRAFT_UNAPPROVED** (0/30 golden cases and 0/12 ITR-form cases independently CA reviewed).

## Scope

Implements the complete TaxDesk v1 REST contract (`app/api/openapi.json` — all 36 endpoints), RBAC permission matrix (`app/api/permissions.json`), parameter discipline (`app/config/params.json`), security headers & RFC 9457 error model (`app/docs/API_CONVENTIONS.md`), isolated engine subprocess hosting (`integration/engine/worker.py` via `ENGINE_PROTOCOL_V1`), and same-origin static UI serving for `web/`.

## Hard Rules Enforced

1. **No Fake Approval:** Return/run statuses only `DRAFT_UNAPPROVED`, `CALCULATED_UNAPPROVED`, `SCOPE_BLOCKED`; all 4 OpenAPI `claims` flags strictly `false`.
2. **Tenant Isolation & 404 Non-Disclosure:** Every tenant-owned query scopes explicitly by token `tenant_id` (plus `client_assignments` for `STAFF`); foreign-tenant rows, unassigned clients, soft-deleted rows, and wrong-prefix IDs identically return HTTP `404 NOT_FOUND`.
3. **Strict Parsing:** Rejects chunked bodies, wrong `Content-Type` (`415`), missing/oversize `Content-Length` (`413`), BOM, duplicate keys (`400 DUPLICATE_KEY`), JSON floats/`NaN`/`Infinity` (`400 BAD_NUMBER`), nesting > 32 (`400 BAD_JSON`), unknown request keys (`422 VALIDATION_FAILED`), and non-fullmatch money/ID patterns.
4. **Optimistic Concurrency & Idempotency:** Single mutable resources require `If-Match: "vN"` (`428`/`412`); required POST endpoints enforce `Idempotency-Key` (`Idempotent-Replay: true`, `409 IDEMPOTENCY_IN_PROGRESS`, `422 IDEMPOTENCY_KEY_REUSED`, 24h TTL).
5. **Audit Hash Chain:** Per-tenant append-only `audit_events` linked by SHA-256 (`seq`, `prev_hash`, `hash`), verified via `GET /api/v1/audit-events/verify[?anchor=<64hex>]`, recording only field names & counts cleanly without PII/PAN/secrets.
6. **Same-Origin Static Serving:** Serves `web/` with strict CSP (`default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'`) and zero `Access-Control-Allow-*` CORS headers.

## 7. Result Export (`T5`)

- **Endpoint:** `GET /api/v1/returns/{ret_id}/results/{run_id}/export?format=html|json` (default `format=html`; enforces `results:read`, tenant/STAFF scoping with `404` non-disclosure, and hash-chained `results.export` audit logging).
- **`format=html`:** Returns a self-contained A4 printable HTML diagnostic computation worksheet (`@page { size: A4; }`, Indian rupee grouping without floats, ordered `W-0001..` workings with parameter citations & `reading_level`, `DRAFT_UNAPPROVED` banner, `SNAPSHOT_NOT_EXPECTED_VALUE`, `filing_ready: false` notice without any readiness claim, strict `html.escape(..., quote=True)` XSS protection on all rendered fields, and CSP `default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'` with zero external assets).
- **`format=json`:** Returns a diagnostic worksheet JSON envelope (`export_version: "1.0-draft"`, all `claims` forced `false`, masked PAN only). Official Government of India / Income Tax Department ITR JSON schemas are NOT invented or emitted before official schema publication for AY 2026-27.
