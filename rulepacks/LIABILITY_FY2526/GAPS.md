# LIABILITY_FY2526 Gaps

## High
- **G-LIAB-01:** Only `R-LIAB-04` (`s.288A`/`288B` rounding) is marked `VERIFIED_FROM_PRIMARY`; all slab, special-rate, shortfall, 87A, surcharge, and cess rules remain `NEEDS_VERIFICATION` pending independent CA sign-off (`OPEN_QUESTIONS.md`).
- **G-LIAB-02:** `ASSEMBLER_FY2526` (`origin/main` M1) expects `G25` to fail with `SURCHARGE_RANGE_NOT_IN_M1` (`V-ASM-11`) and does not yet forward `LIABILITY_FY2526`'s `ORDER_DEPENDENT` / `alternative_total` into `COMPUTE_RESULT_V1.open_questions` (`G08`, `G09`). Requires DEV-11 ASSEMBLER M3 wiring after `LIABILITY_FY2526 M3` merges to `main`.

## Medium
- **G-LIAB-03:** Agricultural rate integration (`AGRICULTURAL_INCOME_NOT_IN_M1`), `RNOR` / `NON_RESIDENT` special residency tax rules (`RESIDENCY_NOT_SUPPORTED`), and unsettled `SET_OFF_REQUIRED` remain explicitly `SCOPE_BLOCKED`.
- **G-LIAB-04:** `ICI 0.1` aggregates dividend income under `other_sources.normal_rate` rather than a dedicated bucket, preventing isolation for the Finance Act `15%` surcharge cap unless `ICI 0.2` adds a dividend bucket (`OPEN_QUESTIONS #17`).

## Low
- **G-LIAB-05:** Belated filer `R16` UI suppression of `regime_comparison` text is enforced by upstream `COMPUTE_RESULT_V1` / `ASSEMBLER` (`LIABILITY` compares any `DUAL` input arithmetically).
- **G-LIAB-06:** `Q#5` (`dob` April 1 attainment) is checked strictly by `ICI_0_1` `R-ICI-07`; `LIABILITY` preserves `ICI_0_1` parity (`test_contracts.py`) and logs an advisory note (`AGE_ATTAINMENT_BOUNDARY_NOTE`) instead of overriding `age_category` (`LF-14`).
