# Decisions taken instead of asking (ADR-011 style)

Status: DRAFT_UNAPPROVED. Nobody could be asked mid-way, so each open point got a stated default. Reversal cost: L low, M medium, H high.

| id | decision | why | rejected alternative | reversal |
|---|---|---|---|---|
| D-01 | JDK-only modular monolith plus MySQL; engine behind an interface | the sealed 5.5.0 parts bin is JDK-only and tested; build network is off; fewest dependencies | Spring Boot style framework | M, contract-first API keeps it open |
| D-02 | opaque tenant-bound bearer token in the `Authorization` header, no cookies | no CSRF surface; tenant fixed per token; stored hashed | session cookie plus CSRF token | M |
| D-03 | one workspace per token; `switch-tenant` issues another | no tenant id in URLs or bodies (one documented exception each for switch and ops suspend) | `X-Tenant` header or `/firms/{id}/...` paths | M |
| D-04 | ids are time-ordered 128-bit, `prefix_` plus 26 Crockford chars, stored BINARY(16) | non-enumerable, index-friendly, prefix catches mix-ups | auto-increment ids; random UUIDv4 | H after launch |
| D-05 | every tenant table keyed (tenant_id, id); child foreign keys composite | the database itself refuses a cross-tenant link | single-column foreign keys | H |
| D-06 | cross-tenant, unassigned and deleted objects answer 404, never 403 | no existence oracle | 403 | L |
| D-07 | errors are RFC 9457 problem details with stable codes; `SCOPE_BLOCKED` is HTTP 200 | UI localises from the code; a refusal to compute is a result, not a failure | 422 for scope blocks | L |
| D-08 | cursor pagination, signed cursor, strict limit 1 to 100 | stable under inserts; no silent clamping | offset pagination | M |
| D-09 | `Idempotency-Key` required on creating POSTs, scope tenant+user+route+key, 24 h, 5xx never stored | safe retries on flaky mobile links | none | L |
| D-10 | ETag and `If-Match` on every mutable resource; income inputs exist at version 1 from return creation | no lost updates; no special first-write case | last write wins | M |
| D-11 | engine = JVM-supervised Python worker pool over stdin/stdout pipes, whole pipeline in one call; Java port only by measured promotion | one reviewed implementation; ADR-013 | port all packs; TCP localhost sidecar | M |
| D-12 | compute and hash admission is a fair FIFO gate sized to the cores | benchmark: tail 3 to 20 times smaller than OS scheduling | unbounded thread-per-request | L |
| D-13 | anonymous calculator allowed by default behind `compute.anonymous_enabled` | acquisition channel; competitors are pay-first | account required | L |
| D-14 | PBKDF2WithHmacSHA256, 600,000 iterations (calibrate on the VM), one hash slot, bounded queue | only slow hash in the JDK; leaves a core for compute | scrypt or argon2 (not in the JDK) | M |
| D-15 | per-tenant data key; sensitive blobs encrypted at application level; PAN encrypted with a blind index; Aadhaar number never stored; client display name stays searchable plaintext | erasure by destroying the key; CA search needs names | encrypt everything; plaintext PAN | H |
| D-16 | per-tenant audit hash chain, external anchor, app database user has no UPDATE or DELETE on audit_events | tamper evidence a solo founder can run | plain log table | M |
| D-17 | one PLATFORM workspace for the operator role; it owns no tax data and the role has no data permission | the founder cannot read customers' returns | ops super-user | M |
| D-18 | document status values REQUESTED, RECEIVED, REJECTED, NOT_APPLICABLE, marked ASSUMED_API until DEV-05's CHECKLIST model exists; no "verified" value | hard rule 1 | invent a verified state | L |
| D-19 | retention default 8 years as a parameter, alternative 10 documented with both numbers | law unconfirmed: OPEN_QUESTIONS Q1 | block erasure until answered | L |
| D-20 | UTC timestamps with milliseconds; money and rates as strings; no JSON number type in the contract | hard rule 5; no float anywhere | numbers with a "precision" note | H |
| D-21 | return status has exactly three values and `claims` flags are fixed false in the schema | hard rule 1 | status machine toward "filed" | L |
| D-22 | tests: Python `unittest` plus a plain-JDK runner; Java compiled with the JDK's compiler module at source level 17 (`--release 17` is missing in this JRE image) on JDK 21 | no network, no JUnit, no javac launcher here | skip Java tests | L |
| D-23 | zip `DEV-06_APP_S1_r1.zip`; `MANIFEST.sha256` lines are `sha256 size path`, sorted, listing every other file of the zip | ICI's exact manifest format was unreadable; one line per file is the stated rule | none | L |
| D-24 | MySQL via JDBC jar from `--jdbc-jar`, no ORM, no connection-pool library | JDK-only rule; `ConcurrentMysqlStore` pattern exists | add a pool dependency | M |
| D-25 | chat replies to the founder in 3 to 6 short Hinglish lines; everything else in English | COMMON RULES | none | L |
