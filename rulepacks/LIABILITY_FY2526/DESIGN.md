# LIABILITY_FY2526 Design

- All legal rates, slab rows, rebate thresholds, rounding steps, and span year bounds (`span_modulo`, `span_start_min`, `span_start_max`) live exclusively in `rules.json` (read once via `json.load(..., parse_float=Decimal)`).
- Sibling `ici_check.py` is loaded via `importlib.util.spec_from_file_location` (respecting existing `sys.modules["ici_check"]` identity for `PackInputError`), leaving zero non-stdlib top-level imports.
- `reference_model.py` exposes `compute`, `run`, and `run_json` cleanly over `reference_impl.py`.
- Proven equivalent to frozen `rulepacks/_contracts/ICI_0_1/reference_model.py` across valid and invalid `ICI 0.1` documents via automated parity test.
