# ESOP_RSU_FY2526 - DESIGN

- Pure Python stdlib (`decimal.Decimal`, `datetime.date`, `calendar`), exact unrounded per-share multiplication before single final `ROUND_HALF_UP` to paise (`0.01`).
- Prior-year allotments (`exercise_date < 2025-04-01`) contribute `0.00` to FY2025-26 `perquisite_taxable` while providing cost basis and holding start date for FY2025-26 sales.
- Intra-pack s.70 set-off reuses deterministic descending tax-rate absorption (`STCG_NORMAL -> STCG_111A -> LTCG_112_NO_INDEX -> LTCG_112A` for STCL; `LTCG_112_NO_INDEX -> LTCG_112A` for LTCL).
- `RD-ESOP-01` (`CALENDAR_MONTHS` vs `EXACT_DAYS_365_730`) and `RD-ESOP-02` (underwater `s.49(2AA)` cost basis) trigger `ORDER_DEPENDENT` + `alternative_total` automatically whenever counterfactual outcomes differ.
