# ICI 0.1.1 Additive Extension Proposal (Draft `v1.1` / `ici_version: "0.1.2"`)

Status: **PROPOSED_ADDITIVE_DRAFT** (`DRAFT_UNAPPROVED`; `ICI_0_1` frozen untouched; backwards-compatible with `0.1.1`).

- Accepts `ici_version` `"0.1.1"` (unchanged) or `"0.1.2"` (with optional additive M2 fields):
  - `heads.capital_gains.{pre_post_cutoff_20240723, bf_loss_schedule, exemptions_54_series, esop_deferral_s192_1C}`
  - `heads.business_profession.{opt_out_10iea, speculative_bf_loss, audit_required_44ab}`
  - `heads.salary.perquisites_17_2_total`
  - Top-level optional `compliance_context.{installment_quarters, filing_date, due_date}`
- Every existing `ICI_0_1` (`upgrade_from_0_1`) and `ICI_0_1_1` (`16` valid) fixture validates with `0` errors.
