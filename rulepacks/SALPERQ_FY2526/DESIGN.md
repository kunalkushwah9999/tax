# SALPERQ_FY2526 - Design and Failure-Mode Analysis

## 1. Data Flow
1. Load `params/FY2025-26.json` via `load_params()`; enforce fail-closed `_req_param` lookup on every code path.
2. Parse strict JSON (`parse_strict_json`: UTF-8, no BOM, no duplicate keys, no floats, no `NaN`/`Infinity`, bounded bytes and depth, no cyclic Python containers).
3. Parse `perquisites_by_employer`, collect ESOP blocks (`ESOP_RSU_USE_ESOP_PACK`) before generic unmodelled blocks (`PERQUISITE_NOT_MODELLED`).
4. Value s.17(2)(vii) aggregate threshold (`750000.00`) sequentially across employers, Rule 3(7)(iii) per-regime meal threshold (`50.00/meal` OLD vs `0.00` NEW with ADR-011 alternative), and Rule 3(7)(iv) aggregate `5000.00` gift threshold (whole vs excess ADR-011).

## 2. Ten Silent Failure Modes and Test Protections
1. Missing parameter falling back silently to a constant -> `_req_param` (`MISSING_PARAMETER`), verified across all `17` params in `test_missing_parameter_fails_closed`.
2. ESOP/RSU mixed inside `other_perquisites` emitting generic code instead of specialized pack code -> routed to `ESOP_RSU_USE_ESOP_PACK` (`test_scope_blocks_exact_codes_and_names`, killed by `M06`).
3. Splitting s.17(2)(vii) Rs 7,50,000 cap per employer instead of taxpayer aggregate -> `_allocate_sequential_threshold` across full employer list (`V04`, `M07`).
4. Gift boundary at exact `5000.00` taxing whole vs `5000.01` -> strict `>` check (`V08` vs `V09`, killed by `M12`).
5. Cash gift benefitting from Rs `5,000` non-cash gift threshold -> `cash_gift_value` kept strictly 100% taxable (`V10`, killed by `M14`).
6. Employee meal recovery exceeding cost creating negative taxable perk -> rejected `INCONSISTENT_MEAL_RECOVERY` (`I05`, killed by `M10`).
7. Office tea/snacks (`is_tea_snacks_or_remote: true`) taxed under `NEW` regime -> exempt regardless of regime (`V07`, killed by `M08`).
8. Silent guess on NEW-regime meals or >5000 gift reading -> ADR-011 `order_dependent=true` + `alternative_total` (`V05`, `V09`, killed by `M22`).
9. Employer sum not equaling taxpayer aggregate due to rounding -> checked across all 220 seeded trials (`Fraction` sum equality assertion).
10. Float/Unicode/BOM/newline/huge string accepted in money fields -> `RE_MONEY` (`\Z`, `<= 18` chars) + `parse_strict_json` (`test_hostile_inputs`, killed by `M17`, `M18`).
