# OPEN_QUESTIONS - LIABILITY_FY2526 (milestone M1 core)

Numbered; each gives the rule id, what is unsure, the two readings, which one the code uses, and who could settle it. Nothing here is a legal conclusion and nothing has been approved.

**1. R-LIAB-04 / R-LIAB-08 / R-LIAB-09 - are the 87A limits and the slabs applied to the rounded total income?**
Section 288A ends: the rounded amount "shall be deemed to be the total income of the assessee for the purposes of this Act" (read in full). Readings: (A) all later steps use the rounded figure (code); (B) the rebate limit is tested on the unrounded figure. Golden cases G05 and G06 (gross 1275004 / 1275005, total income 1200004 / 1200005) decide on this: under A they give nil and a marginal-relief result. Settles: CA.

**2. R-LIAB-13 - what exactly is rounded under 288B, and when?**
The text (read in full) says "any amount payable, and the amount of refund due". Readings: (A) round the whole tax liability once, after cess, and the net payable again after credits in COMPLIANCE (code rounds the liability here, as the Team Lead's output contract names `tax_liability_rounded`); (B) round only the net payable or refund after credits. The Income Tax Department page and CBDT Circular 49 (excerpts only) speak of rounding the total tax payable, not each head. Two-stage rounding can differ from single-stage by up to 5 rupees. Settles: CA / official page.

**3. R-LIAB-09 - marginal relief at the new-regime rebate edge.**
Implemented from the 87A first proviso, clause (b): relief = slab tax minus the income above 12 lakh, before cess, on the rounded total income. Sources are excerpts of the Act page and the Finance Bill 2025 clause 20 (status OFFICIAL_SUMMARY_READ; the Act page is blocked to automated fetch). Reading B: relief is measured after cess. Code uses A. Settles: CA / full text.

**4. R-LIAB-10 - no marginal relief in the old regime at 5 lakh.**
The official summary names marginal relief only for the new regime; at 5 lakh plus ten rupees the old-regime rebate disappears completely (tax 12502.00 against 0.00). Reading B: some relief exists. Code uses A (no relief). Settles: CA.

**5. R-LIAB-05 - age category rule.**
(a) Attainment on the day before the birthday is the Team Lead's assumption for G19-G22 (SECONDARY_SOURCE); (b) the official summary defines senior as "60 years or more but less than 80 years at any time during the previous year" and super senior as "80 years or more at any time during the previous year"; code gives SUPER_SENIOR priority for a person who turns 80 during the year. Same open points as ICI_0_1 questions 2-4. Settles: CA / official page.

**6. Vector inputs for G01-G30 - standard deduction, 80TTA, 80TTB (outside LIABILITY).**
Standard deduction 75000 (new) and 50000 (old), 80TTA up to 10000 on savings interest of non-seniors only, 80TTB up to 50000 on deposit interest of seniors are from memory (MEMORY_ONLY); the Team Lead's golden purposes are consistent with them (G04, G11, G15, G17, G18). They only fill the `input` of regression vectors; LIABILITY never computes them. Settles: DEV-01 pack / CA. See QUESTION Q-002.

**7. G24 and G25 - total income exactly 50 lakh and 50 lakh plus ten.**
Surcharge applies when total income exceeds 50 lakh; the code computes at exactly 5000000.00 and blocks above (G24 computed, G25 blocked). The page says "Rs. 50 Lakhs to Rs. 1 Crore" without saying whether 50 lakh itself is included; the marginal-relief text says "exceeds Rs. 50 lakh". Settles: CA.

**8. G27 - the 112A bucket.**
LIABILITY blocks any non-zero special-rate bucket in M1. Under ICI the 112A amount is the figure after the 1.25 lakh exemption, so a real producer would hand over 0.00 for a 5000.00 gain and the document would be computed. The vector uses 5000.00 only to test the block. Settles: Team Lead with DEV-02.

**9. G28 - company director.**
Being a company director excludes ITR-1; it does not change the arithmetic. LIABILITY computes G28 (new regime, 825000 total income, tax 22500, rebate 22500, liability 0.00); the product layer must block the form. This differs from the Team Lead's hint that G24-G30 should be blocked. Settles: Team Lead.

**10. G29 and G30 - unknown values.**
An unknown interest amount (G29) or unknown deductions (G30) cannot be written as ICI money, so the pack rejects the input with PackInputError (BAD_MONEY) instead of returning a result. The existing engine may return a status such as INCOMPLETE; that would be a difference to record, not a defect to hide. Settles: Team Lead.

**11. R-LIAB-03 - deductions larger than gross total income.**
Code clamps total income at zero and raises the warning DEDUCTIONS_EXCEED_GROSS_TOTAL_INCOME (basis: section 80A(2) from memory). Reading B: reject the input. Settles: CA / DEV-01.

**12. R-LIAB-01 - SINGLE documents.**
The task text speaks of both regimes; this pack also accepts an ICI SINGLE document and then computes only that regime, with `regime_comparison` null. This is how the golden cases that name one regime are expressed. Settles: Team Lead.

**13. R-LIAB-06 - new-regime table.**
Rows 1-4 come from the Income Tax Department Tax Rates page (AY 2026-27), rows 5-7 from an excerpt of section 115BAC(1A) as amended by the Finance Act 2025; the fetched copy of the Tax Rates page stops at the 25% row. Settles: full Act text.

**14. Vendored contract check (ici_check.py).**
Copy of the ICI_0_1 validator (QUESTION Q-003, option A). Risk: drift from the contract. Mitigation: `ici_examples.json` (the ICI examples) is run through it in the tests. Settles: Team Lead.

**15. R-LIAB-16 - ordering of resident basic-exemption shortfall across mixed 20% and 12.5% capital gains.**
Readings: (A) `HIGHEST_TAX_RATE_FIRST` (`STCG_111A` / `LTCG_112_INDEXED_OPTION` at `20%` offset before `12.5%` `LTCG_112*` / `LTCG_112A` - assessee-beneficial default); (B) `LOWEST_RATE_FIRST`. Vector `V-LIAB-088` produces `52000.00` (A) vs `75400.00` (B). Settles: CA.

**16. R-LIAB-17 - section 87A rebate eligibility on non-112A special-rate buckets.**
Section `112A(6)` explicitly bars `s.87A` against `LTCG_112A` tax in both regimes, while Finance Act 2025 proviso excludes special-rate income under the enhanced `NEW` regime `s.115BAC(1A)` rebate (`<= 12L`). Readings: (A) exclude all special buckets in `NEW`, exclude `LTCG_112A` only in `OLD`; (B) allow `STCG_111A`/`112`/`VDA`/`115BB` under `87A`. Vector `V-LIAB-111` produces `41600.00` (A) vs `20800.00` (B). Settles: CA / CBDT utility check.

**17. R-LIAB-18 - ICI 0.1 dividend isolation gap for 15% surcharge cap.**
Finance Act First Schedule extends the `15%` surcharge cap to dividends, but frozen `ICI 0.1` merges dividend income inside `heads.other_sources.normal_rate` without a separate special bucket. Settles: Team Lead / future `ICI 0.2`.

**18. ASSEMBLER_FY2526 M3 wiring (`open_questions` & `G25`).**
In `ASSEMBLER_FY2526` M1 (`origin/main`), `V-ASM-11` (`G25`) expects `SURCHARGE_RANGE_NOT_IN_M1` (which M3 now computes as `1123210.00`), and `ASSEMBLER._evaluate_order_dependent` only forwards `DEDVIA` alternatives to `COMPUTE_RESULT_V1.open_questions` (crashing `COMPUTE_RESULT_V1` on `G08`/`G09` if `LIABILITY` emits `ORDER_DEPENDENT` warning). Settles: Team Lead / DEV-11 wiring after M3 merges.
