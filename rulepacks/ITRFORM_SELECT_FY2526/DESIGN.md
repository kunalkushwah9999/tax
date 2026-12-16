# ITRFORM_SELECT_FY2526 - DESIGN

## Architecture
- Pure deterministic Python stdlib (`decimal.Decimal`, `json`, `re`, `pathlib`). Zero floats, zero network/IO side effects, strict `MONEY_RE.fullmatch` parsing, strict JSON duplicate-key/NaN/depth/byte guards.
- Parameterized thresholds read exclusively from `params/FY2025-26.json` (`L_ITR1_4_MAX_TOTAL_INCOME`, `L_ITR1_4_MAX_AGRO_INCOME`, `L_ITR1_4_MAX_112A_LTCG`, `L_44AD_*`, `L_44ADA_*`, `L_44AE_*`, `RD-ITR-01`, `RD-ITR-02`).

## Core Evaluation Function
1. Validate taxpayer, residency, `total_income`, `income_profile`, `disqualifiers`, and cross-field consistency invariants (e.g., `has_business_or_profession` vs `business_mode`, `PRESUMPTIVE_44AE` requiring `goods_carriages_count >= 1`, `has_capital_gains` vs `ltcg_112a_amount > 0` or `has_other_capital_gains`, `vda_is_business` requiring `has_vda_income`, `business_turnover_or_receipts > 0` requiring `has_business_or_profession`).
2. Evaluate form-specific exclusion vectors independently for `ITR-1`, `ITR-4`, `ITR-2`, `ITR-3`.
3. Select `recommended_form` as first matching element in complexity precedence `["ITR-1", "ITR-4", "ITR-2", "ITR-3"]`.
4. Re-evaluate ADR-011 reading alternatives (`RD-ITR-01`, `RD-ITR-02`) ONLY when the alternate reading changes `recommended_form` or `eligible_forms`. When changed, emit `{code: "ORDER_DEPENDENT", reading_id, selected_reading, alternative_reading, alternative_recommended_form}` and populate `results.order_dependent = true`.
5. Compute contextual compliance flags (`form_10iea_context_relevant = (regime == "OLD" and has_business_or_profession)`). Note that Form 10-IEA late/validity consequences are informational context in M1 unless separately flagged.
