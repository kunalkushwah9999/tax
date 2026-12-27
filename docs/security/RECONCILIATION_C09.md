# Security Control Reconciliation (`docs/security/RECONCILIATION_C09.md`, WP C09)

> Status: `DRAFT_UNAPPROVED` — replaces the blind "source not read" gap (`G01`) with real repository evidence (`integration/platform/`, `autoca/`, `app/redteam/`). Human penetration test (`H-3` / `G24`) remains **`NOT_RUN`**.

| Control Area | Status | Real Code Evidence | Automated Test Evidence |
|---|---|---|---|
| AuthN / Session revocation | `EXISTS` | `integration/platform/router.py`, `autoca/backend/` | `app/redteam/RESULTS.md` (`RT-01..RT-10 PASS`), `test_egress_privacy.py` |
| RBAC / Privilege escalation | `EXISTS` | `_require_permission()` in `router.py` | `RT-11..RT-20 PASS`, `test_authz_matrix.py`, AutoCA 56/56 routes |
| Tenant isolation (`404` cross-tenant) | `EXISTS` (note `RT-25/26`) | `store.py` scoped queries by `tenant_id` | `RT-21..RT-24`, `RT-27..RT-30 PASS`; `RT-25/26` uniform RBAC `403` for `INDIVIDUAL` |
| Mass assignment / Closed JSON keys | `EXISTS` | `strict_json.py` `require_closed_keys` | `RT-31..RT-38`, `RT-49..RT-58 PASS` |
| SQL injection | `EXISTS` | Parameterized `?` SQLite queries | `RT-39..RT-48 PASS` |
| CSRF / CORS / Security headers | `EXISTS` | `router.py` `_enforce_cookie_csrf`, `API_SECURITY_HEADERS` | `RT-68..RT-69`, `RT-84 PASS` |
| Rate limiting (XFF-safe) | `EXISTS` | `check_rate_limit` keyed on socket IP | `RT-72..RT-74 PASS` |
| Idempotency & optimistic locking | `EXISTS` | `idempotency_keys`, `If-Match` ETag | `RT-75..RT-76 PASS`, `integration/platform/chaos/test_chaos.py` |
| Tamper-evident audit chain | `EXISTS` | SHA-256 chain in `store.py` + `sqlite_ops.py` | `RT-77 PASS`, `ops/tests/test_ops_c05_c11.py` |
| Sensitive-data egress masking | `EXISTS` | `C17` closed schemas + server masking | `egress_probe` CLEAN, `test_d15_browser_dom_sentinels.py` |
| Field AES-GCM / Cloud KMS | `MISSING` (`H-5`) | `app/security/key_provider.py` (`CloudKmsProvider`) | Honest `CLOUD_KMS_NOT_CONFIGURED` (`ADR-019`) |
| Scanned PDF OCR + ClamAV byte scan | `PARTIAL` (`FUTURE-09`) | `services/docextract/` + `doc_parser.py` | Magic bytes/zip-bomb/size tested; live ClamAV/OCR `NOT_RUN` |
| External penetration test | `MISSING` (`H-3`) | Scope: Nginx + Python API + SQLite/MySQL + AutoCA C++ | `NOT_RUN` (needs independent human tester) |

## Human Pentest Scope (`H-3` / `G24`)
1. Multi-tenant firm/staff authorization matrix & IDOR fuzzing across all API routes.
2. Authentication/CSRF/session fixation & step-up reveal endpoint testing.
3. PDF/CSV/XML upload parser fuzzing (zip bombs, polyglots, decompression limits).
4. Infrastructure hardening on target OCI VM (TLS, firewall, SSH, backup encryption).
