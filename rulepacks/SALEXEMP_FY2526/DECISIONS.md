# SALEXEMP_FY2526 Decisions

- **DEC-SAL-01:** Match `taxdesk/golden_cases_v0.json` `salary_by_employer` schema (`[{id, gross_salary_before_standard_deduction, ...}]`) directly while supporting optional sourced `professional_tax_paid`, `hra_details`, and `has_unmodelled_exemptions_or_perquisites`.
- **DEC-SAL-02:** Apply section `16(ia)` standard deduction ONCE across aggregated employers per regime, rather than per employer, preventing silent double deduction.
- **DEC-SAL-03:** Clamp `salary.net` at `"0.00"` (`SALARY_DEDUCTIONS_CLAMPED_TO_ZERO` warning) because `ICI_0_1` strictly specifies `salary.net` as `money_nonnegative`.
- **DEC-SAL-04:** Fail closed with `SCOPE_BLOCKED` (`PERQUISITE_OR_EXEMPTION_NOT_MODELLED`) whenever `has_unmodelled_exemptions_or_perquisites` is `true`, deferring complex perquisites (RFA, motor car, LTA, gratuity, leave encashment) to `SALPERQ_FY2526`.
