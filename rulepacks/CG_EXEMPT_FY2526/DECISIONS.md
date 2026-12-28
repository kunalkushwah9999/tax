# CG_EXEMPT_FY2526 - DECISIONS

- **`D-CGX-01` (Out-of-window / failed statutory conditions produce `0.00` exemption + `WARN`, not crash):** Allows multi-claim returns to evaluate cleanly when one reinvestment misses its statutory window (`6m` / `2y` / `3y`) or CGAS due date, while failing closed (`SCOPE_BLOCKED`) on unsupported sections (`54G`/`54GB`/`54EE`), wrong buckets (`112A` under `54EC`), or invalid input shapes.
- **`D-CGX-02` (s.54F exact rational division before single final rounding):** Computes `gain * capped_cost / net_consideration` cleanly using full `Decimal` / exact `Fraction` ratio without intermediate per-rupee truncation.
- **`D-CGX-03` (Honest non-tracking of post-filing lock-in & unutilized CGAS):** Every allowed exemption emits `POST_FILING_LOCKIN_NOT_TRACKED` audit notice and sets `tracking_post_filing_lockin = false` in results.
- **`D-CGX-04` (Aggregate 54EC cap `RD-CGX-02`):** Allocates the Rs 50 lakh limit deterministically, surfacing `ORDER_DEPENDENT` if multi-bucket `54EC` claims exceed Rs 50 lakh across both `20%` and `12.5%` buckets.
