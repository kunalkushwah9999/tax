# Official CBDT ITR JSON Schemas & ERI Integration Status (Blocker 2 / FUTURE-08)

**Status:** `PARTIAL` (local draft-schedule validator & fail-closed preflight hardened; **live filing and official CBDT schema certification are `BLOCKED`**).
**Retrieval Date:** `2026-12-24`
**Claims:** `official_cbdt_schema=false`, `eri_licensed=false`, `filing_ready=false`, `approved=false`.

## 1. Authoritative Official Sources Checked

| Period / Act | Official Source Entrypoint | What Was Retrieved | Missing External Artifact |
|---|---|---|---|
| FY 2025-26 / AY 2026-27 (Income-tax Act, 1961) | `https://www.incometax.gov.in/iec/taxgenie/app/downloads/income-tax-returns.html` (Income Tax e-Filing Portal - Downloads -> AY 2026-27) | Portal download page reference confirming ITR-1..4 `Schema.zip`, Schema Change Document, Validations PDF, and Common Offline Utility are hosted on the official e-Filing portal. | Downloaded official `Schema.zip` files, exact revision version strings, field-level JSON Schema diffs, and SHA-256 checksums (not present in this local repo/sandbox). |
| Tax Year 2026-27 onward (Income-tax Act, 2025) | `https://www.incometaxindia.gov.in` (Tax Laws & Rules -> Notifications / Income-tax Rules, 2026) and `https://www.incometax.gov.in` Downloads | Official portal reference only. | Final notified ITR return forms, official JSON schemas, exact section-level validation rules, and utility packages for Tax Year 2026-27. |

No third-party or fabricated schema URL, version number, checksum, or ERI credential is recorded in this repository.

## 2. Current Implementation vs Official Schema Gap

| Component | Current Path | Current Behavior | Gap vs Official CBDT e-Filing |
|---|---|---|---|
| Draft schedule JSON | `autoca/backend/planners.py:build_draft_itr_schedule_json` | Emits internal schedule mapping with `schema_status="DRAFT_NOT_OFFICIAL_ITD_SCHEMA"` and `claims` all `false`. | Internal field names (`Schedule_S`, `PartB_TTI`, etc.) are NOT certified against official CBDT `Schema.zip` JSON Schema definitions. |
| Draft schema validator | `autoca/backend/eri_adapter.py:validate_draft_itr_schedule_schema` | Strict fail-closed structural check: exact top-level and schedule key sets, `schema_status`, all-`false` `claims`, supported period/form (`FY2025-26`/`TY2026-27`, `ITR-1..4`), finite non-bool decimal strings, and `s.288A`/`s.288B` mod-10 checks. | Validates TaxDesk's internal draft contract only; does NOT validate against official CBDT JSON Schema Draft 04/07/2020 specs or official validation PDFs. |
| Preflight validator | `autoca/backend/eri_adapter.py:validate_itr_preflight` | Blocks invalid PAN, Aadhaar link, IFSC, bank account, mod-10 rounding, missing Form 3CD / 10-IEA / 10E / 67, unsupported periods/forms, and CA escalation triggers. | No live PAN/Aadhaar/bank pre-validation API, no official prefill JSON import certification. |
| ERI provider adapter | `autoca/backend/eri_adapter.py:MockEriSandbox` | Offline mock returning `SANDBOX_NOT_OFFICIAL_CBDT` and `official_filing=false`; validates draft schema before issuing mock ACK. | Real CBDT e-Return Intermediary (ERI) Type-1/Type-2/Type-3 registration, DSC/mTLS credentials, live API contract, and e-verification integration are absent. |

## 3. Hard Blockers Before Live e-Filing

1. Download and pin official CBDT AY 2026-27 `Schema.zip` (ITR-1..4) and record exact version, publication date, URL, and SHA-256 checksums.
2. Repeat for Tax Year 2026-27 once Income-tax Act, 2025 return schemas and rules are officially notified and archived.
3. Build official-schema translators and run official ITD JSON validation checks against synthetic returns (never upload `DRAFT_NOT_OFFICIAL_ITD_SCHEMA`).
4. Obtain authorized CBDT ERI registration, legal agreements, DSC/API credentials, and practicing CA sign-off (`0/30` golden, `0/12` ITR).
5. Live filing remains strictly disabled (`filing_ready=false`, `eri_licensed=false`) until all items above are independently verified.
