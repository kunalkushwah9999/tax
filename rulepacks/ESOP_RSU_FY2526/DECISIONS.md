# ESOP_RSU_FY2526 - DECISIONS

- **`D-ESOP-01` (Prior-year allotments allowed in `allotments[]`):** Enables computing capital gains on RSUs/ESOPs exercised in earlier financial years (e.g. FY2021-22) and sold in FY2025-26 without inflating FY2025-26 salary perquisite (`perquisite_taxable` includes ONLY exercises inside `FY2025-26`).
- **`D-ESOP-02` (No mid-way per-share rounding):** `(sale_price - cost_per_share) * shares_sold` is evaluated cleanly as exact `Decimal` fractions, rounded once (`P_MONEY_ROUNDING`) to 2dp INR per sale row.
- **`D-ESOP-03` (Foreign shares treated as unlisted u/s 2(42A)):** Even US-listed tech stocks (NASDAQ/NYSE RSUs) require `> 24` months (`L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN`) and classify into `STCG_NORMAL` / `LTCG_112_NO_INDEX` (never `111A`/`112A`), because they are not listed on an Indian recognized stock exchange.
- **`D-ESOP-04` (`s.112A` exemption aggregate note):** By default (`apply_112a_exemption=True`), applies Rs 1,25,000 cap on `LTCG_112A` and emits advisory note when > 0 so upstream orchestrators aggregating multiple packs know to set `apply_112a_exemption=False` before combining with `CG_FY2526`.
