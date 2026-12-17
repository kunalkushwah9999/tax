# GAPS - CG_PROPERTY_FY2526 0.1.0

Status: **DRAFT_UNAPPROVED**. Severity: `H` / `M` / `L`.

| Id | Severity | Gap | Why It Matters | Fix Idea |
|---|---|---|---|---|
| G-CGP-01 | H | No bare-Act `PRIMARY_TEXT_READ`; CII table is `OFFICIAL_SUMMARY_READ`, s.50C/112 proviso are `SECONDARY_SOURCE` / `NEEDS_VERIFICATION`, s.2(42A) ITA 2025 is `UNMAPPED`. | 0 of 30 golden cases approved; CA must confirm `RD-CGP-01..03`. | CA review & update `params/FY2025-26.json`. |
| G-CGP-02 | H | `RETURN_INPUT_V1` v1.0 lacks `capital_gains_properties` schedule. | `from_return_input()` emits `CAPITAL_GAINS_PROPERTY_INPUT_MISSING` when `screening.capital_gains == true` without rows. | Add `cg_property_sales` in `RETURN_INPUT` v1.1. |
| G-CGP-03 | M | s.50C(1) first/second proviso (agreement-date SDV when advance paid non-cash) and s.50C(2) DVO valuation are not modelled separately; caller passes the effective SDV. | User must pick agreement vs registration SDV if applicable. | Add `sdv_on_agreement` + `non_cash_advance_paid` in M2. |
| G-CGP-04 | M | Inherited / gift / partition acquired properties (`s.49(1)` previous owner's date & cost + judicial indexation from previous owner's year vs holding-start year) are not flagged explicitly. | Caller must supply effective `acquisition_date` and `cost_of_acquisition`. | Add `s49_previous_owner_date` in M2. |
| G-CGP-05 | M | Co-ownership split (`ownership_share_percent`) and s.54/54EC/54F reinvestment exemptions are handled externally (`CG_EXEMPT_FY2526` for exemptions). | Caller passes taxpayer's own share; exemptions run downstream in `CG_EXEMPT_FY2526`. | Wire `CG_PROPERTY -> CG_EXEMPT -> CG`. |
| G-CGP-06 | L | `qa/namespaces.json` on `origin/main` predates 15-Dec-2026 prompt Section 3 (`CG_PROPERTY_FY2526` not yet listed there). | Unmodified `qa/verify_delivery.py` reports `NS_OUTSIDE` until `DEV-09` updates `namespaces.json`. | Lead/DEV-09 sync. |
| G-CGP-07 | L | Sandbox timings are NOT_REPRESENTATIVE of target deployment hardware. | Local sandbox only. | Benchmark on VM later. |
