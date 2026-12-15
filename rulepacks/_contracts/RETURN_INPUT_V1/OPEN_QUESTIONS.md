# OPEN QUESTIONS - RETURN_INPUT_V1

All items carry defaults in `return_input.schema.json` `x-parameters` with honest reading levels (`0` CA approvals so far).

## OQ-RI-01: Overlapping `interest` and `other_sources` interest fields
- **Unsure:** UI / golden inputs use `interest.{eligible_savings, eligible_bank_fd, nonqualifying_deposit}` while `HPOS_FY2526` uses `other_sources.{interest_savings, interest_deposits, interest_refund}`.
- **Option A (default taken):** Require both blocks and enforce `other_sources.interest_savings == interest.eligible_savings` and `other_sources.interest_deposits == interest.eligible_bank_fd + interest.nonqualifying_deposit` when confirmed (`INCONSISTENT_INTEREST` error otherwise).
- **Option B:** Keep `other_sources` optional and synthesize it purely inside the `S2` adapter.
- **Rupees impact:** Double-counting Rs `50,000.00` deposit interest at 30% marginal rate + 4% cess would overstate tax by Rs `15,600.00` (synthetic boundary check); Option A guarantees zero divergence (`0.00` Rs delta).
- **Who can settle:** Team Lead / S2 assembler review.

## OQ-RI-02: Statutory due dates & belated filing (`R16`) enforcement on `return_type == "UNKNOWN"`
- **Unsure:** Under ITA 1961 s.139(1)/139(4) (`MEMORY_ONLY`), a belated AY 2026-27 return filed after 31 Jul 2026 (non-audit) up to 31 Dec 2026 affects regime choice and loss carry-forward; golden arithmetic cases (`tds_advance_tax_and_filing_interest == "NOT_IN_THIS_ARITHMETIC_CASE"`) carry no filing date.
- **Option A (default taken):** Emit `BELATED_REGIME_CHOICE_NEEDS_CA` warning only when `return_type == "BELATED"` (or `filing_date > due_date` if dates are given), and emit `INCOMPLETE_FACTS` / `FILING_CONTEXT_UNKNOWN` info/warning when `return_type == "UNKNOWN"`.
- **Option B:** Treat `"UNKNOWN"` identically to `"BELATED"` and suppress old-vs-new savings comparison unconditionally.
- **Rupees impact:** Example on a `G25`-scale mixed deduction case: regime comparison shows vs suppresses old/new difference (`> Rs 0.00`); legal treatment requires independent CA verification (`MASTER_PROMPT` R16).
- **Who can settle:** Independent Chartered Accountant.

## OQ-RI-03: Interaction of `DEDVIA` `chapter_via` rich claims and simple flat deduction amounts
- **Unsure:** Golden cases only populate flat `"80C"`, `"80D"`, `"80CCD_1B"`, whereas `DEDVIA_FY2526` expects rich proof flags (`HAVE`/`MISSING`/`UNKNOWN`), `80D` parent age flags, and itemized donations (`80G`).
- **Option A (default taken):** Make `"80C"`, `"80D"`, `"80CCD_1B"` required flat summary inputs and `"chapter_via"` an optional structured override block validated for consistency (`INCONSISTENT_DEDUCTION` when both disagree).
- **Option B:** Require full `DEDVIA` structured payload from every caller.
- **Rupees impact:** In `DEDVIA_FY2526` (`G-17`), default `proof = "UNKNOWN"` yields `supportable = Rs 0.00` vs claimed `Rs 1,50,000.00` under `80C` (tax impact up to Rs `46,800.00` at 30% + 4% cess in OLD regime unless proof status is gathered by UI/adapter).
- **Who can settle:** CA + S2 adapter design review.
