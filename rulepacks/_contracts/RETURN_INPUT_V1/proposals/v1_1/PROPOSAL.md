# RETURN_INPUT v1.1 Additive Proposal (`RETURN_INPUT_V1/proposals/v1_1/`)

Status: **PROPOSED_ADDITIVE_DRAFT** (`DRAFT_UNAPPROVED`, backward-compatible with `1.0`).

- Accepts `return_input_version` `"1.0"` or `"1.1"`.
- Preserves **100%** of `RETURN_INPUT_V1` closed core fields (`16` existing valid fixtures pass unchanged).
- Allows optional top-level additive M2 blocks:
  - `capital_gains` (`stcg_normal`, `stcg_111a`, `ltcg_112a`, `ltcg_112`, `cg_property_count`)
  - `brought_forward_losses` (non-empty/bounded list of `{assessment_year, kind, amount}`)
  - `vda_transactions` (`{consideration, cost_of_acquisition}`)
  - `cg_exemptions_54` (`{section, claimed_amount}`)
  - `esop_deferrals` (`{eligible_startup_deferred_tax}`)
  - `business_profession` (`{scheme, gross_turnover_digital, gross_turnover_cash, declared_profit, speculative_net, opt_out_10iea}`)
  - `salary_perquisites_ext` (`{allowances_10_14, perquisites_17_2, gratuity_10_10, leave_encashment_10_10aa, rpf_contribution, superannuation_contribution, free_meals, gift_vouchers, other_perquisites, has_accretion_17_2_viia, esop_or_rsu_claimed}`)
  - `salary_exemptions_ext` (`{lta_details, gratuity_details, leave_encashment_details, commuted_pension_details, vrs_details, form16_details, employment_period}`)
  - `other_sources_ext` (`{online_games_net, deemed_dividend, unmodelled_category}`)
  - `advance_tax_installments` (`{q1_jun15, q2_sep15, q3_dec15, q4_mar15}`)
  - `director_din_details` (`{has_active_din, unlisted_shares_held}`)
- Rejects floats, negative money, malformed keys, or unknown sub-fields inside any supplied additive block.
