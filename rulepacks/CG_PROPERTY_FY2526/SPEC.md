# SPEC - CG_PROPERTY_FY2526 0.1.0 (Property & Long-Term Asset Capital Gains)

Status: **DRAFT_UNAPPROVED**. All claim flags strictly `false`. Not CA reviewed.

## 1. Scope
Computes capital gains for `LAND_BUILDING` (immovable property) and `OTHER_LONG_TERM_ASSET` for
individuals (`INDIVIDUAL`, `ROR | RNOR | NON_RESIDENT`) transferring assets in `FY2025-26`
(`2025-04-01..2026-03-31`) under `ITA_1961`:
- Holding period test (`> 24` calendar months -> `LONG`, else `SHORT`)
- Section 50C stamp duty value rule (`LAND_BUILDING` only): if `stamp_duty_value <= 110% * sale_consideration`, retains `sale_consideration`; otherwise substitutes `stamp_duty_value`
- Section 55(2)(b) base-date (`2001-04-01`) FMV option capped at `2001-04-01` SDV (for `LAND_BUILDING`)
- Improvement costs (`s.55(1)(b)`): only improvements on/after `acquisition_date` and on/after `2001-04-01` (pre-2001 improvements ignored with warning; pre-acquisition or post-sale improvements blocked)
- Cost Inflation Index (`L_CII_TABLE`: `2001-02 = 100` .. `2025-26 = 376`); any missing year returns `SCOPE_BLOCKED CII_YEAR_MISSING`
- Finance (No. 2) Act, 2024 second proviso to `s.112(1)(a)`: for resident (`ROR`/`RNOR`) individuals transferring `LAND_BUILDING` acquired before `2024-07-23`, computes BOTH `12.5%` unindexed (`LTCG_112_NO_INDEX`) and `20%` indexed (`LTCG_112_INDEXED_OPTION`), outputs the chosen option (`RD-CGP-01`), and sets `workings.alternative_total` + `ORDER_DEPENDENT` (`ADR-011`).

## 2. Entrypoints & Adapters
`run(doc, params=None, readings=None)`, `run_json(raw, ...)`, `from_return_input(return_input)`, `to_ici_part(result, template_ici=None)`.

## 3. Needed Fields on `RETURN_INPUT_V1`
`RETURN_INPUT_V1` v1.0 has `screening.capital_gains: bool` without property transfer rows (`capital_gains_properties`). `from_return_input` emits `CAPITAL_GAINS_PROPERTY_INPUT_MISSING` when `screening.capital_gains == true` without `capital_gains_properties`.
