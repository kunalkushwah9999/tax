# VDA_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes Virtual Digital Asset (VDA) taxable gains u/s `115BBH` and pass-through `s.194S` TDS credit for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`, `ITA_1961`).

## 2. Core Rules (`params/FY2025-26.json`)
1. **Strict Transfer-Level Computation (`s.115BBH(2)(b)`):**
   For each transfer row `i`, `net_raw_i = full_value_of_consideration_i - cost_of_acquisition_i`.
   - If `net_raw_i > 0`: `taxable_gain_i = net_raw_i`, `loss_ignored_i = 0.00`.
   - If `net_raw_i < 0`: `taxable_gain_i = 0.00`, `loss_ignored_i = -net_raw_i`. Losses on one VDA transfer NEVER reduce positive gains on any other VDA transfer (same coin or different coin), nor any other head, nor carry forward.
   - `VDA_115BBH = sum(taxable_gain_i)`.
2. **Cost of Acquisition Only (`s.115BBH(2)(a)`):**
   `L_VDA_ALLOW_OTHER_DEDUCTIONS = false`. Any declared `transfer_expenses` or `mining_or_infra_expenses` are 100% disallowed, excluded from taxable gain reduction, and reported in `disallowed_expenses_total` with warning `VDA_EXPENSES_DISALLOWED_115BBH`.
3. **INR Only (`P_REQUIRED_CURRENCY = "INR"`):**
   Foreign currency conversion is excluded. Any row currency != `"INR"` fails closed with `SCOPE_BLOCKED` `FOREIGN_CURRENCY_NOT_MODELLED`.
4. **TDS Pass-Through (`s.194S`):**
   Sums row `tds_194s` and optional top-level `unattributed_tds_194s` into `results.credits.tds_194s_total` (checking row `tds_194s <= full_value_of_consideration`).

## 3. Section 8 Adapters & Needed Field Note
- `from_return_input(return_input)`: checks `screening.vda_income`; when `True` without transfer statement rows, emits `missing_vda_details=True` so `run()` fails closed (`VDA_LEDGER_MISSING`, aligning with `COMPUTE_RESULT_V1` `V10`). Team Lead should add an optional `vda_transfers[]` schedule in `RETURN_INPUT_V1` Stage B.
- `to_ici_part(result, template_ici=None, add_tds_credit=True)`: contributes `VDA_115BBH` to `heads.capital_gains.special` (identical across `NEW` and `OLD` in `DUAL` per `ICI 0.1.1 PC-14`) and adds `tds_194s_total` to `credits.tds` when `add_tds_credit=True`.
