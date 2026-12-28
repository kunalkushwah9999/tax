# WP F01 — Income-tax Act, 2025 & Tax Year 2026-27 Delta Analysis

Status: `DRAFT_UNAPPROVED` (research notes from official portal summaries on 2026-12-27; **NOT** `PRIMARY_TEXT_READ` — bare Gazette PDF not opened in this session; legal/CA confirmation required before enabling `TY2026-27` in `integration/engine/period_registry.py`).

## Transition Rule
- **FY 2025-26 / AY 2026-27:** Governed strictly by **Income-tax Act, 1961** (preserved via repeals & savings clause, `ITA 2025 s.536`).
- **Tax Year 2026-27 onward:** Governed by **Income-tax Act, 2025** (in force **1 April 2026**, 536 sections, 23 chapters, 16 schedules) and Income-tax Rules, 2026.

## Section Map (`ITA 1961` -> `ITA 2025`)

| Provision | ITA 1961 | ITA 2025 | Reading Level | Notes |
|---|---|---|---|---|
| Short title / commencement | s.1 | s.1 | `OFFICIAL_SUMMARY_READ` | Commences 1 April 2026 (`incometaxindia.gov.in`, 2026-12-27) |
| Tax Year definition | PY/AY (s.2(9), s.3) | s.3 | `OFFICIAL_SUMMARY_READ` | Unified "Tax Year" replaces PY/AY split |
| Charge of income tax | s.4 | s.4 | `OFFICIAL_SUMMARY_READ` | Basis of charge |
| Scope of total income & residence | ss.5–6 | ss.5–6 | `OFFICIAL_SUMMARY_READ` | Global vs domestic incidence |
| Heads of income | s.14 | s.13 | `OFFICIAL_SUMMARY_READ` | Five heads |
| Salaries | ss.15–17 | ss.15–18 | `OFFICIAL_SUMMARY_READ` | Standard deduction & perquisites |
| House property | ss.22–27 | ss.20–25 | `OFFICIAL_SUMMARY_READ` | Annual value & deductions |
| Business/profession | ss.28–44D | s.26+ | `NEEDS_VERIFICATION` | Exact sub-section map requires bare Act PDF |
| Rebate (87A equivalent) | s.87A | s.156 | `SECONDARY_SOURCE` | Exact marginal relief wording pending Gazette read |
| Repeals & savings | s.297 | s.536 | `OFFICIAL_SUMMARY_READ` | Saves FY 2025-26 and earlier assessments |

## Engine Gate (`ADR-018`)
`TY2026-27` stays strictly **`SCOPE_BLOCKED` (`PERIOD_NOT_ENABLED_PENDING_F01`)** inside `integration/engine/period_registry.py` until bare Act PDFs & Rules 2026 forms are read at `PRIMARY_TEXT_READ` and the Team Lead marks `F01` `VERIFIED`.

## Sources (accessed 2026-12-27)
- `https://www.incometaxindia.gov.in` (Income Tax Act 2025 transition page & FAQs — `OFFICIAL_SUMMARY_READ`)
- `https://www.incometax.gov.in` (Tax Year mapping overview — `OFFICIAL_SUMMARY_READ`)
- `https://prsindia.org` (Bill summary cross-check — `SECONDARY_SOURCE`)
