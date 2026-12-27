# ADR-018: Year-Parametric Engine Registry (`WP A15` units a+b)

- **Status:** PROPOSED (DRAFT_UNAPPROVED, 2026-12-27, R11)
- **Context:** TaxDesk currently serves `FY2025-26` (`AY2026-27`, `ITA_1961`) while `TY2026-27` (`ITA_2025`, effective 1 April 2026) requires distinct statutory section mappings, slabs, and verified parameters (`WP F01`).
- **Decision:** Introduce `integration/engine/period_registry.py` keyed strictly on `(period_key, act)`. Cross-period fallback is prohibited (`ACT_PERIOD_MISMATCH`, `PERIOD_NOT_ENABLED_PENDING_F01`). Existing `FY2025-26` golden outputs remain byte-identical because `FY2025-26` points directly to `integration/engine/config.json`.
- **Consequences:** `TY2026-27` stays strictly `SCOPE_BLOCKED` until `WP F01` is marked `VERIFIED` and primary statutory text is confirmed (`H7`).
