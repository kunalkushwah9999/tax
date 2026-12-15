# ICI 0.1.1 Design

## 1. Compatibility Architecture

Rather than modifying frozen `ICI_0_1/`, `ICI_0_1_1` sits beside it with:
- `ici_0_1_1.schema.json`: Draft 2020-12 schema defining `ici_version: "0.1.1"`, closed `0.1` objects preserved plus the additive optional properties (`filing_context`, `document_id`, `parent_document_id`, `provenance`, `loss_remaining`, `flags`, `STCG_NORMAL`, `ONLINE_GAMES_115BBJ`), and all operational bounds parameterized under `x-parameters`.
- `reference_model.py`:
  - `parse_strict_json(raw)` (rejects BOM, invalid UTF-8, duplicate keys, floats, NaN/Infinity, excessive nesting depth, oversize payloads).
  - `validate(doc)` / `validate_json(raw)` returning `(ok, findings, derived)`.
  - `compute(doc)` / `run(doc)` / `run_json(raw)` returning standard 7-key envelopes (`CALCULATED_UNAPPROVED` or `INPUT_REJECTED`).
  - `upgrade_from_0_1(doc)`: validates `0.1` structural baseline and upgrades `ici_version` from `"0.1"` to `"0.1.1"` losslessly.
  - `downgrade_to_0_1(doc)`: safely strips additive metadata (`filing_context`, `document_id`, `parent_document_id`, `provenance`) and zero-valued optional fields when targeting legacy `0.1` packs (`DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526`, `LIABILITY_FY2526`), raising `LossyDowngradeError` if any non-zero `loss_remaining`, non-empty `flags`, or `0.1.1`-only bucket amounts would be dropped.

## 2. Parameterized Limits & Legal Hygiene

Every threshold and enum (`age_threshold_senior`, `age_threshold_super_senior`, `age_attained_on_preceding_day`, `earliest_plausible_dob`, `span_start_min`, `span_start_max`, `max_json_bytes`, `max_json_depth`, `max_text_len`, `new_regime_allowed_sections`) is read from `ici_0_1_1.schema.json` `x-parameters` so `reference_model.py` has zero hardcoded magic numbers or money floats.
