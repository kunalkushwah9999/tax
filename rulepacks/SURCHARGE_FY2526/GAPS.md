# SURCHARGE_FY2526 - GAPS

- `G-SUR-01` (**H**): Bare Finance Act PDF / First Schedule text not directly opened (`OFFICIAL_SUMMARY_READ` for slabs/15%/25% cap; `SECONDARY_SOURCE` / `NEEDS_VERIFICATION` for `RD-SUR-01..02`). Needs CA sign-off.
- `G-SUR-02` (**H**): Standalone calls without `tax_at_thresholds` cannot know exact basic-tax slab breakdown below `50L` if deductions/slabs mixed special rates; `LIABILITY_FY2526` passes exact `tax_at_thresholds` when integrated.
- `G-SUR-03` (**M**): `RETURN_INPUT_V1` v1.0 carries income screening flags, not upstream tax amounts (`UPSTREAM_TAX_INPUT_MISSING`).
- `G-SUR-04` (**M**): Marginal relief interaction when `capped_15_income` pushes `total_income` past `2Cr`/`5Cr` while `TI_excl_capped` later crosses `2Cr` simultaneously (`OQ-SUR-03`).
- `G-SUR-05` (**L**): Non-individual surcharge bands (HUF/AOP/domestic companies) excluded.
- `G-SUR-06` (**L**): `qa/namespaces.json` on `origin/main` predates 15-Dec-2026 DEV-04 prompt list.
