# HPOS_FY2526 Gaps

## High
- **G-HPOS-01:** Rules marked `NEEDS_VERIFICATION` in `rules.json` and open questions `Q-01..Q-13` in `OPEN_QUESTIONS.md` require independent CA statutory review (0 CA reviews completed).
- **G-HPOS-02:** `HPOS_FY2526` returns `results: null` and `scope_blocked: {"code": ..., "reasons": [...]}` on `SCOPE_BLOCKED`, requiring normalization when projected to `app/api/openapi.json` (`COMPUTE_RESULT_V1.to_openapi_compute_result()` handles this).

## Medium
- **G-HPOS-03:** More than two house properties (`MORE_THAN_TWO_PROPERTIES`), mixed loan purpose (`MIXED_LOAN_PURPOSE`), and unmodelled other-sources receipts (`UNMODELLED_OTHER_SOURCES`) intentionally return `SCOPE_BLOCKED` in M1.
