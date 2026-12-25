# Taxpayer Browser Journeys (`docs/testing/browser/TAXPAYER_BROWSER_JOURNEYS.md`)

**Date:** `2026-12-24`  
**Results:** AutoCA **`27/27` PASS**, Slice 1 **`13/13` PASS** (`browser_e2e_slice1.py` `1/1 OK`, `autoca/tests/browser_qa.py` `32/32 OK`).

## 1. Journey A — New Taxpayer End-to-End
- **AutoCA (`8795`):** Loaded Studio -> clicked all `5` persona presets -> entered valid/boundary values -> ran Dual-Engine Cross-Check (`DUAL_ENGINE_MATCH_EXTENDED`, `independent_ca_approved=false`), `15-Node DAG Trace`, `Rule Catalog`, `Refresh Metrics` -> exported A4 HTML (`autoca-fy2025-26-a4.html`), Draft ITR JSON (`autoca-fy2025-26-itr-draft.json`), Comparison CSV (`autoca-fy2025-26-comparison.csv`) -> registered workspace -> saved return -> verified Vault (`ITR Draft` link) -> added & refreshed Loss Ledger lot (`₹45,000.00`) -> DPDP export -> erased account (`DELETE /api/v2/me/erase`). **`PASS`**.
- **Slice 1 (`8790`):** Quick Calc (`CALCULATED_UNAPPROVED`, `approved=false`) -> What-If (`Suggestion only, not professional advice`) -> registered `taxpayer_p33@example.invalid` -> Guided Wizard (`Haan/Nahi/Pata nahi`, local importer preview -> discard -> confirm, added Employer & HP rows, saved & ran -> `SCOPE_BLOCKED`, saved `FORM_16` doc metadata, exported HTML & JSON Blobs, loaded saved return, `Escape` canceled Archive confirm) -> Privacy Centre (grant/withdraw consent, export, erasure -> cancel `drq_...`) -> Pricing & CA Assist (`DECLINE` = `Rs 0.00`, `ACCEPT` = `Rs 598.00`, `ai_agent_fee=Rs 0.00`) -> logout wipe. **`PASS`**.

## 2. Journey B — Returning Taxpayer & Persistence
- Verified in `web/tests/browser_e2e_slice1.py` (`1/1 OK`, `19.173s`): full `driver.refresh()` reload, TOTP MFA re-login (`TOTP_REQUIRED` -> live RFC 6238 code), password change, reopen saved return with preserved `UNKNOWN` state and `FORM_16 v2` document status, compute run history export, and 2-step archive. **`PASS`**.

## 3. Journey C — Incomplete Taxpayer Case (`UNKNOWN` Never Zeroed)
- **Slice 1:** Clicking `Pata nahi` on deduction completeness & other unmodelled income sets `deduction_inventory_complete=false` & `fact_status.deductions=UNKNOWN` (verified both English and Hindi `tri-hint` text!). **`PASS`**.
- **AutoCA:** `pdf_text_paste_extracted` reports `confidence=MEDIUM, missing=9` and `"human confirmation required"` — zero silent zeroing. **`PASS`**.

## 4. Journey D — Unsupported / Ambiguous / Escalated Cases
- **Notice Doctor `s.148` & `143(1)` `₹5,00,000.00`:** Auto-escalates to `MANDATORY_CA` and drafts `CA_HANDOFF_BRIEF` (`DRAFT_NOT_LEGAL_ADVICE`). **`PASS`**.
- **Slice 1 `preset-scope-btn` (`₹50.75L`):** Triggers `SCOPE_BLOCKED` cleanly while keeping `approved=false`. **`PASS`**.
- **AutoCA `0.001%` persona & `PROMOTER_BUYBACK_FA2026`:** Escalates without fabricating CA sign-off (`0/30` golden & `0/12` ITR remain `PENDING`). **`PASS`**.
