# COMPUTE_RESULT v1.1 Additive Proposal (`COMPUTE_RESULT_V1/proposals/v1_1/`)

Status: **PROPOSED_ADDITIVE_DRAFT** (`DRAFT_UNAPPROVED`, backward-compatible with `1.0`; all `claims` remain `false`).

- Accepts `compute_result_version` `"1.0"` or `"1.1"`.
- Preserves **100%** of `COMPUTE_RESULT_V1` closed core fields (`14` existing valid fixtures pass untouched).
- Adds optional M2/Stage B output fields strictly under `"1.1"`:
  - Per-regime `surcharge_detail` (`slab_rate`, `cap_111a_112_applied`, `marginal_relief_surcharge`)
  - Per-regime `compliance_234` (`interest_234a`, `interest_234b`, `interest_234c`, `fee_234f`, `refund_interest_244a`)
  - Top-level `form_selection` (`recommended_form`, `disqualifiers`, mandatory `draft_only: true`)
  - Top-level `side_checks` (`docchk`, `checklist`, `recon_ais`, `notice_triage` object entries with zero true approval claims)
