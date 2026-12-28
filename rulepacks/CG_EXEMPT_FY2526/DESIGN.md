# CG_EXEMPT_FY2526 - DESIGN

- Pure Python stdlib (`decimal.Decimal`, `datetime.date`, `calendar`).
- Two-level capping guarantees exact accounting invariants:
  1. Statutory formula per section (54/54B min, 54F exact rational proportion rounded once at end, 54EC remaining Rs 50L headroom).
  2. Bucket availability cap (`min(computed_exempt, remaining_bucket_gain)` so exemptions never produce negative taxable gains).
- Conservation invariant asserted: `gross_buckets_total - total_exempt == remaining_taxable_total`.
- Order independence: `SORTED_BY_ID` and `HIGHEST_TAX_RATE_BUCKET_FIRST` are both purely deterministic functions of claim fields, independent of input array permutation when claim `id`s are unique.
