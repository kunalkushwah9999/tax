# ESOP_RSU_FY2526 - CHANGELOG

## 0.1.0 (2026-12-15, DRAFT_UNAPPROVED)
- Initial M1 deliverable for DEV-02 Z6 `ESOP_RSU_FY2526`:
  - Exercise perquisite (`perquisite_taxable`) for FY2025-26 allotments u/s `17(2)(vi)`.
  - Later sale capital gain with `s.49(2AA)` FMV cost step-up and post-FA2024 holding thresholds (`12m` listed India, `24m` unlisted/foreign).
  - Caller-supplied FMV + mandatory `valuation_source_note` on unlisted/foreign shares; fail-closed startup deferral (`STARTUP_DEFERRAL_NOT_MODELLED`) and foreign currency (`FOREIGN_CURRENCY_NOT_MODELLED`).
  - Section 8 adapters, 18 hand scenarios, `Fraction` oracle + 240 property tests + 25-mutant check.
