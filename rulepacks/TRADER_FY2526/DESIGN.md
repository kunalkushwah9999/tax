# TRADER_FY2526 Design

- **Pure stdlib Decimal/Fraction arithmetic:** All trade P&Ls, expenses, turnover sums, and overhead ratios use `Decimal` and exact `Fraction` with `ROUND_HALF_UP` to 2 decimal places (`0.01`).
- **Residual-safe overhead split:** When allocating `common_overhead` between F&O and intraday equity, F&O receives `_round_half_up_frac(overhead * ratio)` and intraday receives `overhead - fno_common`, guaranteeing zero paisa gain/loss across buckets.
- **No `-0.00` output:** Zero values canonicalize strictly to `"0.00"`.
- **Fail closed:** Rejects bare floats, `NaN`/`Infinity`, duplicate JSON keys, `-0.00`, unknown fields, duplicate trade IDs, and `option_sale_premium` attached to `FUTURES`.
