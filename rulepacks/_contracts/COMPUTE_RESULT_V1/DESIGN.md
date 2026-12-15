# COMPUTE_RESULT_V1 Design

## 1. Boundary Alignment

`COMPUTE_RESULT_V1` bridges two real contracts observed in the repository:
1. **Upstream rule-pack envelopes** (`DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526`, `LIABILITY_FY2526`), each returning the 7 keys `pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`.
   - Note observed variance across packs:
     - `workings` is a `dict` in `DEDVIA_FY2526` and `SETOFF_FY2526`, and a `list` in `HPOS_FY2526` and `LIABILITY_FY2526`.
     - `scope_blocked` is a `list` in `DEDVIA_FY2526` and `SETOFF_FY2526`, and `None` or a `dict` (`{"code": ..., "reasons": [...]}`) in `HPOS_FY2526` and `LIABILITY_FY2526`.
     - `results` is `None` in `HPOS_FY2526` and `LIABILITY_FY2526` when `status == "SCOPE_BLOCKED"`, and `dict` otherwise.
2. **Platform API contract (`app/api/openapi.json`):**
   - `ComputeResult` requires `status`, `input_sha256`, `packs` (1..20 `Envelope` objects where `results` MUST be `object`), and closed 4-flag `claims`.

Accordingly:
- `COMPUTE_RESULT_V1` retains the lossless per-pack envelopes under `packs[]`, normalizes top-level human/UI-ready regime summaries under `by_regime`, structured comparison/suppression state under `comparison`, flat trace steps under `workings[]`, alerts under `warnings[]`, ADR-011 alternatives under `open_questions[]`, blockers under `scope_blocked[]`, and pinned manifest digests under `pack_manifest[]`.
- `reference_model.to_openapi_compute_result()` performs lossless projection to the 4-key/optional-`run_id`/`duration_ms` API payload and converts `results: None` to `{"_scope_blocked_results_null": true}` so `Envelope.results` (`type: object`) never trips `ENGINE_CONTRACT_VIOLATION` at the Java API boundary.

## 2. Parameterized Contract Limits

All limits (`max_json_bytes`, `max_json_depth`, `min_packs`, `max_packs`, `max_workings`, `max_warnings`, `max_open_questions`, `max_scope_blocked`, `disclaimer_text`, `belated_suppression_code`, `banned_belated_phrases`) are stored inside `compute_result.schema.json` under `x-parameters` and loaded dynamically at runtime via `load_params()`. Zero large magic integers or money floats appear in `reference_model.py`.

## 3. Validator Architecture

- Strict UTF-8 / no-BOM / no-float JSON reader (`parse_strict_json`): uses Python `json.loads` with custom `parse_float`, `parse_constant`, and `object_pairs_hook` to reject floats, NaN/Infinity, duplicate keys, non-UTF-8, BOM, trailing tokens, and excessive nesting depth (`> max_json_depth`).
- Closed schema + domain validation (`validate(doc)` / `compute(doc)`): verifies all types, strict fullmatch regexes (`\Z` anchor), closed property sets, claim lock, R16 belated comparison suppression, ADR-011 `ORDER_DEPENDENT` cross-checks, unsigned-money invariant checks with `Decimal` arithmetic (`ROUND_HALF_UP` at exact 2 decimals), and unique `step_id` constraints.
- Returns `(ok: bool, errors: list[dict], summary: dict)` from `validate(doc)`, and a deterministic envelope from `run(doc)` / `run_json(raw)` compatible with peer contracts (`RETURN_INPUT_V1`).
