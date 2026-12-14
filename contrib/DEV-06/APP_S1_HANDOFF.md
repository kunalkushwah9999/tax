# DEV-06 APP S1 handoff

Status: DRAFT_UNAPPROVED. Written so that another account can continue if this one stops. Slice S1 is complete and delivered as `DEV-06_APP_S1_r1.zip`; slices S2 to S6 are not started.

## Exact current state

- Delivered in the zip: `app/DESIGN.md` (two pages), `app/api/openapi.json` (52 operations), `app/api/permissions.json` (48 permissions by 6 roles), `app/db/schema_mysql8.sql` (16 tables), `app/docs/*` (conventions, capacity model, ADR-013, ops contract), `app/config/params.json`, a Java in-memory store with plain-JDK tests, a benchmark harness, Python tests, a mutation runner, a manifest tool and a zip checker.
- Run everything from the repo root after unzipping: `python3 -I app/tests/run_all.py` (the manifest test needs the manifest, which is in the zip). Mutation check: `python3 -I app/tools/mutations_s1.py --group spec|bench|java`. Zip check: `python3 -I app/tools/check_zip.py <zip>`.
- Environment facts: the sandbox had one logical CPU (x86), Python 3.12, OpenJDK 21 whose `javac` launcher and `--release` data are absent; Java compiles through `app/tools/JavaBuild.java` (module jdk.compiler, `-source 17 -target 17`). No MySQL server, no network.
- Not done and not claimed: no HTTP server exists, no MySQL ran the schema, no load ran on the target VM, no file was copied from `taxdesk/` (PROVENANCE says so).

## NEEDS_FOUNDER_INPUT (none of them blocked S1)

1. The repo at commit 21635dd could not be read from this sandbox (a stale 2026-11-04 snapshot with an older layout was all that loaded). Please make `README.md`, `HANDOFF.md`, `team/ADR-011_*`, `team/ADR-012_*`, `rulepacks/README.md`, `rulepacks/_contracts/ICI_0_1/SPEC.md` (plus `examples/`) and the taxdesk text describing defects F-1 and F-2 readable, or paste them. Until then `IciDocument` and the inner envelope fields stay opaque and F-1/F-2 are unlocated (GAPS G-01).
2. On the VM: `mysql < app/db/schema_mysql8.sql` then `mysql < app/db/verify_schema.sql` and send the output (checks 1 to 4 must be empty). The schema has never run on MySQL (GAPS G-02).
3. Lawyer or CA answers to OPEN_QUESTIONS Q1 to Q5 (defaults are in force meanwhile).

## Next three steps

1. S2 skeleton: read the repo files above first; locate F-1 and F-2; copy only what is needed from `taxdesk/startup_app` into `app/` with a PROVENANCE row each; build `/health`, `/api/v1/compute` behind `EngineAdapter` with a stub engine, the strict JSON parser (duplicate keys, depth, numbers, size, slow body), tenant-bound tokens, audit chain, security headers, structured logs, graceful shutdown. Generate its authorisation table from `permissions.json`.
2. S3: turn the permission matrix and the tenancy rules in API_CONVENTIONS section 3 into REST attacks (IDOR, mass assignment, injection, oversize and slow bodies, rate limits, CORS, error leakage, idempotency replay); reuse the Java store tests as the oracle for store behaviour.
3. S4 then DEV-09: sandbox smoke load with fair FIFO admission (ADR-013), then the real run on the Oracle VM; replace every ASSUMPTION in `CAPACITY_MODEL.md` that the run can replace.
