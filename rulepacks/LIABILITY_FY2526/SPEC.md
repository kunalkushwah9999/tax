# LIABILITY_FY2526 - SPEC (version 0.3.0, milestone M3, DRAFT_UNAPPROVED)

Claim flags: `approved`, `ca_reviewed`, `filing_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `production_ready`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes statutory income-tax liability, surcharge, cess, and credit settlement from an ICI 0.1 (`SINGLE` or `DUAL`) document for a resident (`ROR`) `INDIVIDUAL` taxpayer under `ITA_1961` for `FY2025-26` (`AY2026-27`). Does NOT compute interest u/s `234A`/`234B`/`234C`/`244A` or fee u/s `234F` (handled by `COMPLIANCE_FY2526`).

## 2. Interface (`reference_model.py` / `reference_impl.py`)
- `run(doc, params=None, readings=None, surcharge_result=None) -> envelope` (`compute` alias; `run_json` strict JSON parser rejecting floats, `NaN`/`Infinity`, duplicate keys, oversized/deep payloads).
- `from_return_input(return_input, heads_override=None, deductions_override=None) -> ICI 0.1 dict`
- `to_ici_part(result, template_ici=None) -> dict`
- Output (`results[regime]`): preserves all 14 M1 keys (`gross_total_income`, `chapter_via_deductions`, `total_income_before_rounding`, `total_income_rounded`, `slab_table`, `tax_on_normal_income`, `tax_on_special_rate`, `rebate_87a`, `marginal_relief`, `tax_after_rebate`, `surcharge`, `cess`, `tax_liability_before_rounding`, `tax_liability_rounded`) plus M3 fields (`tax_on_special_rate_total`, `surcharge_marginal_relief`, `credits_total`, `net_tax_payable`, `refund_due`, `net_payable_or_refund`).

## 3. Core Statutory Rules (M3 additions over M1)
1. **Special-Rate Buckets (`R-LIAB-15`):** `STCG_111A` (`20%`), `LTCG_112A` (`12.5%`, already post-1.25L exemption per ICI 0.1), `LTCG_112_NO_INDEX` (`12.5%`), `LTCG_112_INDEXED_OPTION` (`20%`), `VDA_115BBH` (`30%`), `WINNINGS_115BB` (`30%`). Chapter VI-A deductions reduce normal-rate income only.
2. **Resident Basic-Exemption Shortfall (`R-LIAB-16`):** When `normal_taxable < basic_exemption_limit`, reduces eligible CG (`111A`, `112`, `112A`) per `shortfall_offset_order` (`HIGHEST_TAX_RATE_FIRST` vs `LOWEST_RATE_FIRST` `ORDER_DEPENDENT`). Never offsets `VDA_115BBH` or `WINNINGS_115BB`.
3. **Section 87A & ADR-011 Boundaries (`R-LIAB-17`):** `LTCG_112A` never offset u/s `112A(6)`; `NEW` regime excludes special buckets per Finance Act 2025 (`ORDER_DEPENDENT` if non-112A special inclusion alters payable); pre-288A vs post-288A limit & pre- vs post-cess 87A MR emit `ORDER_DEPENDENT`.
4. **Surcharge & Marginal Relief (`R-LIAB-11`):** Computes regime surcharge bands (`0/10/15/25/37%`, `NEW` 25% cap, 15% cap on `111A`/`112`/`112A` + `2Cr`/`5Cr` exclusion proviso, uncapped `VDA`/`115BB`, exact boundary MR) OR consumes pre-computed `SURCHARGE_FY2526` output (`surcharge_result`).
5. **Cess & Credits (`R-LIAB-12`, `R-LIAB-13`, `R-LIAB-18`):** 4% cess computed once on `(tax_after_rebate + surcharge)`, `s.288B` nearest-10 rounding, then credits (`tds`, `tcs`, `advance_tax`, `self_assessment_tax`) settled to `net_tax_payable`, `refund_due`, and signed `net_payable_or_refund`.
