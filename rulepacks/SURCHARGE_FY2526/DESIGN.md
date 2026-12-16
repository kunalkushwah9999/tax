# SURCHARGE_FY2526 - DESIGN

- Pure Python stdlib (`decimal.Decimal`), exact rational / high-precision arithmetic with single end-stage quantization to paise (`0.01`), strictly capped at floor(`max_allowed_payable - total_basic_tax`) whenever marginal relief binds so `tax + surcharge <= tax_at_boundary + excess_income` holds without even a 0.01 rounding overshoot.
- Clean separation between **exact boundary taxes** (when supplied by `LIABILITY_FY2526` via `tax_at_thresholds`) and **standalone inference** (`RD-SUR-01` & `RD-SUR-02`, surfacing `ORDER_DEPENDENT` + `alternative_total` whenever readings diverge).
- When `capped_15_income` pushes `total_income` across `2Cr` or `5Cr` (`TI_excl_capped <= threshold`), enhanced `25%`/`37%` does NOT apply to uncapped income either, keeping rates flat at `15%`/`25%` cleanly; and whenever uncapped tax crosses `2Cr` (`5Cr`), marginal relief compares against the exact boundary state!
