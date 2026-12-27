# WP F06 — Official ITR JSON Schema Mapping Plan (`DRAFT_UNAPPROVED`)

Status: **`BLOCKED_BY_EXTERNAL_DEPENDENCY`** (`H-2` — official CBDT AY 2026-27 / TY 2026-27 utility `schema.zip` files are NOT present in this repo; `official_utility_verified` remains `false`).

## Files Founder Must Place (Human Item `H-2`)
Download from `https://www.incometax.gov.in` -> Downloads -> Income Tax Returns -> JSON Schema:
- `ITR-1_AY2026-27_Schema.json` (`SAHAJ`, `<= ₹50L`)
- `ITR-2_AY2026-27_Schema.json` (Capital gains / multi-HP / foreign assets)
- `ITR-3_AY2026-27_Schema.json` (Business / F&O / regular books)
- `ITR-4_AY2026-27_Schema.json` (`SUGAM`, presumptive `44AD`/`44ADA`/`44AE`)

## Mapping Skeleton (`COMPUTE_RESULT_V1` -> Draft ITR Export)
- `taxpayer` -> `PartA_GEN1` (placeholder PAN only in tests; real PAN never logged/stored unmasked).
- `heads.salary` -> `ScheduleS` (`SALPERQ`/`SALEXEMP`).
- `heads.house_property` -> `ScheduleHP` (`HPOS`).
- `heads.capital_gains` -> `ScheduleCG` / `ScheduleVDA` (`WP A09`).
- `heads.business_profession` -> `ScheduleBP` (`WP A10` / `B14`).
- `heads.other_sources` -> `ScheduleOS` (`HPOS` / `OSRC`).
- `deductions` -> `ScheduleVIA` (`DEDVIA`).
- `compliance_234` -> `PartB_TTI` (`WP A11`).
- Every exported file MUST carry `"draft_only": true` and `DRAFT` banner (`H1`); zero e-filing upload code.
