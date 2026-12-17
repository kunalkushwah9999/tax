# GAPS - CG_FY2526 0.1.0

Status: **DRAFT_UNAPPROVED**. Severity: `H` / `M` / `L`.

| Id | Severity | Gap | Why It Matters | Fix Idea |
|---|---|---|---|---|
| G-CG-01 | H | No bare-Act `PRIMARY_TEXT_READ`; legal citations are `OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`, or `NEEDS_VERIFICATION` and s.2(42A)/s.70 ITA 2025 references are `UNMAPPED`. | 0 of 30 golden cases approved; all 4 ADR-011 readings (`RD-CG-01..04`) await CA review. | CA reviews `OPEN_QUESTIONS.md` and updates `params/FY2025-26.json` + `sources.json`. |
| G-CG-02 | H | `RETURN_INPUT_V1` v1.0 lacks capital gains transaction arrays (`capital_gains_rows`). | `from_return_input()` blocks with `CAPITAL_GAINS_INPUT_MISSING` when `screening.capital_gains == true` without `capital_gains_rows`. | Add `capital_gains` schedule in `RETURN_INPUT` v1.1 (`DEV-11` wiring). |
| G-CG-03 | H | Brought-forward capital losses (`s.74`) are `BROUGHT_FORWARD_UNSUPPORTED` in M1 (`BFCL_FY2526` handles the 8-AY ledger separately). | Caller/pipeline must integrate `CG_FY2526` + `BFCL_FY2526` in M2 (`ASSEMBLER_FY2526`). | Wire `CG -> BFCL -> SETOFF` in Stage B. |
| G-CG-04 | M | `STCG_NORMAL` (`heads.capital_gains.normal_rate > 0`): note `SETOFF_FY2526` on `origin/main` previously rejected `normal_rate > 0` on one example (`WIRING_PLAN.md`). | Downstream integration must verify `SETOFF_FY2526` accepts `normal_rate > 0` cleanly. | Coordinate with `DEV-03`/`DEV-11` during Stage B wiring. |
| G-CG-05 | M | Pre-23-Jul-2024 vs post-23-Jul-2024 rate split is not needed for FY2025-26 transfers (`2025-04-01..2026-03-31`), EXCEPT indexation option eligibility on grandfathered pre-23-Jul-2024 land/building must come from `CG_PROPERTY_FY2526` via `eligible_for_indexation_option`. | `CG_FY2526` trusts the caller's `eligible_for_indexation_option` + `indexed_cost` and does not compute CII itself. | Wire `CG_PROPERTY_FY2526` output into `CG_FY2526` or `ICI` directly. |
| G-CG-06 | M | `to_ici_part()` does not check resident basic-exemption shortfall (`LIABILITY_FY2526`'s job). | Basic exemption absorption for low-income LTCG taxpayers happens downstream in `LIABILITY`. | Confirmed per SPEC Section 1. |
| G-CG-07 | L | `qa/namespaces.json` lists `rulepacks/CG_FY2526/` (`DEV-02`) cleanly, while `MANIFEST_UNLISTED` may appear in older `verify_delivery.py` on `contrib/DEV-02/*` (same as `DEV-01` zips). | Housekeeping alignment with `qa/`. | Lead/DEV-09 review. |
| G-CG-08 | L | Sandbox timings are NOT_REPRESENTATIVE of target deployment hardware. | Measured in local sandbox only. | Benchmark on target VM later. |
