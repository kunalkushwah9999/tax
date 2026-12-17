# WHATIF_FY2526 Gaps

- **G-WHAT-01:** Multi-year carry-forward counterfactuals (`FY+1`..`FY+8` loss utilization) are out of scope in M1.
- **G-WHAT-02:** Automatic scenario synthesis (grid search over deductions) is deferred; callers provide explicit bounded scenario patches (`<= L_MAX_SCENARIOS`).
- **G-WHAT-03:** `COMPUTE_RESULT_V1` envelope emission is not hardcoded in `WHATIF_FY2526`; counterfactual rows live in `results.scenarios`.
