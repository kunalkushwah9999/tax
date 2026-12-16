# COMPLIANCE_FY2526 - DECISIONS

- **`D-COMP-01` (Calendar-month Rule 119A counter):** Count elapsed calendar anniversaries from `(start_inclusive - 1 day)` using actual month lengths (`calendar.monthrange`) so end-of-month due dates (`31 Mar`, `31 Jul`, `31 Oct`) and mid-month dates (`15 Sep`) increment exact 1-month boundaries consistently.
- **`D-COMP-02` (`s.234A` SAT after `due_date`, `RD-COMP-01`):** Default uses strict portal `REDUCE_ONLY_SAT_BY_DUE_DATE`; compensatory `STOP_CLOCK_ON_SAT_DATE` (*Prannoy Roy*) computes into `alternative_total` + `ORDER_DEPENDENT`.
- **`D-COMP-03` (`s.234C` First Proviso CG timing):** When `capital_gains_events` are supplied cleanly, exclude CG tax attributable to dates strictly AFTER an earlier installment ONLY to the extent tax is paid in subsequent installments / by `2026-03-31` (`234C(1)` proviso).
- **`D-COMP-04` (`s.234F` below Basic Exemption, `RD-COMP-02`):** Exempt below `L_BASIC_EXEMPTION_BY_REGIME_AGE` unless `mandatory_return_trigger=True`; alternate reading flagged via `ORDER_DEPENDENT` when `TI <= BEL` and filed late.
- **`D-COMP-05` (`s.244A` refund interest):** Computed ONLY when `refund_issue_date` is supplied (`0.5%/mo`, `refund >= 10% of assessed_tax`), returning `"0.00"` with reason `REFUND_ISSUE_DATE_NOT_SUPPLIED` otherwise rather than guessing an assessment date.
