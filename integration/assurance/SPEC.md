# Independent Assurance Calculator SPEC (`integration/assurance/SPEC.md`)

Status: `DRAFT_UNAPPROVED` (`WP A04`; `0/30` golden & `0/12` ITR practicing CA sign-offs).

## Purpose
Provide a second, structurally independent, pure-Python `Decimal` calculation of FY 2025-26 / AY 2026-27 individual income tax (`ITA_1961`) directly from `RETURN_INPUT_V1` without importing anything from `rulepacks/`, `integration/engine/`, `integration/platform/`, or `autoca/`.

## Scope
- `MODELLED`: `ROR` individual (`INDIVIDUAL`), `FY2025-26` / `AY2026-27`, confirmed income/head statuses, salary (single/multiple employers, HRA, LTA, professional tax, employer NPS `80CCD(2)`), house property (self-occupied, let-out, deemed let-out without vacancy-loss ambiguity), other sources (savings/FD/non-qualifying interest, refund interest, dividends net of `20%` interest expense cap, family pension `57(iia)`, non-relative gifts `> 50,000`), deductions (`80C`, `80CCD(1B)`, `80D`, `80TTA`/`80TTB`, `80CCD(2)`), slabs, `s.87A` rebate + new-regime marginal relief, surcharge + marginal relief (`50L`/`1Cr`/`2Cr`/`5Cr`, `25%` new cap), `4%` HEC, `s.288A`/`s.288B` rounding.
- `NOT_MODELLED`: `RNOR`/`NON_RESIDENT`, non-FY2025-26 periods, `UNKNOWN` heads or incomplete income, screening flags for unmodelled heads (business, CG, foreign, VDA, lottery/winnings, agricultural, losses, director, unlisted equity, ESOP, 194N), `chapter_via` extended claims, ambiguous duplicate interest fields, mixed loan purpose, vacancy loss below RER.
- Output claims are always `false` (`ca_approved: false`, `filing_ready: false`).
