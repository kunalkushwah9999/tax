# COMPUTE_RESULT_V1 Architecture Decisions

## DEC-CR-01: Unified 8-Flag Claims Lock + OpenAPI Projection

- **Decision:** Require 8 `false` booleans in `COMPUTE_RESULT_V1.claims` (`approved`, `filing_ready`, `ca_reviewed`, `production_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `public_release_authorized`), and expose `to_openapi_compute_result()` that projects the 4 API `Claims` fields (`approved`, `filing_ready`, `ca_reviewed`, `production_ready`) for `app/api/openapi.json`.
- **Why:** Reconciles the 4-flag `Claims` schema in `app/api/openapi.json` with the extended claim flags used in `DEDVIA_FY2526` and `pack.json` without losing either invariant.

## DEC-CR-02: Unsigned Net Payable / Refund Split Instead of Signed Balances

- **Decision:** Model tax settlement per regime using two unsigned 2-decimal fields `net_tax_payable` and `refund_due` (both `null` when `taxes_paid` is `null`), with validator enforcement that `total_tax - taxes_paid == net_tax_payable - refund_due` and not both `> "0.00"`.
- **Why:** Prevents silent sign-flip bugs between refund vs tax-payable semantics and guarantees every money field obeys the strict non-negative ASCII money grammar `^(0|[1-9][0-9]*)\.[0-9]{2}\Z`.

## DEC-CR-03: Fail-Closed Belated Comparison Suppression (R16)

- **Decision:** Require `comparison.recommendation_suppressed == true`, `cheaper_regime == null`, `difference_rupees == null`, non-empty `suppression_reason`, and absence of banned recommendation/savings words in `comparison.summary_lines` whenever `filing_timeliness == "BELATED"` (or `regime_mode != "DUAL"`, or `inputs_complete == false`, or any regime is `SCOPE_BLOCKED`).
- **Why:** Enforces Hard Rule (8) cleanly in both machine-readable fields and human-facing summary lines so the UI cannot accidentally render `"old regime saves Rs X"` to a belated AY 2026-27 filer.

## DEC-CR-04: Explicit Handling of Observed Upstream Pack Null-Results

- **Decision:** Permit `packs[i].results` to be `dict | null` and `packs[i].scope_blocked` to be `null | dict | list` inside `COMPUTE_RESULT_V1`, while normalizing `null` results to `{"_scope_blocked_results_null": true}` in `to_openapi_compute_result()`.
- **Why:** Directly observed `HPOS_FY2526` and `LIABILITY_FY2526` returning `results: null` and `scope_blocked: {...}` dict on `SCOPE_BLOCKED`, whereas `SETOFF_FY2526` and `DEDVIA_FY2526` use `scope_blocked: [...]` list and `app/api/openapi.json` requires `Envelope.results` to be `object`.

## DEC-CR-05: Strict ASCII Regex Anchoring (`\Z`) & Parameterized Limits

- **Decision:** Compile all regex patterns with `\Z` rather than `$`, explicitly check ASCII decimal digits and `-0.00`, and keep all size/count bounds in `compute_result.schema.json` `x-parameters`.
- **Why:** Prevents newline bypasses (`"100.00\n"`), unicode-digit spoofing, negative zero leakage, and hardcoded-integer lint violations.
