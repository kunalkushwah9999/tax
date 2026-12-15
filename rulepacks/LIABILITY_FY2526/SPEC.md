# LIABILITY_FY2526 Specification

- **Pack ID:** `LIABILITY_FY2526` (`version: 0.1.0`, `kind: RULES`, `status: DRAFT_UNAPPROVED`)
- **Period:** `FY2025-26` (AY `2026-27`), `ITA_1961`, resident (`ROR`) `INDIVIDUAL`
- **Claims:** All claim flags strictly `false`.

## Scope & Rules (`R-LIAB-01` .. `R-LIAB-14`)

Computes total tax liability from an `ICI 0.1` (`SINGLE` or `DUAL`) document after upstream head packs, `SETOFF_FY2526`, and `DEDVIA_FY2526`:
- Vendored `ICI 0.1` structural & semantic validation (`ici_check.py`, `R-LIAB-01`).
- M1 scope gate (`R-LIAB-02`): `SCOPE_BLOCKED` on non-`FY2025-26`, non-`ROR`, negative heads (`SET_OFF_REQUIRED`), non-zero special-rate buckets (`SPECIAL_RATE_INCOME_NOT_IN_M1`), agricultural income (`AGRICULTURAL_INCOME_NOT_IN_M1`), or rounded total income > surcharge-free threshold (`5000000.00`).
- Taxable income rounding (`s.288A` `R-LIAB-04`), NEW/OLD slab tables by age category (`BELOW_60`, `SENIOR`, `SUPER_SENIOR`, `R-LIAB-06/07`), section 87A rebate + marginal relief (`R-LIAB-08/09/10`), 4% health & education cess (`R-LIAB-12`), final liability rounding (`s.288B`, `R-LIAB-13`), and unapproved DUAL arithmetic comparison (`R-LIAB-14`).

## Entrypoints

- `reference_impl.compute(case)` and `reference_model.run(case)` return the standard 7-key TaxDesk envelope.
