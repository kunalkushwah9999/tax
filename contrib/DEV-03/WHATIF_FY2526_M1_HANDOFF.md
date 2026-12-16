# DEV-03 HANDOFF: WHATIF_FY2526 (M1)

1. **Compute Injection Contract:** Call `run(doc, compute=engine_fn)` where `engine_fn(input_doc)` is pure and returns either a `COMPUTE_RESULT_V1` envelope (`by_regime`) or `{status, results: {net_tax_payable, ...}}`. Strict JSON-only callers may supply `precomputed.{base, by_scenario}` without a Python callable.
2. **R8 Enforcement Notice:** Under `BELATED` or `UNKNOWN` filing timeliness, regime-switch counterfactuals are intentionally suppressed (`SUPPRESSED_REGIME_SWITCH`) and advisory wording avoids `"saves Rs X"` recommendations per `s.115BAC(6)` / `R8`.
3. **Standalone Archive Compatibility:** `test_assembler_integration.py` uses `@unittest.skipUnless` when `ASSEMBLER_FY2526` is outside a standalone archive directory so unzipped pack runs succeed with zero external dependencies.
4. **Open Readings Requiring CA Sign-off:** `RD-WHAT-01` (net vs gross comparison metric) and `RD-WHAT-02` (`REVISED` return regime switch when original was timely) are tagged `NEEDS_VERIFICATION`.
