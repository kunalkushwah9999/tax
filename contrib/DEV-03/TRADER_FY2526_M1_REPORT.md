# DEV-03 REPORT: TRADER_FY2526 (M1)

- **Pack ID:** `TRADER_FY2526` (`version = 0.1.0`, `status = DRAFT_UNAPPROVED`)
- **Author:** DEV-03 (branched from `origin/main` `59a3b08` on `dev-03/work`)
- **Milestone:** M1 -- F&O (`s.43(5)(d)`) & Intraday Equity (`s.43(5)`) P&L, ICAI turnover, and `s.44AB` audit flag (`FY2025-26` / `AY2026-27`, `INDIVIDUAL`).
- **Archive:** `DEV-03_TRADER_FY2526_M1_r1.zip` (all `claims` flags strictly `false`).

## Scope Implemented
- **Strict Classification Separation (`ICI 0.1.1 PC-02` / `ADR-012`):** F&O (`FUTURES`, `OPTIONS`) feeds signed `business_profession.net`, while intraday equity feeds signed `business_profession.speculative_net` without cross-bucket aggregation.
- **ICAI Guidance Note Turnover (`s.44AB`):** Computes `sum(abs(pnl))` across futures, intraday equity, and options.
- **Open Readings (`NEEDS_VERIFICATION`):**
  - `RD-TRAD-01`: `ABS_PNL_ONLY` (post-2020 ICAI GN default) vs `ABS_PNL_PLUS_SALE_PREMIUM` (legacy pre-2020 option sale premium inclusion); emits `ORDER_DEPENDENT` + `alternative_turnover` + `alternative_audit_required`.
  - `RD-TRAD-02`: `TURNOVER_RATIO` (residual-safe proportional overhead split) vs `EQUAL_SPLIT` (`50/50`); emits `ORDER_DEPENDENT` + `alternative_total`.
- **s.44AB Audit Threshold Flag:** `Rs 1 Cr` (`cash_receipts_exceed_5pct = true`) or `Rs 10 Cr` (`false`), triggering `tax_audit_44ab_required` strictly on `total_turnover > limit`, plus `POTENTIAL_44AB_E_TRIGGER` note when `prior_44ad_opt_out = true`.
