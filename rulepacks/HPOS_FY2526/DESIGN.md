# HPOS_FY2526 Design (M3)

- Parameterized rules live strictly in `rules.json` (27 operational and legal parameters, loaded via `load_params()` with `parse_float=Decimal`); missing parameters fail closed with `MISSING_PARAMETER`.
- Arithmetic runs inside `decimal.localcontext()` (never mutating global process `Decimal` context) with `ROUND_HALF_UP` to `CENT = Decimal("0.01")` and zero `-0.00`.
- Two `SELF_OCCUPIED` properties share an aggregate s.24(b) `sop_interest_cap_enhanced` (`200000.00`) ceiling sequentially (`cap = min(cap_ind, sop_rem)`), emitting `SOP_AGGREGATE_INTEREST_CAPPED` when aggregate truncation binds.
- Canonical regexes use ASCII `[0-9]` and `\Z` with `fullmatch` and `max_money_chars` (`18`) preventing trailing newlines, leading zeros, Unicode digits, and oversized string DoS.
- `reference_model.py` provides strict JSON parsing (`parse_strict_json`), `run`, `run_json`, and Section 8 adapters `from_return_input` and `to_ici_part`.
- Ten silent failure modes prevented and tested: trailing `\n` (`F-HPOS-01`), Unicode/leading-zero money & share (`F-HPOS-02`), duplicate JSON keys & floats/`NaN` (`F-HPOS-03`), 2-SOP exceeding `2,00,000` (`F-HPOS-04`), global Decimal context mutation (`F-HPOS-05`), missing parameter `KeyError` (`F-HPOS-08`), fragment reading-level overclaim (`F-HPOS-07`), pre-construction > 5th year (`V-HPOS-080`), unrealised rent conditions false (`V-HPOS-083`), and co-owner paisa rounding (`V-HPOS-081`).
