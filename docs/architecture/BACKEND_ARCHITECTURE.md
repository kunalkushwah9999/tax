# Backend Architecture — ReduceTaxPe (Modular Monolith + Polyglot Compute Pool)

> Avoids premature microservices while isolating high-throughput integer math in C++20 `__int128` behind a race-free Go gateway.

## 1. Module Boundaries
- **`autoca/backend/server.py`**: Loopback-default HTTP API server (68 `/api/v2/` routes), strict CSP/headers, CSRF (`X-Requested-With: fetch`), rate limiting, `HttpOnly` + `SameSite=Strict` cookies, static UI serving.
- **`autoca/backend/store_v3.py`**: Multi-tenant SQLite WAL store (18 tables, `ETM1` Encrypt-then-MAC envelope, `PBKDF2_SEM=8`, hash-chained `audit_events`, optimistic locking, `idempotency_keys` SHA-256 conflict detection, `0` unscoped tenant SQL queries). Aligned with `app/db/schema_mysql8.sql` (verified on real MySQL 8.4 CI).
- **`autoca/backend/saas_billing.py`**: Commercial plan catalog (`6` plans), server-side `check_entitlement()`, exact `Decimal` GST draft invoice preview, proration credit, HMAC webhook verifier, honest zero-fake-revenue `compute_saas_metrics()`.
- **`autoca/backend/gst_engine.py`**: GSTIN Mod-36, GSTR-1/2B/3B/Rule 88A, GSTR-9 draft, INV-01 v1.1 validator, TDS/TCS, Pre-FVU check, caret-delimited TDS draft workpaper (`.txt`) export.
- **`autoca/backend/importers.py` / `doc_parser.py`**: CSV formula-safe importers (FIFO, grandfathering, corporate actions, foreign RSU Rule 115 TTBR) + bounded FlateDecode PDF parser (`4 MiB`/stream, `16 MiB` total).
- **`autoca/backend/dag_orchestrator.py` / `integration/engine/autoca_orchestrator.py`**: 15-node Kahn DAG + deterministic rulepack routing (`AUTO_DRAFT_VERIFIED_MATH`, `ORDER_DEPENDENT_REVIEW`, `NEEDS_INFO`, `CA_REQUIRED_BY_LAW`).
- **`autoca/cpp_engine/tax_engine.cpp`**: Exact `__int128` native engine (ASan+UBSan `650` fuzzed inputs CLEAN).
- **`services/gateway_go/`**: Go stdlib HTTP gateway wrapping `1..64` warm C++20 daemon workers (`atomic.Pointer[os.Process]`, CR/LF NDJSON guard, `SIGTERM` drain, `-race` verified in CI).
- **`services/{assist,billing,docextract,notifications}/`**: Isolated adapter boundaries (LLM, live PG, OCR, SMTP/SMS/WhatsApp **OFF by default**).
- **`taxdesk/`**: Sealed legacy Java `5.5.0` baseline (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, untouched).
