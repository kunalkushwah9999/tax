# COMPUTE_RESULT_V1 Contract Specification

- **Contract ID:** `COMPUTE_RESULT_V1`
- **Version:** `0.1.0`
- **Status:** `DRAFT_UNAPPROVED`
- **Period Covered:** `FY2025-26` (AY `2026-27`), resident `INDIVIDUAL`
- **Claims Status:** `approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `public_release_authorized=false`. Currently 0 of 30 golden cases and 0 of 12 ITR-form cases have independent CA approval.

## 1. Purpose

`COMPUTE_RESULT_V1` defines the single canonical compute-output contract produced by the TaxDesk offline rule engine pipeline (ADR-012 order: head packs -> `SETOFF_FY2526` -> `DEDVIA_FY2526` -> `LIABILITY_FY2526`) and projected to the platform OpenAPI `ComputeResult` boundary (`app/api/openapi.json`).

## 2. Hard Invariants (`CR-01` .. `CR-14`)

1. **`CR-01` No fake approval:** Top-level `status` MUST be `"CALCULATED_UNAPPROVED"` or `"SCOPE_BLOCKED"`. Every boolean key inside `claims` MUST be strictly `false`.
2. **`CR-02` Fixed disclaimer:** `comparison.disclaimer` MUST equal `"DRAFT - not reviewed by a CA - not for filing"` unless configured otherwise in `compute_result.schema.json` `x-parameters`.
3. **`CR-03` Traceable input & pinned packs:** `input_sha256` MUST be 64 lowercase hexadecimal characters matching the canonicalized `ICI_0_1` / `ICI_0_1_1` input hash. `pack_manifest` MUST list at least 1 pinned pack (`{pack_id, pack_version, manifest_sha256}`) matching the `packs` array `pack_id`/`pack_version` pairs without duplicates.
4. **`CR-04` Lossless upstream pack envelopes:** Every entry in `packs` MUST contain the exact 7 upstream envelope keys (`pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`), matching `DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526`, and `LIABILITY_FY2526`.
5. **`CR-05` Regime selection consistency:** `regime_mode` (`SINGLE_NEW`, `SINGLE_OLD`, `DUAL`) MUST match populated `by_regime` entries (`NEW`, `OLD`): `SINGLE_NEW` populates only `NEW` (`OLD` null); `SINGLE_OLD` populates only `OLD` (`NEW` null); `DUAL` populates both `NEW` and `OLD`.
6. **`CR-06` Belated filer guard (R16):** If `filing_timeliness == "BELATED"`, OR if `regime_mode != "DUAL"`, OR if either regime has `status == "SCOPE_BLOCKED"`, OR if `inputs_complete == false`, THEN:
   - `comparison.recommendation_suppressed` MUST be `true`;
   - `comparison.cheaper_regime` MUST be `null`;
   - `comparison.difference_rupees` MUST be `null`;
   - `comparison.suppression_reason` MUST be a non-empty string (`"BELATED_REGIME_CHOICE_NEEDS_CA"` when `BELATED`);
   - `comparison.summary_lines` MUST NOT contain any recommendation or regime-savings phrasing (e.g. `"saves"`, `"cheaper"`, `"lower tax"`, `"lower figure"`, `"switch to"`, `"opt for"`).
7. **`CR-07` Active DUAL comparison arithmetic:** When `filing_timeliness != "BELATED"`, `regime_mode == "DUAL"`, `inputs_complete == true`, and both `NEW` and `OLD` have `status == "CALCULATED_UNAPPROVED"` with `recommendation_suppressed == false`, `comparison.difference_rupees` MUST equal `abs(NEW.total_tax - OLD.total_tax)` and `comparison.cheaper_regime` MUST match `"NEW"`, `"OLD"`, or `"EQUAL"` (`"0.00"` difference).
8. **`CR-08` Scope block consistency:** Top-level `status == "SCOPE_BLOCKED"` requires `len(scope_blocked) >= 1`. Top-level `status == "CALCULATED_UNAPPROVED"` requires `scope_blocked == []` AND every populated `by_regime.<R>.status == "CALCULATED_UNAPPROVED"` AND no `packs[i].status == "SCOPE_BLOCKED"` unless explicitly non-blocking? Fail closed: if any `by_regime.<R>.status == "SCOPE_BLOCKED"` or any executed pack in `packs` has `status == "SCOPE_BLOCKED"`, top-level `status` MUST be `"SCOPE_BLOCKED"` with non-empty `scope_blocked`.
9. **`CR-09` Non-negative net payable / refund mutual exclusion:** For each populated regime, if `taxes_paid` is `null`, both `net_tax_payable` and `refund_due` MUST be `null`. If `taxes_paid` is a money string, both `net_tax_payable` and `refund_due` MUST be money strings satisfying `total_tax - taxes_paid == net_tax_payable - refund_due`, and NOT both `> "0.00"`.
10. **`CR-10` Money format:** Every non-null money value MUST be an ASCII 2-decimal unsigned string (`0.00` or `[1-9][0-9]*\.[0-9]{2}`); floats, ints, negative numbers, `"-0.00"`, exponents, and non-ASCII digits are rejected.
11. **`CR-11` Order-dependent / statutory ambiguity transparency (ADR-011):** Whenever `warnings` contains code `"ORDER_DEPENDENT"` or `"READING_AMBIGUOUS"`, `open_questions` MUST be non-empty (`>= 1` entry), and each entry MUST provide both `amount_used` and `alternative_amount` as 2-decimal money strings.
12. **`CR-12` Unique workings trace IDs:** Every entry in `workings` MUST have a unique non-empty `step_id`.
13. **`CR-13` Closed contract schema:** Unknown top-level or nested contract properties (except dynamic pack payload fields inside `packs[i].results`, `packs[i].workings`, `workings[i].values`, and `scope_blocked[i].detail`) MUST be rejected.
14. **`CR-14` OpenAPI projection:** `to_openapi_compute_result()` MUST cleanly project every valid `COMPUTE_RESULT_V1` document into a closed `app/api/openapi.json` `ComputeResult` (`{status, input_sha256, packs, claims}`), normalizing `null` upstream `results` (e.g. `HPOS`/`LIABILITY` `SCOPE_BLOCKED`) into `{}` objects without raising `ENGINE_CONTRACT_VIOLATION`.

## 3. Out of Scope

- Tax calculation itself (belongs to head packs, `SETOFF_FY2526`, `DEDVIA_FY2526`, `LIABILITY_FY2526`).
- ITR JSON schema generation (`ITR-1`..`ITR-4` form mapping).
- Any legal assertion that calculated figures are final or approved.
