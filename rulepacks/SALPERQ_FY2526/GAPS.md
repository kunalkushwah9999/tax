# SALPERQ_FY2526 - Known Gaps

- **G-PERQ-01 (H): Legal valuation rules grounded via SECONDARY_SOURCE only; ITA 2025 UNMAPPED.**
  - Fix idea: Independent CA reviews Rule 3(7)(iii), Rule 3(7)(iv), and s.17(2)(vii) primary text and confirms draft 2026 Rules transition date.
- **G-PERQ-02 (H): Section 17(2)(viia) annual accretion/interest on excess employer fund contributions is not modelled.**
  - Why it matters: Requires Rule 3B compounding with member opening balance, taxable withdrawal, and interest rate. Passing `has_accretion_17_2_viia: true` returns `SCOPE_BLOCKED PERQUISITE_NOT_MODELLED`.
- **G-PERQ-03 (H): `RETURN_INPUT_V1` does not capture RPF/superannuation, free meals, or gift vouchers.**
  - Why it matters: `from_return_input()` can only map `employer_nps_80ccd2` and `screening.deferred_esop_tax` until `RETURN_INPUT` is extended in a later version.
- **G-PERQ-04 (M): Remaining Rule 3 perquisites (rent-free accommodation, motor car, domestic servant, gas/electricity/water, education, interest-free loan, club) remain unmodelled (`SCOPE_BLOCKED`).**
- **G-PERQ-05 (L): Does not remember employee's personal/non-employer gifts across unrelated packs (other-sources s.56(2)(x) belongs to another head pack).**
