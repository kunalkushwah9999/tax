# ICI 0.1.1 Contract Specification

- **Contract ID:** `ICI_0_1_1`
- **Version:** `0.1.1`
- **Status:** `DRAFT_UNAPPROVED`
- **Period Covered:** `FY2025-26` (AY `2026-27` under `ITA_1961`) and `ITA_2025` tax-year shape
- **Claims Status:** `approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `public_release_authorized=false`. Currently 0 of 30 golden cases and 0 of 12 ITR-form cases independently CA approved.

## 1. Purpose and Relationship to `ICI_0_1`

`ICI_0_1_1` is the backwards-compatible minor upgrade of frozen `ICI_0_1` (`0.1`). It preserves every rule `R-ICI-01..12` of `ICI_0_1`, resolves key peer-check ambiguities (`contrib/DEV-03/ICI_PEER_CHECK.md`), and adds optional metadata/fields required by the `S3` pipeline and `S6` UI:

1. **PGBP `net` vs `speculative_net` Clarification (`PC-02`):** `business_profession.net` strictly EXCLUDES `business_profession.speculative_net`. Total gross business income before intra-head set-off is `net + speculative_net`.
2. **Optional `filing_context` (`PC-04`, `PC-05`, `R16`):** Carries `return_section` (`"139(1)"`, `"139(4)"`, `"139(5)"`, `"139(8A)"`, `"UNKNOWN"`), `filing_timeliness` (`"ON_TIME"`, `"BELATED"`, `"REVISED"`, `"UNKNOWN"`), `filed_on` (`YYYY-MM-DD | null`), and `regime_option` (`{OLD: "AVAILABLE" | "NOT_AVAILABLE" | "UNKNOWN", basis: list[str]}`).
   - `return_section == "139(4)"` requires `filing_timeliness == "BELATED"` (`TIMELINESS_SECTION_MISMATCH` otherwise) and forbids `regime_option.OLD == "AVAILABLE"` (`BELATED_OLD_REGIME_UNAVAILABLE`).
   - `return_section == "139(1)"` requires `filing_timeliness == "ON_TIME"`.
   - `return_section == "139(5)"` requires `filing_timeliness == "REVISED"`.
3. **Optional `heads.capital_gains.loss_remaining` (`PC-03`):** Closed `{STCL: money_nonnegative, LTCL: money_nonnegative}` so unabsorbed STCL/LTCL survives into `SETOFF_FY2526` and `carry_forward_out`.
4. **Optional `heads.business_profession.flags` (`PC-17`):** Unique list from `["SPECIFIED_BUSINESS_35AD", "RACE_HORSES_74A", "PRESUMPTIVE_44AD", "PRESUMPTIVE_44ADA", "PRESUMPTIVE_44AE"]`. Emits warning `SPECIFIED_BUSINESS_BLOCK_REQUIRED` when 35AD or 74A flags appear.
5. **Additive Special-Rate Buckets (`PC-06`, `PC-08`):**
   - `heads.capital_gains.special` adds optional `"STCG_NORMAL"` (`CITATIONS: s.2(42A)/50AA`, `NEEDS_VERIFICATION`).
   - `heads.other_sources.special` adds optional `"ONLINE_GAMES_115BBJ"` (`s.115BBJ`, `NEEDS_VERIFICATION`).
   - When non-zero `0.1.1`-only buckets appear, emits warning `LEGACY_0_1_INCOMPATIBLE_BUCKET`.
6. **Optional Lineage & Provenance (`PC-11`):** Top-level `document_id`, `parent_document_id`, and `provenance` map (`field_path -> {pack_id, pack_version, workings_ref}`).
7. **Dual Invariant Advisory (`PC-14`):** In `DUAL` documents, divergence on shared special buckets (`VDA_115BBH`, `WINNINGS_115BB`, `ONLINE_GAMES_115BBJ`) between `NEW` and `OLD` emits warning `DUAL_INVARIANT_DRIFT`.
8. **Lossless Upgrade & Fail-Closed Downgrade:** `upgrade_from_0_1(doc)` deterministically upgrades any valid `ICI_0_1` doc to `0.1.1`; `downgrade_to_0_1(doc)` strips pure metadata when lossless and raises `LossyDowngradeError` (`LOSSY_DOWNGRADE`) rather than silently dropping non-zero `0.1.1` income, loss, or statutory flags.

## 2. Frozen Core Parity (`R-ICI-01..12`)

- Preceding-day age attainment (`dob` -> `BELOW_60` / `SENIOR` / `SUPER_SENIOR`) against period end (`date(start + 1, 3, 31)`).
- Strict ASCII 2-decimal money strings (`money_nonnegative`, `money_signed` excluding `"-0.00"` on only `salary`? No, signed ONLY on `house_property.net`, `business_profession.net`, `business_profession.speculative_net`).
- `chapter_via_allowed <= sum(by_section)` (ERROR `CHAPTER_VIA_EXCEEDS_SECTIONS` if exceeded; WARNING `CHAPTER_VIA_BELOW_SECTIONS` if lower).
- `set_off` consistency (`SET_OFF_AMBIGUOUS` error if `applied` non-empty while any head is negative; `SET_OFF_PENDING` warning if negative heads exist without `applied`).
