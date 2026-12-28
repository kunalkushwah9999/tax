# WHATIF_FY2526 Decisions

- **DW-01:** Never embed statutory slab rates in `WHATIF_FY2526`; always delegate to `compute()` or `precomputed` results.
- **DW-02:** Suppress `"saves"` / regime-opt-out comparisons unconditionally when `filing_timeliness == "BELATED"` (`s.115BAC(6)` / `R8`), even if `compute()` emits both regimes.
- **DW-03:** Deep-copy `base_input` before mutating and again before invoking `compute()` so buggy or mutating engines cannot corrupt caller state.
