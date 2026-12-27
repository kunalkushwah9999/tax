# One-Product Capability Parity Map (`docs/architecture/PARITY.md`)

Status: DRAFT_UNAPPROVED (paired with `team/ADR-016_one-product-architecture.md`, PROPOSED).
Primary API: `autoca/backend/`. Secondary legal reference engine: Python `rulepacks/`. Default UI shell (pending `WP D08`): `autoca/web/`.

Legend: `YES` = present on primary; `PARTIAL` = exists with gap noted; `NO` = missing on primary (must port before retiring legacy side).

| # | Capability | AutoCA (`autoca/`) | Platform (`integration/platform/` + `web/`) | Primary Has It? | Closing WP | Priority |
|---|---|---|---|---|---|---|
| 1 | Auth: register / login / logout / PBKDF2 | `210k` iter, lock-free semaphore `8`, 5-fail lockout | `600k` iter (`params.json`), dummy timing pad | PARTIAL (raise/calibrate iter on target VM) | `C02` / `C14` | P1 |
| 2 | TOTP 2FA enroll & verify | Absent | Present (`/api/v1/auth/totp/*`) | NO | `C03` | P2 |
| 3 | Password change & session revocation | Absent | Present (`/api/v1/auth/password/change`) | NO | `C03` | P2 |
| 4 | Multi-tenant switch-tenant | Single workspace per account | Present (`/api/v1/auth/switch-tenant`) | NO | `C13` | P2 |
| 5 | RBAC roles | `3` (`INDIVIDUAL`, `FIRM_OWNER`, `STAFF`) | `6` (`ANON`, `INDIVIDUAL`, `FIRM_OWNER`, `FIRM_ADMIN`, `STAFF`, `PLATFORM_OPS`) | PARTIAL (add `FIRM_ADMIN`, `PLATFORM_OPS`, `permissions.json` parity) | `C13` | P2 |
| 6 | Cross-tenant isolation (`404`) | `404` on returns, `DELETE` client, valid `PATCH`; `422` on invalid status before tenant check | `404` everywhere | PARTIAL (check tenant before enum validation) | `C02` | P0 |
| 7 | PAN masking rule (last 4 only) | `AB***1234F` (`7` of `10` chars visible) | `*****0000*` (`4` chars visible) | NO (privacy defect) | `C17` | P0 |
| 8 | Session cookie & token egress | Returns `access_token` in JSON; lacks `Secure` + `__Host-` | `__Host-td_sid` `HttpOnly; Secure; SameSite=Strict` | NO (privacy defect) | `C17` | P0 |
| 9 | `/auth/me` & export PII minimization | Full email and `tenant_id` returned | Scoped profile DTO | NO (privacy defect) | `C17` | P0 |
| 10 | Compute engine: fast primary | C++20 daemon pool (`1.3 ms` single, `p95=21.18 ms` 50-way, `NOT_REPRESENTATIVE`) | Python worker subprocesses (`13.8 ms`, `p95=243.03 ms`, `NOT_REPRESENTATIVE`) | YES | `A19` | P1 |
| 11 | Dual-engine cross-verification | `verifier.py` (`25` pack + `3` v2 fallback = `28/30` match, `G29/G30` CA review) | Single rule-pack engine only | YES (expand matrix) | `A04` / `A05` / `A19` | P0/P1 |
| 12 | Versioned statutory rule packs | Reads `rulepacks/` via dual verifier | Native `ENGINE_PROTOCOL_V1` pipeline | YES (keep `rulepacks/` intact) | `A07`-`A16` | P1 |
| 13 | Assurance routing & `8` `claims.*` flags | `6` `claims.*` flags in `engine_result`; `ca_escalation` | `4` `claims.*` flags (`OPENAPI_CLAIMS_FALSE`) | PARTIAL (align all `8` flags false + `AUTO_CLEARED` schema) | `A05` / `E08` | P0/P1 |
| 14 | Client CRUD, search/filter/paging, bulk status | Present (`/api/v2/clients*`) | Basic CRUD + CSV `/api/v1/client-imports` | YES (confirm `STAFF` status-update policy) | `C13` | P2 |
| 15 | Optimistic concurrency (`ETag`/`If-Match`) | `expected_version` integer on client `PATCH` | HTTP `ETag`/`If-Match` across returns/docs/clients | PARTIAL (standardize `ETag` + `If-Match`) | `C02` | P2 |
| 16 | Payload-bound `Idempotency-Key` | `BEGIN IMMEDIATE` SHA-256 `409` on client create | Repository-wide `Idempotency-Key` replay | PARTIAL (extend across all mutations) | `C02` | P2 |
| 17 | Financial importers (Broker, Form16, AIS, Bank, Corp Action, RSU, PDF) | Present (`/api/v2/import/*`) | Absent (client CSV only) | YES | `S01` / `C06` | P2 |
| 18 | GST, TDS, TCS, GSTR-9, FVU precheck | Present (`/api/v2/gst/*`, `/tds/*`, `/tcs/*`) | Absent | YES (draft-only labels) | `S03` / `E08` | P1/P3 |
| 19 | Planners (Advance Tax, CTC, ITR-U, Notice, Optimizer) | Present (`/api/v2/plan/*`, `/notice/*`, `/ais/*`) | Absent | YES | `A11` / `B05` / `B06` | P1/P2 |
| 20 | Export draft (HTML + JSON + ITR schedule) | HTML A4 + JSON + `itr_draft` (`DRAFT_NOT_OFFICIAL_ITD_SCHEMA`) | HTML A4 + full workings JSON (`52003` bytes, citations) | PARTIAL (include full workings/citations in JSON export) | `A17` / `D03` | P2/P3 |
| 21 | Audit hash-chain & listing | `/api/v2/audit/verify` returns `ok` + `checked` + `head_hash` | Verify + paginated `GET /api/v1/audit-events` + tamper anchor | PARTIAL (add `/audit-events` list + off-box anchor) | `C05` | P2 |
| 22 | DPDP consents, cooling-off erasure, export | `/api/v2/me/export`, immediate `/me/erase`, `ETM1`/`KMS1` | `/consents` grant/withdraw, cooling-off erasure + cancel | PARTIAL (port consents + cooling-off + cancel) | `C10` | P2 |
| 23 | Document upload bytes pipeline & metadata | Local PDF text parse (no managed blob store) | Metadata CRUD (`/documents/{id}`, no bytes) | PARTIAL (unified safe upload pipeline) | `C06` | P2 |
| 24 | Durable job queue & compliance calendar | Present (`jobs_v8.py`, `practice_v8.py`) | Absent | YES | `C15` | P2 |
| 25 | Online backup / verify / restore CLI | Present (`autoca/backend/ops_v4.py`, `165.4 ms`) | Present (`integration/platform/backup.py`, `264.0 ms`) | YES (add unified runbook + restore drill) | `C05` / `C11` | P2 |
| 26 | OpenAPI 3.1 contract & closed-schema lint | No formal OpenAPI JSON yet | `app/api/openapi.json` (`36` paths) + `app/tests` lint | NO | `C02` / `A07` | P1 |
| 27 | Web UI: simple wizard & EN/HI parity tests | 9-tab UI (`autoca/web/`), EN/HI `DRAFT_TRANSLATION` | Guided wizard (`web/`), `15` Node tests + `44` web mutants | PARTIAL (port wizard flow, privacy DOM checks, Node + mutant tests) | `D08`-`D15` | P0/P1 |
| 28 | Claims hygiene in docs & status enums | Contains `READY_FOR_FILING` client status enum & overclaiming titles | Clean `DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED` wording | NO (cleanup needed) | `E08` | P1 |
| 29 | Single dev start command (`run_dev.{py,cmd}`) | `autoca/run.py` (no `.cmd` twin) | `integration/run_taxdesk.cmd` | YES (`tools/run_dev.{py,cmd}` added in `A18`) | `A18` | P0 |
| 30 | Sealed baseline (`taxdesk/`) & `ICI_0_1` | Untouched | Untouched | YES (always protected) | - | - |

## Notes

- Nothing in `integration/platform/` or `web/` is deleted in `WP A18`.
- `rulepacks/` is NOT retired: it is the independent second engine and the authoritative repository for statutory parameters.
- Measurements above are strictly `NOT_REPRESENTATIVE` (developer laptop, `12` threads, Python `3.14.11`).
