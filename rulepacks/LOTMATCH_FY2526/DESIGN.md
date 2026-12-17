# DESIGN - LOTMATCH_FY2526

## 1. Module Architecture

- `params/FY2025-26.json`: Single source of truth for holding-period months per asset class, matching methods, s.55(2)(ac) grandfathering cutoff dates/formula, ADR-011 reading `RD-LM-01`, and `product_policy` limits.
- `reference_model.py`: Pure standard-library implementation (`Decimal` precision 60, `calendar`, `datetime`, `json`, `re`). Performs zero I/O inside `compute`/`run` except loading `params/FY2025-26.json` when `params` is not injected.
  - `parse_strict_json`: rejects BOM, bad UTF-8, floats, `NaN`/`Infinity`, duplicate JSON keys, oversized payloads, and deep/cyclic trees.
  - `_validate_and_normalize`: closed-key schema validation, strict ASCII money/rate/quantity parsing, and parameter-driven scope gates.
  - `_run_matching`: chronological FIFO or validated `SPECIFIC_ID` lot matching with zero mid-way unit-cost rounding.
  - `from_return_input` / `to_ici_part`: pure Section 8 contract adapters.

## 2. Data Flow & Decimal / Rounding Order

1. Input quantities (`0..3` decimals) and unit rates (`2..8` decimals) are parsed as exact `Decimal` instances inside `decimal.localcontext(prec=60)`.
2. For each matched slice `take`:
   - `effective_unit_cost` is computed at full input precision (`max(unit_cost, min(fmv_2018_01_31, sale_price))` when s.55(2)(ac) applies).
   - `acq_cost_raw = take * effective_unit_cost`
   - `buy_exp_raw = (lot_expenses * take) / lot_qty`
   - `total_cost_raw = acq_cost_raw + buy_exp_raw`
   - `proceeds_raw = take * sale_price`
   - `sell_exp_raw = (sale_expenses * take) / sale_qty`
3. Only at output materialization are rupee amounts quantized to 2 decimals using `PP_ROUNDING_MODE` (`ROUND_HALF_UP`).
4. Summary totals sum the emitted 2-decimal pair rupee amounts so downstream `CG_FY2526` sees exact reconciled totals across matched pairs.

## 3. Ten+ Silent Failure Modes & How Tests Catch Each

| # | Silent Failure Mode | How Caught in `test_pack.py` |
|---|---|---|
| 1 | Mid-way rounding of split unit cost (`33.3333`) or fractional expenses (`10.00 / 3`) | Scenario `LM-09`, `LM-12` + `Fraction` oracle comparison across 250 generated inputs |
| 2 | Off-by-one at 12-month / 24-month boundary (`sell_date == buy_date + 12m` wrongly marked `LONG`) | Boundary scenarios `LM-04` (`12m` SHORT), `LM-05` (`12m+1d` LONG), `LM-06` (unlisted 24m vs 24m+1d) |
| 3 | Leap-day / 366-day leap-year drift (`2024-02-29` -> `2025-02-28`, `2024-02-15` -> `2025-02-15`) | Scenarios `LM-07`, `LM-08`, plus ADR-011 `RD-LM-01` test and mutant `M08` |
| 4 | Borrowing future purchase lots to cover an earlier sale (`holding_days < 0`) | Scenario `LM-14` (`SELL_EXCEEDS_HOLDING` chronological check) + mutant `M04` |
| 5 | Unsorted JSON input order changing FIFO matching | Property test shuffling distinct-date lots and sales (`>= 200` seeded cases) |
| 6 | Same-day buy and sell rejected or matched ahead of older lots or missing intraday warning | Scenarios `LM-10`, `LM-11` (`holding_days == 0`, `SAME_DAY_BUY_SELL_CHECK`) |
| 7 | Section 55(2)(ac) ordering bug (e.g. `min(actual, max(fmv, sale))` or applying to unlisted/SHORT) | All 6 strict permutations + ties in scenarios `LM-16..LM-21` + unlisted rejection `I09` |
| 8 | Silently computing bonus/split corporate actions or ignoring `corporate_actions` | Scenario `LM-15` + invalid/blocked test `CORPORATE_ACTION_NOT_MODELLED` |
| 9 | Fractional 3-decimal unit quantity (`0.001`, `12.345`) truncation or float drift | Scenario `LM-12` + `Fraction` oracle + conservation property (`>= 200` runs) |
| 10 | Hostile formatting (`-0.00`, `1e3`, ` 1.00`, `1.00\n`, duplicate JSON keys, Unicode digits, bool-as-int) | Hostile input matrix test suite (`>= 20` vectors) + invalid examples `I01..I12` |
| 11 | `SPECIFIC_ID` double-allocating a lot across two sales or under-allocating sale quantity | Scenario `LM-13` + invalid/blocked `ALLOCATION_MISMATCH` / `SELL_EXCEEDS_HOLDING` |
| 12 | Missing parameter falling back silently to hardcoded default | Missing-parameter deletion test deleting every legal/policy key one by one |
