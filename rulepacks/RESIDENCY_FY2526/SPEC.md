# RESIDENCY_FY2526 Specification (`WP B09`)

Status: `DRAFT_UNAPPROVED` (`0/30` golden & `0/12` ITR CA sign-offs; all `claims.* = false`).

## Scope
Evaluates individual residential status for `FY2025-26` (`AY2026-27`, `ITA_1961` s.6):
- `R-RES-6-1A-182`: >= 182 days in FY.
- `R-RES-6-1C-60`: >= 60 days in FY and >= 365 days in preceding 4 FYs.
- `R-RES-6-1C-120`: visiting Indian citizen/PIO with non-foreign income > Rs 15,00,000, >= 120 days in FY and >= 365 in preceding 4 FYs -> **RNOR**.
- `R-RES-DEEMED-6-1A`: Indian citizen with non-foreign income > Rs 15,00,000 and `liable_to_tax_abroad=false` -> **RNOR**.
- `R-RES-RNOR-6-6A`: Resident with `nr_years_in_prev_10 >= 9` OR `days_in_india_prev_7y <= 729` -> **RNOR**, else **ROR**.
- Missing decisive facts return `SCOPE_BLOCKED` (`NEEDS_INFO_*`), never a silent guess.
