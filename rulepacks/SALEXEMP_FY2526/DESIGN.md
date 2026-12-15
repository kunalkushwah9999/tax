# SALEXEMP_FY2526 Design

- All statutory amounts and ratios (`standard_deduction_new`, `standard_deduction_old`, `professional_tax_cap`, `hra_rent_floor_ratio`, `hra_metro_ratio`, `hra_non_metro_ratio`) and operational bounds (`max_json_bytes`, `max_json_depth`, `max_employers`) reside strictly in `rules.json`.
- Uses strict JSON parsing (`parse_strict_json` rejecting BOM, floats, NaN/Infinity, duplicate keys, excessive depth) and exact `Decimal` arithmetic (`ROUND_HALF_UP` at paisa precision, never float).
- Standard 7-key envelope (`pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`) compatible with `HPOS_FY2526`, `SETOFF_FY2526`, `COMPUTE_RESULT_V1`, and `ICI_0_1`.
