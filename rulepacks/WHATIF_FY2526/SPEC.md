# WHATIF_FY2526 Specification

## Scope
`WHATIF_FY2526` (`version = 0.1.0`, `status = DRAFT_UNAPPROVED`) is a pure `FY2025-26` (`AY2026-27`, `ITA_1961`) counterfactual scenario engine computing signed tax deltas against an injected `compute(input_doc)` callable (or precomputed snapshots for JSON-only calls).

## Invariants
1. **No hardcoded tax slabs:** Delegates tax calculation strictly to injected `compute` (or precomputed snapshots).
2. **Input immutability:** `base_input` is deep-copied before every mutation and every `compute` call.
3. **Bounded fan-out:** `L_MAX_SCENARIOS = 10` (`TOO_MANY_SCENARIOS` fails closed when exceeded).
4. **R8 Belated-Filer Guard:** When `filing_timeliness` is `BELATED` or `UNKNOWN` (or `REVISED` under default `RD-WHAT-02`), regime-switch recommendations and `"saves Rs X"` text are suppressed with `BELATED_REGIME_SWITCH_NOTICE`.
5. **Advisory label:** Every calculated output carries `advisory_label = "DRAFT - not reviewed by a CA"` and all `claims.* = false`.
