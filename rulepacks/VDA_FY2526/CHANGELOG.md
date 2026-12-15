# VDA_FY2526 - CHANGELOG

## 0.1.0 (2026-12-15, DRAFT_UNAPPROVED)
- Initial M1 deliverable for DEV-02 Z5 `VDA_FY2526`:
  - Per-transfer s.115BBH computation (`max(0, consideration - cost_of_acquisition)` per transfer; zero intra-VDA loss netting, zero carry forward).
  - Strict disallowance audit for `transfer_expenses` and `mining_or_infra_expenses`.
  - Pass-through `s.194S` TDS credit aggregation.
  - INR-only enforcement (`FOREIGN_CURRENCY_NOT_MODELLED`) and non-transfer guard (`VDA_NON_TRANSFER_NOT_MODELLED`).
  - Section 8 adapters, 18 hand scenarios, `Fraction` oracle + 240 randomized property checks + 25-mutant suite.
