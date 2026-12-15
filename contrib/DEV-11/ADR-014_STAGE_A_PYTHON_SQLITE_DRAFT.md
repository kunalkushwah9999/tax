# ADR-014 (DRAFT): Stage A Runtime Stack — Python Stdlib + SQLite WAL

- **Status:** DRAFT (`F-B` Team Lead Decision recorded `2026-12-15` by `DEV-11`; awaiting Team Docs Developer final editorial sign-off)
- **Deciders:** Founder / Team Lead, `DEV-11`

## Context

`app/` established OpenAPI v1 schemas (`app/api/openapi.json`), RBAC matrix (`app/api/permissions.json`), system/legal policy parameters (`app/config/params.json`), MySQL 8 DDL (`app/db/schema_mysql8.sql`), and a partial Java JDK source tree (`app/src/`). Meanwhile the active rulepack pipeline (`RETURN_INPUT_V1` -> `ASSEMBLER_FY2526` -> `COMPUTE_RESULT_V1`) runs cleanly under Python 3 stdlib over `ENGINE_PROTOCOL_V1`. Local and developer environments (including `DEV-11` host `Q11-001`) lack a Java JDK (`53` Java tests skipped `SKIPPED_NO_JDK`), blocking end-to-end delivery and live browser verification of `app/` if Stage A waited on Java/MySQL.

## Decision (`F-B`)

Adopt the runnable **Python stdlib HTTP server + SQLite WAL store + isolated `ENGINE_PROTOCOL_V1` Python worker subprocesses** (`integration/platform/`, `integration/engine/`) as the **official Stage A platform stack**. Defer the Java JDK HTTP runtime (`app/src/`) and MySQL 8 deployment (`app/db/schema_mysql8.sql`) cleanly to **Stage B**.

## Consequences & Preserved Invariants

1. **Zero Contract Drift:** All `36` paths in `app/api/openapi.json`, role matrix `app/api/permissions.json`, limits in `app/config/params.json`, strict RFC 9457 JSON edge rules, `ETag`/`If-Match` optimistic locking, `Idempotency-Key` replay safety, PBKDF2-SHA256 (`600,000` rounds), TOTP, DPDP consents/export/7-day cooling-off erasure, and per-tenant SHA-256 hash-chained `audit_events` are preserved verbatim in Stage A.
2. **Engine Isolation Preserved:** HTTP workers communicate with `integration/engine/worker.py` (`python -I -B`) solely over `ENGINE_PROTOCOL_V1` (`>I` length-prefixed JSON frames) with startup `MANIFEST.sha256` & `PACK_MANIFEST_V1` digest verification (`bundle_sha256`).
3. **Honest Boundaries:**
   - Stage A capacity limits, Oracle VM systemd/Nginx provisioning, and production MySQL 8 failover remain `UNTESTED_ON_TARGET`.
   - Java compilation and `53` `SKIPPED_NO_JDK` assertions under `app/` remain deferred until Stage B on JDK-provisioned runners (`Q11-001`).
   - All tax outputs remain `DRAFT_UNAPPROVED` with `claims.* = false` (`0/30` golden, `0/12` ITR CA approvals).
