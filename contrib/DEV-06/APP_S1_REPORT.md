# DEV-06 APP S1 report

Status: DRAFT_UNAPPROVED. Nothing here is approved, reviewed or production-ready, and the lead has not reviewed it. Zip: `DEV-06_APP_S1_r1.zip`. Slice S1 (design), delivered 2026-12-13; the benchmark ran on 2026-12-11.

## What was built

- `app/DESIGN.md`: two pages: who is hurt, three options each with advantages, disadvantages and fix, the chosen design, out of scope, and a table PROBLEM to FEATURE to TEST ID.
- `app/api/openapi.json`: hand-written OpenAPI 3.0.3, 52 operations on 36 paths, 79 schemas; `app/api/permissions.json`: 48 permissions by 6 roles, the single source of the roles matrix.
- `app/docs/API_CONVENTIONS.md` (roles, tenancy rules, error model, idempotency, pagination, concurrency, versioning), `CAPACITY_MODEL.md` (paper model, every number reproducible by `tools/capacity_model.py`), `ADR-013_engine-hosting.md` (three options, micro-benchmark, decision), `OPS_CONTRACT.md` (what DEV-07's restore drill needs).
- `app/db/schema_mysql8.sql`: 16 tables, composite tenant keys, `verify_schema.sql` for the VM. UNTESTED_ON_MYSQL.
- `app/config/params.json`: legal parameters (retention, age) kept apart from PRODUCT_POLICY parameters and capacity assumptions.
- Java in-memory store (ids, signed cursor, tenant-scoped repository with optimistic concurrency and assignment visibility, idempotency store, audit hash chain, retention dates) with a plain-JDK test runner; a stand-in pack in Python and Java for the benchmark.
- `app/DECISIONS.md` (25 decisions), `GAPS.md`, `OPEN_QUESTIONS.md`, `PROVENANCE.md`, `README.md`.

## Tests (real runs, `python3 -I app/tests/run_all.py`)

Machine: Intel(R) Xeon(R) Processor @ 2.30GHz, 1 logical CPU, Python 3.12.3, OpenJDK 21 (Java compiled at source level 17 through the JDK compiler module; no javac launcher, no MySQL, no network).
Hand-derived vectors: 30 capacity vectors (arithmetic written before the code ran) and 26 pack vectors (18 valid, 8 error rows) that agree in Python and Java, with boundaries just below, at and just above each threshold, zero, huge values, rounding at .5, both regimes.
Seeded property tests do not apply: no randomised generator exists in this slice (the store tests are deterministic and concurrent). Hostile-input tests: stand-in pack (T-BEN-41), worker frames (T-BEN-44), cursors (T-STO-10), ids (T-STO-03), capacity inputs (T-CAP-48). Security and REST tests need a server: S3.

| test module | tests (all passing) |
|---|---|
| test_s1_bench | 38 |
| test_s1_capacity | 42 |
| test_s1_ddl | 12 |
| test_s1_hygiene | 12 |
| test_s1_openapi | 15 |
| test_s1_permissions | 9 |
| test_s1_store_java | 52 |

Total before the manifest test: 180; with `test_s1_manifest` (T-MAN-01): 181.

Clean-room rerun: the candidate zip (same 51 files except this report and the manifest) was unzipped into an empty folder and `python3 -I app/tests/run_all.py` ran there: RESULT passed=181 failed=0 errors=0 skipped=0 total=181. `app/tools/check_zip.py` on that zip: 51 files, 0 problems. The founder's grep (Drive links, home paths, Windows user paths) over the unzipped folder printed nothing. The final zip was checked the same way after this report was filled in; that result is in the chat reply, not in this file, because a file cannot contain the hash of its own zip.

## Mutation check (`app/MUTATION_RESULTS.json`)

Planted 127, killed 127, survived 0, invalid 0. Each bug is planted into a copy and the targeted test modules must fail; the baseline of the same modules is green first.

| area | planted | killed |
|---|---|---|
| stand-in pack, worker and benchmark file | 10 | 10 |
| capacity parameters and code | 16 | 16 |
| MySQL schema | 19 | 19 |
| documents (wording, secrets, links, drift) | 12 | 12 |
| Java in-memory store | 32 | 32 |
| OpenAPI contract | 28 | 28 |
| permission matrix | 10 | 10 |

History, stated honestly: the first Java run had one survivor (J26, the audit hash dropping the previous hash). That exposed a missing test, T-STO-51 (a consistent forgery of one event); after adding it the mutant is killed. Limit: these mutants are bugs in design files and the Java store; they say nothing about the future server.

## Benchmark (ADR-013), NOT_REPRESENTATIVE

`app/perf/ENGINE_BENCH_2026-12-11.json`: 30 closed-loop threads, stand-in pack with invented parameters, in-process Java against a JVM-supervised Python pool. Findings: hosting overhead is about 22 microseconds per call; a fair FIFO admission gate sized to the CPUs cut p95 from 128 to 33 ms (medium weight) and from 770 to 228 ms (heavy) for the sidecar; Python spends 6.6 to 8 times the CPU of the Java port on this Decimal-heavy loop; decision: Python sidecar now, Java port only by measured promotion.

## Problems found by my own checks and fixed

Trailing-newline hole in the stand-in pack's money pattern (Python `match` with `$`); `sessions.role` without a CHECK; no membership home for the ops role (now a PLATFORM tenant kind); a missing 405 response; unfair scheduling tails (now a design rule); an audit-test gap (T-STO-51). Details: GAPS.md "Fixed during the gap check".

## Assumptions and decisions

25 decisions in DECISIONS.md. Main assumptions: ICI is opaque to the platform; documents have ASSUMED_API statuses; retention default 8 years with 10 as the alternative (OPEN_QUESTIONS Q1); PBKDF2 600,000 iterations from memory of public guidance; all capacity inputs are ASSUMPTION_NOT_MEASURED.

## What I could not do, and the top risks

- The repo at commit 21635dd was not reachable (a stale 2026-11-04 snapshot of an older layout was all that loaded). ICI field names, ADR-011/012 text and the F-1/F-2 descriptions were not read; the founder is asked in the handoff.
- No MySQL: the schema is lint-tested only. No official OpenAPI validator offline. No load on the target VM: every capacity statement is a TARGET or an ASSUMPTION.
- Top risks: (1) the hand-rolled JSON/HTTP layer of S2 is the biggest bug surface; (2) real latency and login cost on the Ampere VM are unknown.
