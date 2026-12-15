# ADR-014 - Stage A Platform Stack Decision (Python Stdlib + SQLite WAL + Vanilla Web)

- **Date:** 2026-12-15 (IST)
- **Status:** ACCEPTED (Stage A)
- **Owner:** Founder (Kunal Kushwah)
- **Supersedes / Formalizes:** `contrib/DEV-11/ADR-014_STAGE_A_PYTHON_SQLITE_DRAFT.md` (`F-B` Team Lead ruling)

## Context

TaxDesk began with a Java 17 / MySQL 8 architectural specification under `app/` (`app/api/openapi.json`, `app/api/permissions.json`, `app/db/schema_mysql8.sql`, and partial skeleton `app/src/`), alongside a working Python 3 standard-library tax computation pipeline (`RETURN_INPUT_V1`, `ASSEMBLER_FY2526`, `ENGINE_PROTOCOL_V1`, `COMPUTE_RESULT_V1`) and vanilla ES-module UI (`web/`). Several development hosts (including Windows developer environments `Q11-001`) lack a JDK 17 runtime or MySQL 8 instance (`53` Java tests `SKIPPED_NO_JDK`), delaying end-to-end delivery if Stage A waited on Stage B Java/MySQL parity.

Meanwhile, `DEV-11` delivered a complete Python stdlib HTTP + SQLite WAL server (`integration/platform/`) implementing all `36` paths in `app/api/openapi.json`, RBAC from `app/api/permissions.json`, isolated `ENGINE_PROTOCOL_V1` worker subprocesses (`integration/engine/`), PBKDF2-HMAC-SHA256 (`600,000` iterations), TOTP, optimistic concurrency (`ETag`/`If-Match`), `Idempotency-Key` state transitions, DPDP consents/export/cooling-off erasure, and per-tenant SHA-256 hash-chained audit logs, verified live end-to-end with Chromium browser runs against `web/`.

## Decision

1. **Adopt Python Stdlib + SQLite WAL + Vanilla Web UI for Stage A:** The production candidate architecture for Stage A is the stdlib HTTP + SQLite WAL backend (`integration/platform/`) paired with isolated Python rulepack worker subprocesses (`integration/engine/`) and zero-dependency vanilla ES-module frontend (`web/`).
2. **Defer Java Server & MySQL 8 to Stage B:** The Java 17 server (`app/src/`) and MySQL 8 schema (`app/db/schema_mysql8.sql`) are explicitly deferred to Stage B. Contract shapes (`openapi.json`, `permissions.json`, `ENGINE_PROTOCOL_V1`, `COMPUTE_RESULT_V1`) stay shared so Stage B promotion requires no frontend or rulepack rewrite.

## Consequences

- **Immediate Runnability:** Stage A runs offline and on target Linux hosts with Python 3.10+ stdlib only (`0` external pip/npm/Maven dependencies, reproducible `integration/run_taxdesk.cmd` on Windows, systemd/Nginx templates in `ops/`).
- **Contract Parity Preserved:** All `36` OpenAPI operations, closed JSON validation rules, tenant isolation (`404` on cross-tenant lookup), and `claims.* = false` safety invariants operate identically in Stage A.
- **No Fake Approvals or Scale Proof:** `0/30` golden cases and `0/12` ITR-form cases remain unapproved (`DRAFT_UNAPPROVED`), and all Stage A performance metrics on developer hardware stay strictly `NOT_REPRESENTATIVE`.

## Explicit Risks Accepted in Stage A

1. **Single HTTP Process:** `TaxDeskHTTPServer` runs as one Python OS process (`ThreadingHTTPServer`), creating a single-process availability boundary without in-app cluster supervision (`systemd` restart required on crash).
2. **SQLite WAL Write-Lock Serialization:** SQLite WAL permits concurrent readers (`SELECT`) but serializes all writers (`INSERT`/`UPDATE`/`DELETE` across sessions, returns, audit hash-chains, and idempotency records) under one writer lock.
3. **No Horizontal Multi-Node Scale (`SCALE_LOCAL_ONLY`):** Local SQLite files and in-memory IP/account rate-limit windows (`_ip_failures`, `_rate_buckets`) cannot share state across multiple VM instances behind a load balancer.

## Concrete Triggers for Revisiting (Promote to Stage B Java + MySQL 8)

Revisit and initiate Stage B migration ONLY when **observed measurements** (never unmeasured user-count guesses) cross one or more of these thresholds:

1. **Measured Write Contention:** Live server metrics on target hardware observe `SQLITE_BUSY` / write-lock timeouts exceeding `0.5%` (`> 5 per 1,000` write requests) or SQLite lock wait `p95 > 100 ms`.
2. **Measured API Latency Threshold:** Sustained measured compute or persistence `p95 > 300 ms` across a `>= 5` minute run on the target Oracle Always Free VM (`2 OCPU`, `12 GiB` RAM) under `ops/loadtest/load_runner.py --target-hardware-note ...` after Stage A tuning.
3. **Multi-Instance / HA Requirement:** Deployment scales beyond `1` VM host (multi-node load balancing, active failover, or shared external rate limiting/session store needed).
4. **Verified Stage B Toolchain Readiness:** A provisioned JDK 17+ and MySQL 8 environment passes the full Java suite (`app/tests/run_all.py`, zero `SKIPPED_NO_JDK`), MySQL schema verification, and end-to-end equivalence tests against Stage A fixtures.
