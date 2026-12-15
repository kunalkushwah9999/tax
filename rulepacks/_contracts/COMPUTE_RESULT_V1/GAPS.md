# COMPUTE_RESULT_V1 Gaps

## High
- **G-CR-01:** `HPOS_FY2526` and `LIABILITY_FY2526` currently emit `results: null` and `scope_blocked: {...}` (dict) when blocked, whereas `SETOFF_FY2526` and `DEDVIA_FY2526` emit `scope_blocked: [...]` (list), and `app/api/openapi.json` requires `Envelope.results` to be an `object`. `to_openapi_compute_result()` bridges this via explicit marker `{"_scope_blocked_results_null": true}` until `S2`/`S4` alignment.

## Medium
- **G-CR-02:** `COMPUTE_RESULT_V1` enforces regime settlement identity (`total_tax - taxes_paid == net_tax_payable - refund_due`) and DUAL comparison difference (`abs(NEW - OLD)`), while per-head / slab tax recomputation remains inside the upstream packs (`HPOS`, `SETOFF`, `DEDVIA`, `LIABILITY`) until `S3` orchestrator wiring.
- **G-CR-03:** JSON Schema draft 2020-12 file (`compute_result.schema.json`) is stored alongside `reference_model.py`, while runtime Python stdlib validation is enforced in `reference_model.py` (`jsonschema` external package is not used per stdlib-only rule).

## Low
- **G-CR-04:** Live cross-pack test (`test_live_repo_dedvia_and_setoff_outputs`) exercises real `DEDVIA_FY2526` and `SETOFF_FY2526` outputs directly; `HPOS_FY2526` and `LIABILITY_FY2526` live wiring is deferred to `S2` once both packs are promoted from scratch into `rulepacks/`.
