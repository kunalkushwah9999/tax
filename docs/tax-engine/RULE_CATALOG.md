# Statutory Rule Catalog (`docs/tax-engine/RULE_CATALOG.md`)

Status: `DRAFT_UNAPPROVED` — rule parameters live in versioned JSON configurations separated from engine code. **No rule is marked CA-approved or primary-text verified here unless actually backed by repo verification records.**

## Configuration Sources (In Repository)
- `autoca/cpp_engine/params_fy2526.json` — FY 2025-26 / AY 2026-27 (Income-tax Act, 1961)
- `autoca/cpp_engine/params_ty2627.json` — TY 2026-27 (Income-tax Act, 2025 — provisional mappings marked `NEEDS_VERIFICATION`)
- `rulepacks/{SALPERQ,SALEXEMP,HPOS,SETOFF,DEDVIA,LIABILITY,ASSEMBLER}_FY2526/rules.json` — Modular FY 2025-26 rulepack definitions

## Core FY 2025-26 Provisions Mapped in Versioned Config
| Rule Area | ITA 1961 | ITA 2025 Mapping | Config Location | Reading / Approval Level |
|---|---|---|---|---|
| New / Default Regime Slabs | s.115BAC | s.202 | `params_fy2526.json:slabs.new`, `LIABILITY_FY2526/rules.json` | `SECONDARY_SOURCE` / `DRAFT_UNAPPROVED` |
| Standard Deduction (Salary) | s.16(ia) | s.19 | `params_fy2526.json:salary`, `SALEXEMP_FY2526/rules.json` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| HRA Exemption | s.10(13A) | Schedule II | `params_fy2526.json:salary`, `SALEXEMP_FY2526/rules.json` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| House Property Interest | s.24(b) | s.22 | `params_fy2526.json:house_property`, `HPOS_FY2526/rules.json` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| Chapter VI-A Deductions | s.80C/D/CCD(1B)/(2)/TTA/TTB | — | `params_fy2526.json:deductions`, `DEDVIA_FY2526/rules.json` | `SECONDARY_SOURCE` / `DRAFT_UNAPPROVED` |
| Rebate u/s 87A & Marginal Relief | s.87A | s.156 | `params_fy2526.json`, `LIABILITY_FY2526/rules.json` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| Presumptive Business/Profession | s.44AD / 44ADA | s.58 | `params_fy2526.json:business` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| Capital Gains & VDA | s.111A / 112 / 112A / 115BBH | s.196 / 197 / 198 / 194 | `params_fy2526.json:capital_gains` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| Total Income & Tax Rounding | s.288A / s.288B | s.516 / s.517 | `params_fy2526.json`, `LIABILITY_FY2526/rules.json` | `SECONDARY_SOURCE` / `NEEDS_VERIFICATION` |
| Interest & Late Fee | s.234A/B/C/F | s.423–428 | `params_fy2526.json` | `NEEDS_VERIFICATION` / `DRAFT_UNAPPROVED` |
| Updated Return Window (FA 2025) | s.139(8A) / s.140B | — | `autoca/backend/planners.py` | `DRAFT_ESTIMATE` (48-month window; rejects negative tax/refund) |
| Cost Inflation Index FY 2025-26 | CII `376` | — | `params_fy2526.json:capital_gains.cii_fy2526` | `SECONDARY_SOURCE` (`CBDT Notification No. 70/2025 dated 2025-07-01` recorded in config) |

## Period-Selection Rule
- Tax Act selection is driven **strictly by the income period** (`FY2025-26` -> `ITA_1961`, `TY2026-27` -> `ITA_2025`), never by the server's wall-clock date.
- Provision mappings from ITA 1961 to ITA 2025 are **not** assumed legally identical without independent statutory verification against official Gazette/CBDT texts.
