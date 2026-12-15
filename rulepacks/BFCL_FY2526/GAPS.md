# BFCL_FY2526 - GAPS

- `G-BFCL-01` (**H**): Bare-Act PDFs of `s.74`, `s.80`, `s.139(1)`, `s.115BBH` were not opened directly (`OFFICIAL_SUMMARY_READ` via `incometaxindia.gov.in` summaries; `RD-BFCL-01..03` rated `MEMORY_ONLY`/`NEEDS_VERIFICATION`); `ITA_2025` citations marked `UNMAPPED`. CA review required before any approval flag can change.
- `G-BFCL-02` (**H**): `RETURN_INPUT_V1` v1.0 lacks a brought-forward capital loss schedule array (`brought_forward_losses` is only a boolean screening flag), so `from_return_input` must block with `BROUGHT_FORWARD_LEDGER_MISSING` when brought-forward losses are flagged.
- `G-BFCL-03` (**M**): Pipeline interaction between `s.112A` Rs 1,25,000 exemption threshold and BFCL absorption ordering (whether BF `LTCL`/`STCL` reduces `LTCG_112A` before or after the Rs 1,25,000 exemption check) depends on upstream `CG_FY2526` output convention; currently `BFCL_FY2526` treats input `LTCG_112A` as net gain available for set-off.
- `G-BFCL-04` (**M**): Updated returns u/s `139(8A)` (which cannot create/increase loss carry-forward) and partial rectification/appeal adjustments altering prior-year absorbed amounts are not modelled as separate workflows (`filing_timeliness` accepts only `ON_TIME`, `BELATED`, `CONDONED_119_2B`, `UNKNOWN`).
- `G-BFCL-05` (**L**): Co-ownership / clubbing (`s.64`) and HUF/firm/company entities are excluded (`INDIVIDUAL` only).
- `G-BFCL-06` (**L**): `qa/namespaces.json` on `origin/main` predates the 15-Dec-2026 DEV-02 prompt and does not yet list `BFCL_FY2526`; prompt Section 3 governs per Section 13 precedence rule.
