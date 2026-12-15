# HPOS_FY2526 Design

- Parameterized rules live strictly in `rules.json` (loaded once via `load_params()` with `parse_float=Decimal`).
- Arithmetic uses exact `fractions.Fraction` / `Decimal` with `ROUND_HALF_UP` at paisa precision (`CENT = Decimal("0.01")`) and zero `-0.00` outputs.
- `reference_model.py` provides the standard pack wrapper (`run`, `run_json`, `compute`) delegating cleanly to `reference_impl.py` so existing 95 unit tests and 42 mutation checks remain unchanged.
- Output `house_property.net` and `other_sources` map cleanly into `ICI_0_1` (`heads.house_property.net`, `heads.other_sources.{normal_rate, special}`).
