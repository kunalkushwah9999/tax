# TRADER_FY2526 Decisions

- **DT-01:** Keep `business_net` (F&O `s.43(5)(d)`) and `speculative_net` (intraday `s.43(5)`) strictly unaggregated even when one or both are losses (`ICI 0.1.1 PC-02` & `ADR-012`).
- **DT-02:** Default `RD-TRAD-01` to `ABS_PNL_ONLY` (post-2020 ICAI Guidance Note) and compute `alternative_turnover` / `alternative_audit_required` whenever `option_sale_premium > 0`.
- **DT-03:** Default `cash_receipts_exceed_5pct` to `false` (recognized exchange electronic settlement -> `Rs 10 Cr` `s.44AB` limit) while supporting explicit override to `true` (`Rs 1 Cr`).
