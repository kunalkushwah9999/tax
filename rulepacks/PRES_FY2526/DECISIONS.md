# PRES_FY2526 - DECISIONS

- **D-PRES-01:** Exact rational `Fraction` arithmetic up to final floor/rounding step (`RD-PRES-01`), avoiding intermediate rounding drift on mixed cash+digital receipts.
- **D-PRES-02:** `declared_profit` below statutory presumptive floor returns `SCOPE_BLOCKED` (`PRESUMPTIVE_EXIT_NOT_MODELLED`) under `s.44AD(4)`/`44AD(5)`/`44ADA(4)`/`44AE(7)` instead of guessing audit/books consequences.
- **D-PRES-03:** `speculative_net` is always `"0.00"` (`PRES` computes non-speculative `44AD/44ADA/44AE` only); `to_ici_part` supports both `ICI 0.1` (without `flags` -> `G-PRES-01`) and `ICI 0.1.1` (setting `PRESUMPTIVE_44AD` / `PRESUMPTIVE_44ADA` / `PRESUMPTIVE_44AE` flag).
- **D-PRES-04:** Presumptive `44AD(1)` cash receipts fraction `<= 5%` is checked strictly on total `(digital_receipts + cash_receipts)`. Zero total receipts (`0.00 + 0.00`) uses standard limit with zero turnover and `0.00` income.
