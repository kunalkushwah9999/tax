# SALPERQ_FY2526 - Design Decisions

## D-PERQ-01: Sequential Attribution for Taxpayer Aggregate Rs 7,50,000 Fund Threshold
- Question: When two employers both contribute to RPF/NPS/superannuation totaling > Rs 7,50,000, how should the excess be assigned to per-employer rows?
- Choice: Sequential allocation along `perquisites_by_employer` keeps each employer value exact to 2 decimals with `sum(per_employer) == total_taxable_perquisites` strictly (zero proportional rounding residual).
- Reversible by: CA / integration owner.

## D-PERQ-02: ADR-011 Defaults for Gift Whole-vs-Excess and NEW-Regime Meals
- Choice: Default strictly to whole-taxable > Rs `5,000` for non-cash gifts (Rule 3(7)(iv) literal reading) and disallowed Rs 50/meal exemption under `NEW` regime (s.115BAC), while emitting `order_dependent: true`, `alternative_total`, and `ORDER_DEPENDENT_READING` warning whenever the choice affects the total.
- Reversible by: Independent CA via parameter flags `gift_taxable_whole_above_threshold` and `meal_exemption_allowed_new`.

## D-PERQ-03: Strict FY2025-26 Rules 1962 Thresholds (`50.00/meal`, `5000.00` gift)
- Choice: Use Rules 1962 parameters for FY2025-26 / AY2026-27 rather than draft 2026 Rules (`200` / `15,000`), documenting future update via a separate parameter file.
- Reversible by: Adding `params/TY2026-27.json`.

## D-PERQ-04: ESOP/RSU Precedence Over Generic Unmodelled Perquisites
- Choice: If an employer claims both `ESOP_RSU` and another unmodelled perk, return `ESOP_RSU_USE_ESOP_PACK` first so specialized ESOP deferred-tax routing triggers explicitly.
- Reversible by: Pack owner.
