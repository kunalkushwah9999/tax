# PRES_FY2526 - CHANGELOG

## 0.1.0 (2026-12-16, DRAFT_UNAPPROVED)
- Initial M1 deliverable for DEV-03 Z2 `PRES_FY2526`:
  - Implements `s.44AD` (6% digital / 8% cash, Rs 2Cr / 3Cr <=5% cash), `s.44ADA` (50%, Rs 50L / 75L <=5% cash), and `s.44AE` (<=10 vehicles, heavy >12MT Rs 1,000/ton/mo & light Rs 7,500/mo, part-year months owned).
  - Enforces `SCOPE_BLOCKED` for `PRESUMPTIVE_EXIT_NOT_MODELLED`, `TURNOVER_ABOVE_LIMIT`, `NON_RESIDENT_INELIGIBLE_PRESUMPTIVE`, and `INELIGIBLE_44AD_BUSINESS`.
  - Emits `ICI 0.1` / `ICI 0.1.1` business_profession outputs (`to_ici_part`), informational `itr_form_hint`, ADR-011 readings (`RD-PRES-01`, `RD-PRES-02`), >=24 hand vectors, Fraction oracle, seeded properties, hostile inputs, and >=25 mutants.
