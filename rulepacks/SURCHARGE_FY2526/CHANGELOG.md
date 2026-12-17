# SURCHARGE_FY2526 - CHANGELOG

## 0.1.0 (2026-12-16, DRAFT_UNAPPROVED)
- Initial M1 deliverable for DEV-04 Z1 `SURCHARGE_FY2526`:
  - Per-regime surcharge bands (`OLD`: `0/10/15/25/37%`, `NEW`: `0/10/15/25%`).
  - 15% cap on `STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`, `DIVIDEND` and 25%/37% on uncapped heads (`normal`, `VDA_115BBH`, `WINNINGS_115BB`).
  - Exact marginal relief at all boundaries (`50L`, `1Cr`, `2Cr`, `5Cr`), Finance Act `2Cr`/`5Cr` exclusion proviso, and ADR-011 readings (`RD-SUR-01`, `RD-SUR-02`).
  - Section 8 adapters, >=24 hand scenarios, `Fraction` oracle, 5,500+ income monotonicity grid property test, and >=25 mutants.

## 0.1.0-r2 (2026-12-16, DRAFT_UNAPPROVED)
- Hardened `MONEY_RE.match` -> `MONEY_RE.fullmatch` so trailing-newline strings are always rejected at parse time (tested with `"10000000.00\n"`).
- Aligned `sources.json` (`SECONDARY_SOURCE`), `pack.json` (`parameters.{legal,reading}`), and `examples/invalid/I02_duplicate_json_key.input.json` (`"regime": "FLAT"`) so `integration/engine/pack_intake.py` passes `7/7`.
