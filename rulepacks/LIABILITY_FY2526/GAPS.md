# LIABILITY_FY2526 Gaps

## High
- **G-LIAB-01:** Only `R-LIAB-04` (`s.288A` rounding) is marked `VERIFIED_FROM_PRIMARY`; all other tax rate, rebate, marginal relief, cess, and scope rules remain `NEEDS_VERIFICATION` pending independent CA review (`OPEN_QUESTIONS.md`).
- **G-LIAB-02:** `LIABILITY_FY2526` emits `results: null` and dict `scope_blocked` when blocked (`SCOPE_BLOCKED`); `COMPUTE_RESULT_V1.to_openapi_compute_result()` normalizes this at the API boundary.

## Medium
- **G-LIAB-03:** M1 blocks non-zero special-rate capital gains / winnings (`SPECIAL_RATE_INCOME_NOT_IN_M1`), surcharge above `5000000.00` (`SURCHARGE_RANGE_NOT_IN_M1`), agricultural rate integration, and RNOR/NON_RESIDENT profiles until M2 packs land.
- **G-LIAB-04:** Belated filer `R16` UI suppression of `regime_comparison` text is enforced by upstream `COMPUTE_RESULT_V1` / `ASSEMBLER` (`LIABILITY` computes `regime_comparison` whenever invoked as `DUAL`).
