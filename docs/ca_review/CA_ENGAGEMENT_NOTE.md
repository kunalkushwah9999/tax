# Independent CA Review Engagement Note (TaxDesk - Stage A)

Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently reviewed).  
Repository Rule: Never commit the reviewer's real name, phone, email, or ICAI membership number into this public git repository. Store signed engagement records privately outside `<repo>`.

## 1. Purpose of Engagement

Engage an **independent practising Chartered Accountant** (not the founder, not an employee, no financial interest in TaxDesk) to independently verify TaxDesk's FY 2025-26 (AY 2026-27) income-tax logic for resident individuals under the Income-tax Act, 1961, plus review TaxDesk's unverified statutory parameter assumptions (`MEMORY_ONLY` / `NEEDS_VERIFICATION`) and open `ADR-011` ordering questions.

## 2. Scope for the CA

1. **Priority Parameter & ADR-011 Review (`ca_summary.html`):**
   - Review every parameter flagged `MEMORY_ONLY` or `NEEDS_VERIFICATION` (exemptions, deductions, set-off limits, slab/rebate/cess parameters) against official Income-tax Act 1961 / Finance Act 2025 text.
   - Give written ruling on each open `ADR-011` ordering question (`DEDVIA` `RD-01..RD-05`, `SETOFF` `Q1..Q5`, `G30` incomplete deductions, `R16` belated return rules).
2. **30 Golden Arithmetic Cases (`ca_golden_cases.csv` / `.html`):**
   - Note: For strict blind testing (`reviewer_cases_v1.json` / `golden_cases_v0.json`), compute your expected figures from the raw inputs FIRST where possible before inspecting TaxDesk's draft column, or verify row-by-row with independent workings and mark `ca_verdict` = `AGREE`, `DISAGREE`, or `UNSURE`, `ca_number` (your own rupee total), `ca_name`, `ca_membership_number`, `ca_date` (`YYYY-MM-DD`), and `ca_comment`.
3. **12 ITR-Form Eligibility Cases (`ca_itr_cases.csv` / `.html`):**
   - Review `F01..F12` eligibility across `ITR-1..ITR-4` under AY 2026-27 official CBDT form instructions (see also `taxdesk/itr_forms/review_forms.py packet` for inputs-only blind worksheets).

## 3. Commercial Terms (Founder to Fill Outside Public Repo)

- **Agreed Scope:** `[BLANK - FOUNDER TO CONFIRM]`
- **Expected Turnaround Time:** `[BLANK - FOUNDER TO CONFIRM]`
- **Fee Range / Honorarium (INR):** `[BLANK - DO NOT GUESS; AGREE DIRECTLY WITH CA]`
- **Deliverable Format Requested from CA:** Filled `ca_golden_cases.csv` and `ca_itr_cases.csv` (or signed computation sheet) plus written notes on `OPEN_QUESTIONS.md`.

## 4. What the Founder Sends to the CA (cmd.exe Commands)

1. Generate deterministic review packet outside the tracked git tree:
   `python -I -B docs\ca_review\generate_packet.py --out ..\ca_packet --date YYYY-MM-DD`
2. Send `ca_summary.html`, `ca_golden_cases.html`, `ca_golden_cases.csv`, `ca_itr_cases.html`, `ca_itr_cases.csv`, and (for blind expectation collection) inputs-only packets via `python -I -B taxdesk\itr_forms\review_forms.py packet --out ..\blind_itr`.

## 5. Recording Results Safely After CA Replies

1. Save returned CSVs privately (outside git) and verify completeness:
   `python -I -B docs\ca_review\verify_review.py --golden <path>\ca_golden_cases.csv --itr <path>\ca_itr_cases.csv`
2. Never edit `taxdesk/golden_cases_v0.json` or set `claims.approved = true` automatically. Disagreements (`DISAGREE`) are bugs/open questions to resolve, never hidden.
