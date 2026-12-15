# SALEXEMP_FY2526 Gaps

## High
- **G-SAL-01:** Statutory amounts (`75000.00` NEW std deduction, `50000.00` OLD std deduction, `2500.00` Art. 276(2) PT ceiling, `0.50`/`0.40`/`0.10` HRA Rule 2A ratios) are sourced at `SECONDARY_SOURCE` / `MEMORY_ONLY` / `NEEDS_VERIFICATION` levels pending independent CA review (`ITA_2025: UNMAPPED`).

## Medium
- **G-SAL-02:** LTA (`s.10(5)`), gratuity (`s.10(10)`), leave encashment (`s.10(10AA)`), commuted pension (`s.10(10A)`), entertainment allowance (`s.16(ii)`), and employer-provided perquisites (`s.17(2)`) remain out of M1 scope and trigger `SCOPE_BLOCKED` via `has_unmodelled_exemptions_or_perquisites: true`.
- **G-SAL-03:** Whether aggregate `professional_tax_paid > 2500.00` across two consecutive mid-year employers in different states should be allowed vs clamped is flagged with warning `PROFESSIONAL_TAX_CLAMPED` and deferred as `OPEN`.
