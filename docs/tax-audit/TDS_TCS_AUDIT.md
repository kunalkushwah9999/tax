# TDS, TCS & Tax Credit Reconciliation Audit (Phase 24)

**Status:** `PROTOTYPE_ONLY` / `PREPARATION_DRAFT_NOT_TRACES_FILED`  
**TRACES / OLTAS Integration:** **NOT CONNECTED** (`claims.traces_filed: false`, `official_traces_connected: false`).

## Test Evidence (`audit_tax_domains_p24.py` — 250 Cases)

- **Run 1:** `230/250` passed, `20` failed (`BUG-P24-05`: silent clamping of negative payment amounts and negative late months/days).
- **Run 3 (post-fix):** **`250/250` passed (`0` failed)**, `p50=1.690 ms`, `p95=2.266 ms` (loopback HTTP).

| Sub-Slice | Cases | Checks Verified |
| --- | ---: | --- |
| All 11 Finance Act 2025 TDS sections | 165 | Exact boundary checks (`0`, `threshold - 0.01`, `threshold`, `threshold + 0.01`, `2× threshold`, random large) for `194C_IND`, `194C_OTH`, `194J_PROF` (₹50k), `194J_TECH` (₹50k), `194I_LAND` (₹50k/mo), `194I_PLANT` (₹50k/mo), `194H` (₹20k @ 2%), `194A_BANK` (₹50k), `194A_BANK_SR` (₹1L), `194A_OTH` (₹10k), `194S` (1%); `s.206AA` 20% no-PAN override; `s.201(1A)` 1%/1.5% monthly interest; `s.234E` ₹200/day capped at `tds_payable` |
| Negative, unsupported & `194C` single-bill checks | 30 | Negative `amount`, `months_late_deduct`, `months_late_deposit`, `days_late_return_234e` rejected (`422`); unknown section `194XYZ` rejected (`422`); string `"yes"` boolean rejected (`422`); optional `single_bill_amount > ₹30,000` triggers `194C_IND` even when FY aggregate `<= ₹1L` |
| `O(N)` multi-source `tds_recon.reconcile_tax_credits` | 55 | Exact duplicate certificates dropped, partial amount mismatches confirmed only at `min(claimed, authoritative)`, PAN mismatches/period mismatches/invalid TANs quarantined into `anomalies`, `unmatched_credits_auto_confirmed: false` |

## Honest Scope Caveats

1. **`194I` monthly input:** `compute_tds_compliance` applies the FA 2025 `₹50,000/month` threshold directly to `amount`; callers must pass monthly rent, not annual aggregate rent.
2. **`194S` non-specified person threshold:** Engine currently applies the `₹50,000` specified-person threshold uniformly; the `₹10,000` non-specified-person threshold is not yet parameterized.
3. **TCS (`s.206C(1G)` LRS / motor vehicle / scrap) & Advance Tax:** `credits.tcs` is accepted for credit totals and checklist generation; independent TCS deduction-rate calculation and quarterly Form `24Q/26Q/27Q/27EQ` text-file generation (FVU validation) are not implemented.
4. **10k-row `tds_recon` benchmark:** **`43.10 ms`** (`232,029` rows/s, clean non-`tracemalloc` pass).
