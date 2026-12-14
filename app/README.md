# app/ : TaxDesk platform and backend (DEV-06)

Status: DRAFT_UNAPPROVED. Slice S1 (design, API contract, database schema, capacity model, engine-hosting decision). No server exists yet; S2 builds the JDK-only skeleton.

Run every test (Python 3 stdlib and a JDK, no network): `python3 -I app/tests/run_all.py` from the repo root. Java tests compile with the JDK's own compiler through `app/tools/JavaBuild.java`; without a JDK they are reported SKIPPED_NO_JDK.
Re-run the benchmark: `python3 -I app/perf/engine_bench/run_bench.py --date YYYY-MM-DD` (NOT_REPRESENTATIVE). Re-check the manifest: `python3 -I app/tools/make_manifest.py --check`.

| path | what |
|---|---|
| `DESIGN.md` | the two-page design (start here) |
| `docs/API_CONVENTIONS.md` | roles and permissions, tenancy, errors, idempotency, pagination, versioning |
| `docs/ADR-013_engine-hosting.md`, `docs/CAPACITY_MODEL.md`, `docs/OPS_CONTRACT.md` | engine hosting decision, capacity on paper, backup and restore contract |
| `api/openapi.json`, `api/permissions.json` | the contract and the permission matrix (single source of truth) |
| `db/schema_mysql8.sql`, `db/verify_schema.sql` | MySQL 8 schema (UNTESTED_ON_MYSQL) and the checks to run on the VM |
| `config/params.json` | legal parameters and PRODUCT_POLICY parameters, kept apart |
| `src/main/java`, `src/test/java` | Java in-memory store and the benchmark harness; plain-JDK tests |
| `tests/`, `tools/`, `perf/` | Python tests, mutation runner, capacity model, benchmark |
| `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `PROVENANCE.md` | decisions taken instead of asking, remaining gaps, questions for a CA or lawyer, what was copied |
