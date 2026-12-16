# TRADER_FY2526 Gaps

- **G-TRAD-01:** `ICI 0.1` has no dedicated fields for ICAI F&O/intraday turnover or `s.44AB` tax audit status; these remain in `TRADER_FY2526` `results` alongside `itr_form_hint`.
- **G-TRAD-02:** `RETURN_INPUT_V1` does not include broker trade P&L ledgers, option sale premiums, or brokerage/common overhead splits (`UPSTREAM_TRADER_INPUT_MISSING` unless `trader_context` supplied).
- **G-TRAD-03:** Cross-head / brought-forward loss set-off (`s.70`/`s.71`/`s.73`) is excluded and delegated strictly to `SETOFF_FY2526`.
- **G-TRAD-04:** Delivery STCG/LTCG equity investing and VDA/crypto trading are out of scope for `TRADER_FY2526`.
