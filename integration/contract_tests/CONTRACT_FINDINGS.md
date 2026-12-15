# Cross-Contract Mismatch Findings (`integration/contract_tests/`, DEV-10)

Status: **DRAFT_UNAPPROVED** — observed programmatically by `integration/contract_tests/test_contracts.py` against frozen `rulepacks/_contracts/ICI_0_1` (`17` valid, `22` invalid fixtures).

## Observed Mismatches & Adapter Coverage

1. **`SETOFF_FY2526` on `V07_single_new_all_special_buckets.json` (`CG_NORMAL_RATE_UNSUPPORTED`):**
   - `ICI_0_1` allows non-zero `heads.capital_gains.normal_rate`, whereas `SETOFF_FY2526` (M1 without CG pack) emits `status="INPUT_REJECTED"` with `code="CG_NORMAL_RATE_UNSUPPORTED"` instead of `SCOPE_BLOCKED`.
   - Mitigation in `ASSEMBLER_FY2526`: downstream `SETOFF` rejection on valid `ICI_0_1` safely normalizes to top-level `SCOPE_BLOCKED` inside `COMPUTE_RESULT_V1`.
2. **`SETOFF_FY2526` on `V15_single_ita2025_shape.json` (`ACT_MISMATCH`):**
   - `V15` exercises the `ITA_2025` tax-year shape; `SETOFF_FY2526` answers `INPUT_REJECTED` (`ACT_MISMATCH`) while `LIABILITY_FY2526` answers `SCOPE_BLOCKED` (`PERIOD_NOT_SUPPORTED`).
   - Mitigation in `ASSEMBLER_FY2526`: safely normalizes to `SCOPE_BLOCKED` inside `COMPUTE_RESULT_V1`.
3. **`DEDVIA_FY2526` Direct Schema vs Frozen `ICI_0_1`:**
   - As documented in `DEDVIA_FY2526/SPEC.md` and `DEV-03/ICI_PEER_CHECK.md`, `DEDVIA` uses `ici_version: "0.1.0"`, `document_type`, `residency: "RESIDENT"`, and requires a mandatory `chapter_via` block. `ASSEMBLER_FY2526._to_dedvia_ici()` translates cleanly for all `ITA_1961` `FY2025-26` fixtures (`15/17`; `V14`/`V15` other years rejected/blocked as expected).
4. **All `17/17` valid and `22/22` invalid `ICI_0_1` examples** pass `ICI_0_1` -> `ICI_0_1_1` (`upgrade_from_0_1`) -> `LIABILITY_FY2526` -> `ASSEMBLER_FY2526` -> `COMPUTE_RESULT_V1` with zero uncaught crashes or false approvals.
