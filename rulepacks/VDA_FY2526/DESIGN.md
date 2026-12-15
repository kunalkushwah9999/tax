# VDA_FY2526 - DESIGN

- Pure Python stdlib (`decimal.Decimal`), exact paise arithmetic (`0.01`).
- Transfer rows are normalized deterministically and sorted by `(transfer_date, id)` for reproducible output ordering invariant to input array permutation.
- Indicative 30% base tax (`results.reference_info.indicative_base_tax_115bbh`) is computed for informational cross-check only; `LIABILITY_FY2526` owns final tax, surcharge, cess, and TDS credit netting.
- Two internal invariants asserted:
  1. `VDA_115BBH == sum(taxable_gain_i)`
  2. `total_consideration - total_cost_of_acquisition == VDA_115BBH - total_disallowed_vda_loss`
