# HPOS_FY2526 Gaps (M3)

## High
- **G-HPOS-01:** All statutory rules are `NEEDS_VERIFICATION` (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`), `ITA_2025` is `UNMAPPED`, and open questions `Q-01..Q-17` require independent CA review (`0/30` golden approved).
- **G-HPOS-02:** `HPOS_FY2526` returns `results: null` and `scope_blocked: {"code": ..., "reasons": [...]}` on `SCOPE_BLOCKED`, requiring envelope projection when exported to `app/api/openapi.json` (`COMPUTE_RESULT_V1`).
- **G-HPOS-04:** Online gaming winnings (`s.115BBJ`), immovable property gifts (`s.56(2)(x)(b)`), and granular gift-exemption classification remain out of scope and rely on caller setting `has_unmodelled_receipts: true` + `unmodelled_category` (`SCOPE_BLOCKED` pointer to separate `OSRC` pack).
- **G-HPOS-05:** `RETURN_INPUT_V1` lacks `other_sources.unmodelled_category` field (contract untouched per R2/Section 8).

## Medium
- **G-HPOS-03:** More than two house properties (`MORE_THAN_TWO_PROPERTIES`), mixed loan purpose (`MIXED_LOAN_PURPOSE`), and unmodelled other-sources receipts (`UNMODELLED_OTHER_SOURCES`) intentionally return `SCOPE_BLOCKED`.
- **G-HPOS-06:** Sequential `sop_rem` aggregate allocation across `2` self-occupied houses assumes caller-friendly order when both repair (`30k`) and acquisition (`200k`) loans coexist; mixed single-property loans block safely (`MIXED_LOAN_PURPOSE`).
