# DEV-03 REPORT: WHATIF_FY2526 (M1)

- **Pack ID:** `WHATIF_FY2526` (`version = 0.1.0`, `status = DRAFT_UNAPPROVED`)
- **Author:** DEV-03 (branched from `origin/main` `59a3b08` on `dev-03/work`)
- **Milestone:** M1 -- Bounded counterfactual scenario delta engine (`FY2025-26` / `AY2026-27`, `ITA_1961`).
- **Archive:** `DEV-03_WHATIF_FY2526_M1_r1.zip` (all `claims` flags strictly `false`).

## Scope Implemented
- **Pure Counterfactual Delegation:** Zero hardcoded tax slabs; delegates evaluation strictly to injected pure `compute(input_doc)` callable or explicit `precomputed.{base, by_scenario}` snapshots.
- **Immutability & Safety Guards:** Deep-copies `base_input` before every patch and before every `compute` call; blocks dunder paths (`__class__`, `__dict__`), float literals, `-0.00`, duplicate keys, and enforces `L_MAX_SCENARIOS = 10` (`TOO_MANY_SCENARIOS`).
- **R8 Belated-Filer Guard:** `BELATED` and `UNKNOWN` filing timeliness emit `BELATED_REGIME_SWITCH_NOTICE`, set `recommendation_suppressed = true`, suppress regime-switch scenario comparisons (`SUPPRESSED_REGIME_SWITCH`), and never emit `"saves"` wording.
- **Open Readings (`NEEDS_VERIFICATION`):** `RD-WHAT-01` (`NET_TAX_PAYABLE` vs `GROSS_TAX_BEFORE_CREDITS`) and `RD-WHAT-02` (`BLOCK_REVISED_REGIME_SWITCH` vs `ALLOW_REVISED_IF_ORIG_TIMELY`).
- **Assembler Integration Test:** Optional standalone-skippable `test_assembler_integration.py` verifies live counterfactuals against read-only `ASSEMBLER_FY2526` (`ON_TIME` 80C/80D deltas & `BELATED` R8 suppression on `V01`/`V03`).
