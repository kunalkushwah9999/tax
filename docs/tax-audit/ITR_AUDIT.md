# ITR Draft Export & Pre-Flight Validation Audit (Phase 24)

**Status:** `PROTOTYPE_ONLY` / `DRAFT_NOT_OFFICIAL_ITD_SCHEMA`  
**Live CBDT E-Filing:** **DISABLED** (`official_cbdt_schema: false`, `filing_ready: false`, `eri_licensed: false`).  
**Practicing CA ITR Sign-Off:** `0/12` (`taxdesk/itr_forms/review_forms.py check --no-java` confirmed `independent_review_complete: false`).

## Test Evidence (`audit_tax_domains_p24.py` — 300 Cases)

| Slice | Cases | Passed | Failed | Checks Verified |
| --- | ---: | ---: | ---: | --- |
| Draft schedule arithmetic & invariants (`POST /api/v2/export/itr-draft`) | 160 | 160 | 0 | `Schedule_S + Schedule_HP + Schedule_BP + Schedule_CG(gross) + Schedule_OS == PartB_TI.gross_total_income`; statutory `s.288A` (`GTI - s.112A_exempt - VIA`, paise truncated then rounded to ₹10); statutory `s.288B` (`slab + special - 87A - MR + surcharge + cess`, paise truncated then rounded to ₹10); `claims` strictly all-`false` |
| Pre-flight blocker matrix (`POST /api/v2/eri/preflight`) | 80 | 80 | 0 | Invalid PAN, missing Aadhaar-PAN link (`Rule 114AAA`), string `"true"` non-bypass, bad IFSC/account, missing Form `3CD` (`s.44AB`), missing Form `10E` (`s.89(1)`), missing Form `67` (`FTC`), string `"true"` bypass blocked on `form_67_filed`, `MockEriSandbox` returns `official_filing: false` |
| Direct schema tamper fuzzing (`validate_draft_itr_schedule_schema`) | 60 | 60 | 0 | Rejects `claims.approved: true`, injected extra top-level keys, non-multiple-of-10 `s.288A`/`s.288B`, unsupported period (`FY2099-00`), unsupported form (`ITR-7`) |

## Key Audit Observations

1. **Schedule invariant subtlety confirmed:** `PartB_TI.gross_total_income` reports gross `ltcg_112A` (matching standard Indian ITR Part B-TI layout), while `total_income_rounded_288A` excludes the exempt ₹1,25,000 `s.112A` slice (`ltcg_112A_gross - ltcg_112A_taxable_above_1_25L`).
2. **Rounding accuracy confirmed:** 8 draft cases initially appeared to differ (`163304.96 -> 163300.00`, `523214.95 -> 523210.00`, `722984.81 -> 722980.00`, `646304.88 -> 646300.00`, `661324.56 -> 661320.00`, etc.) because the test oracle rounded paise to nearest rupee before rounding to ₹10. Inspecting `tax_engine.cpp:70-89` confirmed the engine correctly follows statutory `s.288A`/`s.288B` (truncate paise first, then `>=5` up).
3. **Compliance calendar label note (`autoca/backend/practice_v8.py:21`):** Entry `"{yr}-07-31"` labeled `"Prior Year Non-Audit ITR Due Date"` is clear for `FY2025-26` (`2025-07-31`), though for `TY2026-27` (`2026-07-31`) the prior period is `FY2025-26` under `ITA_1961` rather than `ITA_2025`. Logged as low-priority doc cleanup (`BUG-P24-10`).
4. **External blocker:** Official CBDT ITR-1..4 `Schema.zip` files and checksums for `FY2025-26` / `AY2026-27` and `TY2026-27` plus licensed ERI credentials are NOT present in this repo. Do NOT upload draft JSON to `eportal.incometax.gov.in`.
