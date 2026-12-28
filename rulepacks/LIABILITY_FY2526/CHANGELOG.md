# LIABILITY_FY2526 Changelog

## 0.3.0 (2026-12-16) - Milestone M3 (DEV-04 Z2)
- Added special-rate buckets (`STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`, `VDA_115BBH`, `WINNINGS_115BB`) with Chapter VI-A exclusion (`R-LIAB-15`).
- Added resident (`ROR`) basic-exemption shortfall offset against CG buckets with `ADR-011` stacking alternatives, barring `VDA_115BBH` / `WINNINGS_115BB` (`R-LIAB-16`).
- Added `s.87A` special-rate exclusion and `ADR-011` boundary checks (`R-LIAB-17`).
- Enabled full surcharge + marginal relief calculation matching `SURCHARGE_FY2526` plus optional `surcharge_result` JSON injection, `4%` cess once, and credits settlement (`tds`, `tcs`, `advance_tax`, `self_assessment_tax`) into `net_tax_payable` / `refund_due` / `net_payable_or_refund` (`R-LIAB-11`, `R-LIAB-18`).
- Hardened `run_json`, fail-closed `_get_param` (`LF-01..LF-05`), all-false 8-flag `claims`, Section 8 adapters (`from_return_input`, `to_ici_part`), and upgraded vector + mutation suites (`114` vectors, `70` mutants).
