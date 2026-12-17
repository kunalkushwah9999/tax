# LOTMATCH_FY2526 M1 Handoff (DEV-02)

- Pack: `rulepacks/LOTMATCH_FY2526` (`v0.1.0`, `DRAFT_UNAPPROVED`, 0 of 30 golden cases approved, all `claims.* == false`).
- Zip: `DEV-02_LOTMATCH_FY2526_M1_r1.zip`.

## 1. How to Run
```bash
python3 -I -B -m unittest discover -s rulepacks/LOTMATCH_FY2526 -p "test*.py"
python3 -I -B rulepacks/LOTMATCH_FY2526/check_mutations.py
python3 -I -B rulepacks/LOTMATCH_FY2526/make_manifest.py --check
```

## 2. How to Extend to Another Tax Year
1. Copy `params/FY2025-26.json` to `params/TY2026-27.json` (do NOT edit Python logic).
2. Update `period` (`act: ITA_2025`, `tax_year: 2026-27`), `PP_FY_START_DATE` / `PP_FY_END_DATE`, holding-period parameters, and populate verified Income-tax Act 2025 section numbers before removing `UNMAPPED`.

## 3. Adapters & Downstream Integration
- `from_return_input(return_input: dict) -> dict`: pure adapter from `RETURN_INPUT_V1` (reads optional `capital_gains_lotmatch`; emits `missing_lot_details: true` when `screening.capital_gains == true` without lot arrays; emits empty `LISTED_EQUITY` schedule when `false`).
- `to_ici_part(result: dict, template_ici: dict | None = None) -> dict`: emits zeroed `ICI 0.1.0` `heads.capital_gains` when `matched_count == 0` and raises `CG_CLASSIFICATION_REQUIRED` when matched pairs exist, because tax-bucket classification (`STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`) and intra-head loss set-off belong to `CG_FY2526` (`ADR-012`).
- Downstream feeding: `results.matched_pairs[]` carries `lot_id`, `sale_id`, `lot_date`, `sale_date`, `in_current_fy`, `quantity`, `cost`, `cost_excluding_buy_expenses`, `buy_expenses`, `proceeds`, `expenses`, `holding_days`, `term`, and `grandfathering_applied`, directly consumable by `CG_FY2526`.

## 4. Known Traps & Three Most Important Review Items
1. **Leap-year `CALENDAR_MONTHS` vs `EXACT_DAYS_365_730` (`RD-LM-01`):** `2024-02-15 -> 2025-02-15` is 366 days yet 12 calendar months. Default `CALENDAR_MONTHS` classifies `SHORT` and triggers `ORDER_DEPENDENT` + `workings.alternative_total`. CA must confirm (`OPEN_QUESTIONS.md`).
2. **Pre-2018 grandfathering & buy expenses (`OQ-LM-02`):** `s.55(2)(ac)` `max(actual_cost, min(FMV_2018_01_31, sale_price))` uses `lot.unit_cost` before adding proportional `lot.expenses` (no mid-way rounding). Verify buy-side brokerage treatment with CA.
3. **Corporate actions & s.50AA:** Bonus/split corporate actions (`CORPORATE_ACTION_NOT_MODELLED`) and s.50AA specified mutual funds (`ASSET_CLASS_UNSUPPORTED`) fail closed (`SCOPE_BLOCKED`); callers must supply adjusted lots and exclude STT from `expenses` (s.48 7th proviso).
