# T5 — Result Export (`HTML` A4 Worksheet & Diagnostic `JSON`) Report (DEV-11 / Neon)

Date: 2026-12-16
Branch: `neon/work`
Scope: `GET /api/v1/returns/{ret_id}/results/{run_id}/export?format=html|json` (`integration/platform/{result_export.py,router.py,store.py,SPEC.md}`).

## 1. Deliverables Implemented

1. **Endpoint (`integration/platform/router.py`, `integration/platform/store.py`):**
   - Added `GET /api/v1/returns/{ret_id}/results/{run_id}/export?format=html|json` (default `format=html`; unknown query params or invalid `format` rejected with `400 BAD_REQUEST`).
   - Enforces `results:read` RBAC (`403` for `PLATFORM_OPS`), `TENANT_SUSPENDED` block, tenant & `STAFF` client-assignment scoping (`404` non-disclosure for foreign tenants, unassigned `STAFF`, or invalid `run_id`), and hash-chained `results.export` audit logging via `TaxDeskStore.get_result_export_context()`.
2. **Self-Contained A4 HTML & JSON Exporters (`integration/platform/result_export.py`):**
   - **`format=html`:** Renders self-contained A4 printable HTML (`@page { size: A4; margin: 14mm; }`), `DRAFT_UNAPPROVED` banner, `SNAPSHOT_NOT_EXPECTED_VALUE` label, explicit non-filing notice (`claims` all `false`, avoiding any readiness claim), Indian rupee string grouping (`Rs 11,25,000.00`, zero floats), NEW vs OLD comparison breakdown, `SCOPE_BLOCKED` / warning details, ordered `W-0001..` workings with cited statutory parameters & `reading_level`, pack SHA-256 provenance, masked PAN (`*****1234*`) only, strict `html.escape(..., quote=True)` XSS escaping on every field, zero external assets (`http://`/`https://` absent), and CSP `default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`.
   - **`format=json`:** Renders `export_version: "1.0-draft"` diagnostic JSON with all `claims` forced `false`, `SNAPSHOT_NOT_EXPECTED_VALUE`, masked PAN only, and explicit notice that official Government of India / Income Tax Department ITR JSON schemas are NOT implemented or invented prior to official schema publication (`integration/platform/SPEC.md` Section 7).

## 2. Verification (Observed After Final Edit)

- `python -I -B integration\platform\test_result_export.py` -> `Ran 2 tests in 1.963s OK` (covering `CALCULATED_UNAPPROVED` & `SCOPE_BLOCKED` HTML/JSON exports, Indian rupee formatting, A4 `@page`, ordered `W-0001..` workings & citations, `claims=false`, `SNAPSHOT_NOT_EXPECTED_VALUE`, masked PAN, XSS escaping of `<script>`, `<img onerror>`, `<svg onload>`, `" onload=`, `401`/`405`/`400`/`404` edge/IDOR/STAFF checks, `audit_events` `results.export` verify, and live HTTP/1.1 TCP socket download).
- `python -I -B integration\platform\check_result_export_mutations.py` -> `mutants planted: 22, killed: 22` (`result_export.py`, `router.py`, `store.py`).
- `python -I -B integration\scan_repo.py` -> `scan_repo: CLEAN (0 findings)`.
- `integration\prepush.cmd` -> verified `PREPUSH: PASS` (`16/16` suites PASSED, `14/14` manifests, `integration/MANIFEST.sha256` `55` files, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact).

## 3. Boundaries & Claims

- Modified/created only permitted `DEV-11` files (`integration/platform/`, `integration/MANIFEST.sha256`, `contrib/DEV-11/`); `app/api/openapi.json` untouched per path rules (contract documented in `integration/platform/SPEC.md`).
- All compliance/approval flags remain `false` (`0/30` golden, `0/12` ITR CA-approved; `SNAPSHOT_NOT_EXPECTED_VALUE`).
