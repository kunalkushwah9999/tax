# CHANGELOG - LOTMATCH_FY2526

## 0.1.0 (2026-12-15, M1)
- Initial `DRAFT_UNAPPROVED` release of `LOTMATCH_FY2526` for FY2025-26 / AY2026-27 (`ITA_1961`).
- Implemented strict JSON parsing, parameterized FIFO (default) and `SPECIFIC_ID` matching, `AVERAGE_COST` fail-closed guard (`AVERAGE_COST_NOT_PERMITTED`), `CORPORATE_ACTION_NOT_MODELLED` block, `SELL_EXCEEDS_HOLDING` finding, fractional 3-decimal quantities, same-day buy/sell warning, s.55(2)(ac) 31-Jan-2018 grandfathering, `CALENDAR_MONTHS` vs `EXACT_DAYS_365_730` ADR-011 check (`RD-LM-01`), Section 8 adapters (`from_return_input`, `to_ici_part`), hand-derived scenarios, `Fraction` oracle tests, seeded property tests, hostile tests, and mutation suite.
