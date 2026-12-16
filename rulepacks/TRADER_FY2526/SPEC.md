# TRADER_FY2526 Specification

## Scope
`TRADER_FY2526` (`version = 0.1.0`, `status = DRAFT_UNAPPROVED`) computes `FY2025-26` (`AY2026-27`, `ITA_1961`) trading profit/loss, ICAI Guidance Note turnover, and informational `s.44AB` tax audit applicability for `INDIVIDUAL` taxpayers.

## Statutory Rules Modelled
1. **Non-speculative derivatives (`s.43(5)(d)`):** Eligible index/stock F&O (`FUTURES` and `OPTIONS`) trades feed `business_profession.net` (signed money).
2. **Speculative intraday equity (`s.43(5)`):** Intraday equity trades feed `business_profession.speculative_net` (signed money) and are NEVER aggregated into `business_profession.net` (`ICI 0.1.1 PC-02`, ADR-012).
3. **ICAI Turnover Formula:** `sum(abs(pnl))` across futures, intraday equity, and options (plus option sale premiums under `RD-TRAD-01 = ABS_PNL_PLUS_SALE_PREMIUM`).
4. **s.44AB Audit Threshold:** `Rs 10,000,000.00` standard (`cash_receipts_exceed_5pct = true`) or `Rs 100,000,000.00` digital (`cash_receipts_exceed_5pct = false`). Strictly `total_turnover > limit` triggers `tax_audit_44ab_required = true`.

## Open Readings (`NEEDS_VERIFICATION`)
- `RD-TRAD-01`: `ABS_PNL_ONLY` (default post-2020 ICAI Guidance Note) vs `ABS_PNL_PLUS_SALE_PREMIUM` (legacy pre-2020 options reading).
- `RD-TRAD-02`: `TURNOVER_RATIO` (default proportional split of `common_overhead`) vs `EQUAL_SPLIT` (50/50 split when both F&O and intraday equity have turnover).
