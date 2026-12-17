# ESOP_RSU_FY2526 - GAPS

- `G-ESOP-01` (**H**): Bare-Act / Rule 3(8)-(9) PDFs not opened directly (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`).
- `G-ESOP-02` (**H**): `RETURN_INPUT_V1` v1.0 lacks ESOP allotment and sale schedules; `deferred_esop_tax` triggers fail-closed `STARTUP_DEFERRAL_NOT_MODELLED`.
- `G-ESOP-03` (**M**): Eligible 80-IAC startup ESOP tax deferral (`s.17(2)(vi)` proviso & `s.192(1C)`) is out of scope (`STARTUP_DEFERRAL_NOT_MODELLED`).
- `G-ESOP-04` (**M**): Rule 115 SBI TTBR USD-to-INR conversion on foreign RSUs and Schedule FA / Form 67 FTC relief are outside this pack (`FOREIGN_CURRENCY_NOT_MODELLED`).
- `G-ESOP-05` (**M**): Cross-pack Rs 1,25,000 `s.112A` sharing with direct equity sales (`CG_FY2526`) requires upstream orchestrator disabling local 112A exemption (`apply_112a_exemption=False`) before summation.
- `G-ESOP-06` (**L**): `qa/namespaces.json` on `origin/main` predates `ESOP_RSU_FY2526`.
