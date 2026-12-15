# COMPUTE_RESULT_V1 Open Questions

- **OQ-CR-01:** Should `to_openapi_compute_result()` strip or preserve non-null `_scope_blocked_results_null` marker when `app` (`S4`) upgrades `openapi.json` or when `HPOS_FY2526` / `LIABILITY_FY2526` are normalized in `S2`? Marked `OPEN` until `S2`/`S4` integration.
- **OQ-CR-02:** When a taxpayer passes `filing_timeliness == "REVISED"`, should comparison behave like `"ON_TIME"` or also emit an informational CA verification warning about prior section 139(1) regime election lock? Marked `OPEN` (`NEEDS_VERIFICATION` against Finance (No. 2) Act 2024 / Act 2025 text).
- **OQ-CR-03:** Should `workings` cap (`max_workings = 500`) be raised if a future ITR-3 multi-house-property + multi-scrip return generates >500 step trace objects? Parameterized in `compute_result.schema.json` (`x-parameters.max_workings`).
