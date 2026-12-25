# Complexity & Automation Coverage Matrix (`docs/tax-engine/COMPLEXITY_MATRIX.md`)

Status: `DRAFT_UNAPPROVED` — **0/30** golden & **0/12** ITR cases have independent CA sign-off.

| Scenario / Complexity Class | Path A (C++20 `__int128`) | Path B (Python `Decimal` Rulepacks) | Dual-Engine Cross-Check | Current Case State / Policy |
|---|---|---|---|---|
| Single-employer salaried + bank interest (FY 2025-26) | Supported | Supported (M1) | **Yes** (`DUAL_ENGINE_MATCH`) | `VERIFIED_AUTOMATED` (still `independent_ca_approved=false`) |
| Multi-employer salary + HRA + PT + 80C/80D/80CCD(1B) | Supported | Supported (M1) | **Yes** (reorder-invariant) | `VERIFIED_AUTOMATED` |
| Age boundaries (59/60, 79/80 on 31 Mar / 1 Apr) | Supported | Supported (M1) | **Yes** (150-case diff fuzz) | `VERIFIED_AUTOMATED` |
| 87A rebate cliff & marginal relief (FY 2025-26) | Supported | Supported (M1) | **Yes** (G01..G24, G30 + fuzz) | `VERIFIED_AUTOMATED` |
| House property (self-occupied / let-out) | Supported | Supported (HPOS M1) | **Yes** (when `RETURN_INPUT_V1` mapped) | `VERIFIED_AUTOMATED` |
| Surcharge > Rs 50,00,000 (e.g. G25) | Supported | **Blocked** (`SURCHARGE_RANGE_NOT_IN_M1`) | No (single-engine only) | `CALCULATED_UNAPPROVED` (`PATH_B_SCOPE_BLOCKED`) |
| Capital gains (111A / 112 / 112A / pre-2024 property) | Supported | **Blocked** (`PRODUCT_SCOPE_UNSUPPORTED`) | No | `CALCULATED_UNAPPROVED` |
| Presumptive 44AD/44ADA, F&O, Intraday, VDA (115BBH) | Supported | **Blocked** | No | `CALCULATED_UNAPPROVED` |
| Tax Year 2026-27 (`ITA_2025`) | Provisional | Not implemented in M1 | No (`SCOPE_OUTSIDE_PATH_B`) | `CALCULATED_UNAPPROVED` |
| Non-ROR / NRI / Foreign Assets / Schedule FA | Flagged | **Blocked** (`RESIDENCY_NOT_SUPPORTED`) | No | `CA_REVIEW_REQUIRED` |
| Company director / unlisted equity (G28) | Flagged | **Blocked** (`ITR1_INELIGIBLE`) | No | `CA_REVIEW_REQUIRED` / `PATH_B_SCOPE_BLOCKED` |
| Missing/UNKNOWN core completeness (G29) | Refused zeroing | **Blocked** (`INFORMATION_REQUIRED`) | N/A | `DATA_INCOMPLETE` -> `CA_REVIEW_REQUIRED` |
| High-demand notices (>= Rs 2L), s.143(2)/148/132 | Triage & CA brief | N/A | N/A | `CA_REVIEW_REQUIRED` (`MANDATORY_CA`) |
| Tax audit u/s 44AB (Form 3CD) / Form 10E / 67 / 10-IEA | Blocked in ERI pre-flight | N/A | N/A | `CA_REVIEW_REQUIRED` / `BLOCKED` |
| Scanned image PDF OCR | Returns `OCR_REQUIRED_SCANNED_PDF` | N/A | N/A | `FUTURE-09` (human confirmation required) |
