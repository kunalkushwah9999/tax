# SALEXEMP_FY2526 Specification

- **Pack ID:** `SALEXEMP_FY2526` (`version: 0.1.0`, `kind: RULES`, `status: DRAFT_UNAPPROVED`)
- **Period:** `FY2025-26` (AY `2026-27`), `ITA_1961`, resident `INDIVIDUAL`
- **Claims:** All 8 claim flags strictly `false`. Currently 0 of 30 golden cases independently CA approved.

## Rules (`R-SAL-01` .. `R-SAL-07`)

1. **`R-SAL-01` Input Schema & Period Gate:** Closed UTF-8 JSON (`max_json_bytes`, `max_json_depth`); period must be `FY2025-26` under `ITA_1961`. Unique `employer.id` across `salary_by_employer[]`.
2. **`R-SAL-02` Scope Gate (`SCOPE_BLOCKED`):** Blocks with `PERQUISITE_OR_EXEMPTION_NOT_MODELLED` whenever `has_unmodelled_exemptions_or_perquisites: true` on any employer.
3. **`R-SAL-03` Multi-Employer Aggregation:** Sums gross salary across all employers BEFORE applying single taxpayer standard deduction (`min(sum_gross_after_exemptions, cap)`).
4. **`R-SAL-04` HRA Exemption u/s `10(13A)` Rule 2A (`OLD` only):** Under `OLD`, `hra_exempt = min(hra_received, max(0, rent_paid - rent_floor_ratio * basic_plus_da), pct * basic_plus_da)` where `pct = metro_ratio (0.50)` if `is_metro` else `non_metro_ratio (0.40)`. Under `NEW`, `hra_exempt = 0.00`. Rejects `hra_received > gross_salary_before_standard_deduction`.
5. **`R-SAL-05` Standard Deduction u/s `16(ia)`:** Once per taxpayer per regime: capped at `"75000.00"` (`NEW`) or `"50000.00"` (`OLD`), never exceeding remaining salary after s.10 exemptions (`clamped >= 0.00`).
6. **`R-SAL-06` Professional Tax u/s `16(iii)` (`OLD` only):** Allowed up to `professional_tax_cap` (`"2500.00"`) under `OLD` (clamped with warning if higher; bounded so `salary.net >= "0.00"`), `"0.00"` under `NEW`.
7. **`R-SAL-07` ICI Output Projection:** Outputs `results.by_regime.<R>.heads.salary.net` (`money_nonnegative`) ready for downstream `SETOFF_FY2526`, `DEDVIA_FY2526`, and `LIABILITY_FY2526`.
