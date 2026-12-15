# OPEN QUESTIONS - LOTMATCH_FY2526

Status of all items: **OPEN** (no CA has reviewed or answered; nothing here is approved).

## OQ-LM-01 (`RD-LM-01`) - Leap-Year Holding Period Boundary: Calendar Months vs 365/730 Days

**Question for the CA.** Under s.2(42A) of the Income-tax Act, 1961, a listed equity share is a short-term capital asset if held for "not more than twelve months immediately preceding the date of its transfer" (24 months for unlisted shares). Suppose a taxpayer buys listed shares on **2024-02-15** and sells 100 shares at Rs 200.00 each (proceeds Rs 20,000.00; cost Rs 10,000.00) on **2025-02-15**. Because 2024 is a leap year, the holding is **366 days** (> 365 days), yet **exactly 12 calendar months** (not > 12 calendar months).

- Default reading `CALENDAR_MONTHS`: `cutoff = 2025-02-15`, `sell_date > cutoff` is `false` -> `SHORT` (`short_term.proceeds = Rs 20,000.00`, `long_term.proceeds = Rs 0.00`).
- Alternative reading `EXACT_DAYS_365_730`: `holding_days = 366 > 365` -> `LONG` (`short_term.proceeds = Rs 0.00`, `long_term.proceeds = Rs 20,000.00`).

| Output metric (Vector `LM-08`) | Default (`CALENDAR_MONTHS`) | Alternative (`EXACT_DAYS_365_730`) |
|---|---|---|
| `summary.short_term.proceeds` | **Rs 20,000.00** | **Rs 0.00** |
| `summary.long_term.proceeds` | **Rs 0.00** | **Rs 20,000.00** |

**What pack does today:** Applies `CALENDAR_MONTHS` per statute wording ("months"), emits warning `ORDER_DEPENDENT`, sets `workings.order_dependent = true`, and records both totals in `workings.alternative_total`. Flip `params/FY2025-26.json` `reading.RD-LM-01.default` to reverse.

---

## OQ-LM-02 - Section 55(2)(ac) FMV Comparison When Purchase Expenses Exist (Buy-side Brokerage)

**Question for the CA.** Under s.55(2)(ac), for pre-31-Jan-2018 listed equity, `cost of acquisition = max(actual_cost, min(FMV_2018_01_31, full_value_of_consideration))`. Does purchase-side brokerage (`lot.expenses`) sit *inside* `actual_cost` before the `max(..., min(...))` comparison, or is `lot.expenses` added *after* computing the grandfathered unit cost?
- **Current choice (`D-03` / code):** `lot.unit_cost` (purchase price) is compared with `fmv_2018_01_31` and `sale.price`, and proportional `lot.expenses` is added afterwards into total `cost`.
- **Difference if reversed:** On a lot bought at `50.00`/share with `5.00`/share brokerage (`55.00` total) and FMV `52.00`, sale `100.00`: current gives `52.00 + 5.00 = 57.00`/share; alternative gives `max(55.00, 52.00) = 55.00`/share (Rs 2.00/share difference). Confirm with CA.

---

## OQ-LM-03 - Same-Day Multiple Purchase Lots Ordering

**Question for the CA.** When two purchase lots occur on the **same calendar date** (`lot_A.date == lot_B.date`) without intraday trade timestamps, in what order should FIFO consume them?
- **Current choice:** Preserves caller input order `(lot.date, lot_input_index)` (assuming contract-note chronological sequence).
- **CA check:** Should UI require intraday timestamps/trade numbers when multiple purchases occur on the same date in one ISIN?

---

## OQ-LM-04 - Residual Paisa Allocation on Uneven Fractional Expense Splits

**Question for the CA.** When a single contract note's expense (e.g. Rs `10.00` on `3` shares) splits across 3 separate sales (`1` share each), `ROUND_HALF_UP` per pair yields `3.33 + 3.33 + 3.33 = 9.99` (1 paisa unallocated vs `10.00`). Should the final consuming pair absorb the residual 1 paisa, or should each pair round independently per `PP_ROUNDING_MODE`? Currently each pair rounds independently (`3.33`).
