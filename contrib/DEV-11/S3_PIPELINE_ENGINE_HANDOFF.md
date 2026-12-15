# S3 Handoff - ASSEMBLER_FY2526 & Engine Orchestrator (`DEV-11`)

## Entrypoints for Downstream HTTP API (`S4/S5`) & UI (`S6`)

1. **`integration/engine/orchestrator.py`:**
   - `orch = Orchestrator(repo_root)` verifies `PACK_MANIFEST_V1` + directory `MANIFEST.sha256` files at startup (fail-closed on tamper/claim flips) and pins `orch.bundle_sha256`.
   - `orch.compute(payload, openapi=True|False, run_id=..., include_workings=...)` accepts either closed `RETURN_INPUT_V1` / `{return_input, chapter_via?, as_of?}` or OpenAPI `{ici, ...}` and returns `COMPUTE_RESULT_V1` (or OpenAPI `ComputeResult` when `openapi=True`).
2. **`integration/engine/worker.py`:**
   - `EngineWorkerClient(repo_root)` spawns `python -I -B integration/engine/worker.py` over stdin/stdout binary frames (`ENGINE_PROTOCOL_V1`), supports `ping()`, `compute()`, auto-recycles at `max_calls_per_worker`, and fails closed on oversize/tamper/mismatch.
3. **`integration/engine/golden_runner.py`:**
   - `evaluate_corpus(repo_root)` exercises all `30` golden cases and `12` ITR-form reviewer cases while keeping `approved_golden_cases = 0`, `approved_itr_cases = 0`, and all `claims = false`.

## Known Open Items Carried Forward

- `Q11-001`: No JDK on host — Python `python -I -B` HTTP backend + SQLite/JSON persistence for `S4/S5` will run live alongside static checks on pre-existing Java contract files (`app/src/...`).
- `GAPS.md` in `rulepacks/ASSEMBLER_FY2526/GAPS.md`: M1 scope exclusions (`> 50L`, RNOR, CG, Business, VDA, foreign income) remain `SCOPE_BLOCKED`.
- `OPEN_QUESTIONS.md`: `RD-01..RD-05`, `G30` provisional policy, and `ITA_2025` mappings remain `NEEDS_CA_REVIEW`.

## Next Milestone

Build `S4`/`S5`: stdlib Python HTTP API server + SQLite persistence matching `app/api/openapi.json` & `app/docs/API_CONVENTIONS.md`, backed by `EngineWorkerClient` (`ENGINE_PROTOCOL_V1`), full strict JSON/RBAC/tenancy/idempotency/audit-hash-chain tests, REST attack tests, and mutation suite.
