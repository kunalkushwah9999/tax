# Gaps - RETURN_INPUT_V1 (Step 4 Gap-Check)

Status: DRAFT_UNAPPROVED
Reviewed as: hostile reviewer, CA, ordinary taxpayer on a cheap phone, founder running solo.

| ID | Sev | Seen by | Gap | Next step |
|---|---|---|---|---|
| `G-RI-01` | H | CA | `RETURN_INPUT_V1` is not yet wired into `DEDVIA`, `SETOFF`, `HPOS`, or `LIABILITY` adapters (`S2`), and `from_golden_case()` sets `filing.return_type = "UNKNOWN"` / `credits.* = null` for arithmetic golden cases (0 of 30 independent CA reviews done; status unapproved). | Build `S1.4` (`ASSEMBLER_IO_V1`) and `S2` adapters cleanly (`OPEN_QUESTIONS` `OQ-RI-02`/`03`). |
| `G-RI-02` | M | CA / Hostile | Statutory references in `x-parameters` (`ITA 1961 s.2(31), s.6, s.115BAC(1A), s.139`) carry `NEEDS_VERIFICATION` / `MEMORY_ONLY`; `ITA 2025` parameters stay `UNMAPPED` until official AY 2027-28 schemas publish. | Verify against official text in `S3`/`S7` and fill `ITA_2025` when published. |
| `G-RI-03` | M | Ordinary taxpayer | Explicit `15` required blocks and `19` screening booleans would overwhelm a taxpayer if rendered verbatim; progressive UI defaults are UI's responsibility (`S6`). | Map wizard questions cleanly in `S6` (`SC05`) while populating complete strict JSON under the hood. |
| `G-RI-04` | M | CA | Stage B packs (`CG`, `LOTMATCH`, `PRES`, `DOCCHK`, `NOTICE`) need additional input blocks beyond Stage A `screening` + `unmodelled_income`. | Extend cleanly via additive schema bump (`RETURN_INPUT_V1_1` or `V2`) when Stage B arrives (`S9`). |
| `G-RI-05` | L | Founder-ops | Standalone `RETURN_INPUT_V1` tests depend on `taxdesk/golden_cases_v0.json` via repo root / cwd lookup (`test_all_30_golden_cases_convert_and_validate`). | Pass repo cwd in `check_mutations.py` and keep `taxdesk/` read-only. |
