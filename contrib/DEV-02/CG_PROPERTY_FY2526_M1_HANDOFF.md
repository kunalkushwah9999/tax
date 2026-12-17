# CG_PROPERTY_FY2526 M1 Handoff (DEV-02)

- Pack: `rulepacks/CG_PROPERTY_FY2526` (`v0.1.0`, `DRAFT_UNAPPROVED`, 0 of 30 golden cases approved, all `claims.* == false`).
- Zip: `DEV-02_CG_PROPERTY_FY2526_M1_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/CG_PROPERTY_FY2526 -p "test*.py"
python3 -I -B rulepacks/CG_PROPERTY_FY2526/check_mutations.py
python3 -I -B rulepacks/CG_PROPERTY_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year
1. Copy `params/FY2025-26.json` to `params/TY2026-27.json` (do NOT edit Python logic).
2. Add the notified FY 2026-27 CII value into `L_CII_TABLE` (`CII_YEAR_MISSING` fails closed until present), update `PP_FY_START_DATE` / `PP_FY_END_DATE`, and verify ITA 2025 references.

## 3. Adapters & Integration
- `from_return_input(return_input)`: maps `RETURN_INPUT_V1` (`taxpayer.residency`, optional `capital_gains_properties`; blocks `CAPITAL_GAINS_PROPERTY_INPUT_MISSING` if `screening.capital_gains == true` without rows).
- `to_ici_part(result, template_ici=None)`: outputs `ICI 0.1.0` `heads.capital_gains` (`normal_rate`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`).

## 4. Known Traps & Three Most Important Review Items
1. **s.112(1)(a) second proviso (`RD-CGP-01`, `RD-CGP-02`):** Resident individuals (`ROR`/`RNOR`) transferring `LAND_BUILDING` acquired `< 2024-07-23` compute BOTH 12.5% unindexed and 20% indexed, emitting the chosen bucket + `workings.alternative_total` + `ORDER_DEPENDENT`; negative indexed gain when unindexed gain > 0 is floored at `0.00` by default (`FLOORED_ZERO_TAX_CAP`).
2. **s.55(2)(b) 2001 base-date SDV cap:** Pre-2001-04-01 `LAND_BUILDING` FMV is capped at `sdv_2001_04_01` when supplied; pre-2001 improvements are ignored (`PRE_2001_IMPROVEMENT_IGNORED`).
3. **s.50C 110% tolerance:** `stamp_duty_value <= 110% * sale_consideration` keeps `sale_consideration`; 1 paisa over triggers full `stamp_duty_value`.
