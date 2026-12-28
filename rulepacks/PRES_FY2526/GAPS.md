# PRES_FY2526 - GAPS

- **G-PRES-01 (H) [ICI 0.1 vs 0.1.1 Representation Gap]:** Frozen `ICI 0.1` (`ici.schema.json`) carries only `heads.business_profession: {net, speculative_net}` and CANNOT express whether the business income is presumptive (`44AD`/`44ADA`/`44AE`) or record turnover/digital split (`PC-01`, `PC-09`). `ICI 0.1.1` partially resolves scheme tagging via `heads.business_profession.flags` (`PRESUMPTIVE_44AD/44ADA/44AE`), while `turnover`/`receipts` breakdown still lives only in pack `results`/`workings`.
- **G-PRES-02 (H):** Bare `Income-tax Act, 1961` Act text PDF not directly verified (`OFFICIAL_SUMMARY_READ` & `SECONDARY_SOURCE`; `RD-PRES-01` & `RD-PRES-02` at `NEEDS_VERIFICATION`).
- **G-PRES-03 (M):** `s.44AD(4)` 5-year lock-out history tracking, `HUF`/`Firm` taxpayers, and simultaneous multi-scheme (`44AD` + `44AE`) or books+presumptive aggregation (`PC-01`) remain outside M1 (`PRESUMPTIVE_EXIT_NOT_MODELLED` / `UNSUPPORTED_TAXPAYER_TYPE`).
- **G-PRES-04 (L):** `RETURN_INPUT_V1` v1.0 carries boolean `screening.business_income` without scheme, digital/cash split, or goods carriages schedule (`UPSTREAM_PRESUMPTIVE_INPUT_MISSING`).
