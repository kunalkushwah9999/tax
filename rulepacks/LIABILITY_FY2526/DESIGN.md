# LIABILITY_FY2526 - DESIGN (M3)

- Parameterized rules in `rules.json` loaded via `_get_param(params_map, name)` with fail-closed `MISSING_PARAMETER` on missing keys and optional runtime `params=` / `readings=` overrides (`LF-01`).
- Exact `fractions.Fraction` surcharge and boundary marginal relief evaluator (`_compute_surcharge_exact`) mirroring `SURCHARGE_FY2526` with post-rounding monotonicity guard, paired with optional `surcharge_result` JSON envelope consumption without cross-pack code imports.
- Preserves exact M1 `Decimal` / `ROUND_HALF_UP` / `s.288A` / `s.288B` tax outputs across all existing M1 cases while quantizing `12.5%`, `15%`, `25%`, `37%`, and `4%` cess cleanly at each statutory line (`LF-13`).
- Strict `run_json` deserialization (`LF-02`, `LF-03`) rejects duplicate object keys, bare JSON float tokens, `NaN`/`Infinity`, oversized byte payloads, and excessive JSON nesting before validation.
