# TaxDesk platform and backend: DESIGN (slice S1)

Status: DRAFT_UNAPPROVED. API v1, DEV-06, delivered 2026-12-13 (benchmark run 2026-12-11). Every number is a TARGET or an ASSUMPTION unless marked MEASURED, and every measurement is NOT_REPRESENTATIVE of the target VM.
The repo at commit 21635dd was not reachable (only a stale 2026-11-04 snapshot): this is designed from the COMMON RULES facts; ICI field names and the F-1/F-2 texts are NEEDS_VERIFICATION (GAPS G-01).

## 1. Who is hurt today

| who | pain today | how others handle it | our answer |
|---|---|---|---|
| taxpayer | pay first then upsell, refund delays, weak support (public ClearTax reviews, SECONDARY); numbers without reasons; no way to erase data | the government portal pre-fills ITR-1/4 and has a chatbot; Tax2win, Quicko, TaxBuddy, myITreturn self-file at roughly Rs 49 to 2,400 (SECONDARY) | calculator before signup, price before work, workings with every result, export and erasure, operators cannot read tax data |
| CA firm | chasing documents on WhatsApp and Excel, hand reconciliation, no per-staff isolation or audit trail visible in desktop tools such as Winman or CompuTax (MEMORY_ONLY: desktop products), marketplaces assign experts from their own pool | NEEDS_VERIFICATION: firm tools of the web players are not public | firm, staff, client isolation enforced by the database, assigned-only visibility, append-only audit, CSV import |
| founder-ops | solo, one free VM that can be reclaimed, no pager | n/a | boring stack, one health and ready contract, restore checklist, every parameter in one file |

## 2. Options for the platform shape

| option | advantages | disadvantages | fix |
|---|---|---|---|
| A. JDK-only modular monolith plus MySQL, engine behind an interface (chosen) | the sealed 5.5.0 parts exist and are tested; only dependency is the JDBC jar; one JVM plus a small Python pool fits 12 GiB; contract-first | hand-rolled HTTP and JSON is bug surface; one JVM can stall on GC; one VM is one failure point | strict JSON limits and the S3 abuse suite; heap 2 GiB, bodies at most 256 KiB, fair bounded queues; OPS_CONTRACT and a restore drill |
| B. Framework monolith (Spring Boot style) | mature HTTP, validation and security code | big dependency tree and CVE surface; heavier RAM (ASSUMPTION); cannot be built offline here; discards the tested parts | no cheap fix: rejected for milestone 1; the OpenAPI-first contract keeps the door open |
| C. Split services (API, engine service, worker) | fault isolation, independent scaling | three deploy units on a 2-core VM, network hops, ops load on a solo founder | keep the engine as JVM-supervised child processes (ADR-013); split only when a second VM exists |

## 3. Chosen design (details in the files named in section 6)

- **Tenancy.** A bearer token is bound to one workspace and one role; the tenant never comes from a URL or body. Every tenant table is keyed (tenant_id, id) and every child foreign key is composite, so the database refuses a cross-tenant link. Another tenant's, unassigned or deleted object is always 404.
- **Roles.** Six roles; `permissions.json` is the single matrix, OpenAPI points at it, tests derive from it. STAFF see assigned clients only; PLATFORM_OPS can suspend a workspace and read counters, never tax data.
- **Compute.** `/api/v1/compute` is stateless and may be anonymous behind a flag; `/returns/{id}/compute` stores an immutable run (inputs snapshot, pack manifest, envelopes). Status is only DRAFT_UNAPPROVED, CALCULATED_UNAPPROVED or SCOPE_BLOCKED and `claims` are fixed false.
- **Engine.** Python packs run unchanged in a JVM-supervised worker pool behind a fair FIFO gate sized to the cores (ADR-013); a Java port is allowed only for a pack that is measured hot and stable.
- **Contract rules.** Money is a string, problem+json errors with stable codes, Idempotency-Key on creating POSTs, signed cursor pagination, ETag with If-Match, additive versioning under `/api/v1`.
- **Data.** 16 MySQL 8 tables; sensitive blobs encrypted under a per-tenant key, so erasure is "delete rows and destroy the key"; per-tenant audit hash chain with an off-box anchor; retention is a parameter (default 8 years, alternative 10, OPEN_QUESTIONS Q1).
- **Login cost.** PBKDF2 behind one hash slot and a bounded queue so a login storm cannot starve compute; per-account and per-IP brakes.

## 4. Out of scope for S1

The server itself (S2), the REST abuse suite (S3), load runs (S4), the CA module and file bytes (S5), payments (S6), e-mail or SMS, a client portal login, tenant closure, support access to tenant data, a WAF or captcha. Every item is listed with a next step in GAPS.md.

## 5. PROBLEM to FEATURE or RULE to TEST ID

| problem | feature or rule | test ids |
|---|---|---|
| staff read clients they are not assigned to | assignment-scoped visibility, 404 not 403 | T-STO-21, T-STO-22, T-PRM-04 |
| one workspace reaches another's data | tenant-bound token, composite keys and foreign keys, no tenant in URL or body | T-DDL-02, T-DDL-03, T-OAS-13, T-STO-13 |
| operators read customers' returns | PLATFORM_OPS holds no data permission | T-PRM-05 |
| body fields set owner, role or status (mass assignment) | closed request schemas, server-owned fields forbidden | T-OAS-09, T-STO-25 |
| a double tap or flaky link creates two returns or runs | Idempotency-Key with fingerprint and TTL | T-OAS-05, T-STO-29, T-STO-30 |
| two staff overwrite each other | ETag and If-Match | T-STO-15, T-STO-14 |
| lists skip or repeat rows between pages | signed cursor, newest first, strict limit | T-STO-17, T-STO-18, T-OAS-06 |
| bad input crashes the calculator or turns money into a float | strict JSON, money strings, problem+json, hostile-input tests | T-OAS-08, T-OAS-12, T-BEN-41 |
| a result looks approved or filing-ready | claims fixed false, three statuses only | T-OAS-10, T-DDL-06 |
| 30 callers blow the 300 ms target | service-time budget, fair FIFO gate, engine decision from a benchmark | T-CAP-07, T-CAP-43, T-BEN-53 |
| password hashing starves compute on two cores | one hash slot, bounded queue, rate brakes | T-CAP-42, T-CAP-47 |
| someone edits the audit trail | hash chain, external anchor | T-STO-39, T-STO-40, T-STO-43 |
| erasure versus backups and retention doubt | crypto-shredding, cooling-off, parameter with both numbers | T-STO-26, T-STO-48, T-STO-50 |
| the database outgrows the volume | sizing for both retention values | T-CAP-46, T-CAP-41 |
| hot lists are slow | indexes for each hot query, DDL and API enums kept equal | T-DDL-05, T-DDL-06 |
| a public repo leaks data or overclaims | secret and PII scan, banned-wording scan | T-HYG-01, T-HYG-02 |

## 6. Where the details are

`docs/API_CONVENTIONS.md` (matrix, tenancy, errors, idempotency, pagination, versioning), `api/openapi.json`, `api/permissions.json`, `db/schema_mysql8.sql`, `docs/CAPACITY_MODEL.md`, `docs/ADR-013_engine-hosting.md`, `docs/OPS_CONTRACT.md`, `config/params.json`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`.
