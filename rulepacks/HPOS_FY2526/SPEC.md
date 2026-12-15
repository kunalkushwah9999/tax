# HPOS_FY2526 Specification

- **Pack ID:** `HPOS_FY2526` (`version: 0.1.0`, `kind: RULES`, `status: DRAFT_UNAPPROVED`)
- **Period:** `FY2025-26` (AY `2026-27`), `ITA_1961`, resident `INDIVIDUAL`
- **Claims:** All claim flags strictly `false`.

## Scope & Rules (`R-HPOS-01` .. `R-HPOS-19`)

Computes House Property (`SELF_OCCUPIED`, `LET_OUT`, `DEEMED_LET_OUT`, GAV/NAV, 30% standard deduction u/s 24(a), interest deduction u/s 24(b) with pre-construction instalments and regime caps, loss set-off cap / lapse in NEW regime) and Income from Other Sources (`interest_savings`, `interest_deposits`, `interest_refund`, `dividends` with 20% expense cap, `family_pension`, gifts > 50,000 threshold, and `WINNINGS_115BB`).
See `README.md`, `rules.json`, `OPEN_QUESTIONS.md`, and `vectors.json` for rule formulas and 95 vectors.

## Entrypoints

- `reference_impl.compute(case, params=None)` and `reference_model.run(case, params=None)` return the standard 7-key TaxDesk envelope (`CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED`; raises `PackInputError` / `run_json` returns `INPUT_REJECTED` on malformed input).
