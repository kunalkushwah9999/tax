# SALPERQ_FY2526 - Salary Perquisites Valuation Specification (M1 Lite)

- Pack ID: `SALPERQ_FY2526`
- Version: `0.1.0`
- Owner: `DEV-01`
- Period: `FY2025-26` / `AY2026-27` (resident individual, `ITA_1961`)
- Status: `DRAFT_UNAPPROVED` (all `claims.*` strictly `false`; 0 of 30 golden cases approved; 0 of 12 ITR cases approved)

## 1. Scope and Modelled Perquisites (Exactly 3 Types)

1. **Section 17(2)(vii) Aggregate Employer Retirement Contributions (`employer_fund_contributions`)**
   - Aggregate `rpf + nps + superannuation` across all employers in FY2025-26 above `fund_excess_threshold` (`"750000.00"`).
   - Taxable excess applies identically under `NEW` and `OLD` regimes.
   - Section 17(2)(viia) annual accretion (`has_accretion_17_2_viia: true`) returns `SCOPE_BLOCKED PERQUISITE_NOT_MODELLED` ("17(2)(viia)_accretion").
2. **Rule 3(7)(iii) Free Meals / Non-Alcoholic Beverages (`free_meals`)**
   - Under `OLD`: exempt up to `meal_count * meal_exempt_per_meal` (`"50.00"`) minus `employee_recovered`, floored at `"0.00"`; `is_tea_snacks_or_remote: true` is fully exempt (`"0.00"`).
   - Under `NEW`: `meal_exemption_allowed_new = false` taxes `employer_cost_total - employee_recovered` when `not is_tea_snacks_or_remote`, setting `order_dependent: true` and `alternative_total` (ADR-011) if `meal_count > 0` makes a numeric difference.
3. **Rule 3(7)(iv) Gift Vouchers / Tokens (`gift_vouchers`)**
   - `cash_gift_value` is 100% taxable under both regimes.
   - `non_cash_gift_value`: aggregated across all employers against `gift_exempt_threshold` (`"5000.00"`). Up to `5000.00` aggregate is exempt (`0.00`). Above `5000.00`, strict reading (`gift_taxable_whole_above_threshold = true`) taxes the whole non-cash amount, emitting `order_dependent: true` and `alternative_total` (excess-only reading) per ADR-011.

Out of scope (`SCOPE_BLOCKED`):
- `esop_or_rsu_claimed: true` or `"ESOP"` / `"RSU"` in `other_perquisites` -> **`ESOP_RSU_USE_ESOP_PACK`**.
- Any other unmodelled perquisite (`motor_car`, `rent_free_accommodation`, `club_membership`, etc., or `has_accretion_17_2_viia: true`) -> **`PERQUISITE_NOT_MODELLED`**, naming the perquisite(s).

## 2. Output Fields Feeding `SALEXEMP_FY2526`

Inside `results.by_regime[reg].salary_by_employer[]`:
- `id`: matching employer identifier (`SALEXEMP_FY2526` `salary_by_employer[i].id`).
- `taxable_perquisite`: taxable perquisite total for that employer under `reg` (`"0.00"` 2-decimal string).
- `perquisites_17_2`: identical money string ready for `SALEXEMP_FY2526` `form16_details.perquisites_17_2`.
- `gross_salary_before_standard_deduction`: `_fmt(base_salary_before_perquisites + taxable_perquisite)` matching the exact top-level field accepted by `SALEXEMP_FY2526`.

Integration boundary: `SALPERQ_FY2526` does NOT modify or import `SALEXEMP_FY2526` at runtime; `test_integration_salexemp.py` tests feeding `SALPERQ` output into `SALEXEMP` read-only via `importlib`.

## 3. Section 8 Adapters and Needed Fields in RETURN_INPUT_V1

- `from_return_input(return_input: dict) -> dict`: converts `RETURN_INPUT_V1` employers (`base_salary_before_perquisites`, `employer_nps_80ccd2` -> `employer_fund_contributions.nps`) and maps `screening.deferred_esop_tax: true` to `esop_or_rsu_claimed: true`.
- `to_ici_part(result: dict, return_input: dict | None = None, params: dict | None = None) -> dict`: emits `ICI_0_1` fragment (`heads.salary.net = total_taxable_perquisites`) or full validated `ICI_0_1` doc when `return_input` is given.
- **Needed fields in `RETURN_INPUT_V1` (not modified by DEV-01)**: optional employer `rpf_contribution`, `superannuation_contribution`, `free_meals`, `gift_vouchers`, `other_perquisites`. Listed in `GAPS.md`.
