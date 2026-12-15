# DEV-11 S1.4 Handoff: `PACK_MANIFEST_V1`

- **Delivered:** `rulepacks/_contracts/PACK_MANIFEST_V1/` (`43` files + `MANIFEST.sha256`), `HASH_CONTEXT_RE` fix in `integration/scan_repo.py` (`integration/MANIFEST.sha256` updated), `contrib/DEV-11/S1_4_PACK_MANIFEST_REPORT.md`, `contrib/DEV-11/S1_4_PACK_MANIFEST_HANDOFF.md`.
- **Verification Summary:**
  - `PACK_MANIFEST_V1`: `7` tests `OK` (`12` valid, `18` invalid, `12` scenarios, isolated tamper/unpinned-file/`pack.json` claim-drift traps, `30` seeded ADR-012 swap trials, live binding verification against `ICI_0_1`, `RETURN_INPUT_V1`, `COMPUTE_RESULT_V1`, `ICI_0_1_1`, `SETOFF_FY2526`, and `DEDVIA_FY2526`), `26/26` mutants killed, `43` files verified in `MANIFEST.sha256`.
  - `integration`: `20/20` tests OK, `30/30` mutants killed, `9/9` manifest OK, `scan_repo.py` `CLEAN (0 findings)`.
  - Regressions (`RETURN_INPUT_V1` 6/6, `COMPUTE_RESULT_V1` 7/7, `ICI_0_1_1` 8/8, `ICI_0_1` 51/51, `DEDVIA` 211/211, `SETOFF` 164/164) pass; `taxdesk/` seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` unchanged.
- **Next Milestone (`S1.5`):** Build `rulepacks/_contracts/ENGINE_PROTOCOL_V1/` (stdin/stdout length/NDJSON pipe framing contract for the Java<->Python `EngineAdapter` sidecar specified in `app/docs/ADR-013_engine-hosting.md` and `app/perf/engine_bench/worker.py`).
