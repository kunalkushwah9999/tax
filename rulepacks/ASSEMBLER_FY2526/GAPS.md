# GAPS - ASSEMBLER_FY2526

Severity legend: **H** = blocks production / CA signoff, **M** = scoped behavioral limitation, **L** = minor ergonomics / metadata.

1. **[H] Independent CA Review Pending:** `0 / 30` golden cases and `0 / 12` ITR-form cases have independent CA approval. All outputs stay `CALCULATED_UNAPPROVED` or `SCOPE_BLOCKED` with all 8 `claims` strictly `false`.
2. **[H] M1 Income Scope Exclusions:** Total income above `50,00,000.00` (`SURCHARGE_RANGE_NOT_IN_M1`), RNOR / NON_RESIDENT status, capital gains (even within s.112A 1.25L threshold), business/profession, VDA, agricultural partial integration, and foreign income/assets remain `SCOPE_BLOCKED` until M2.
3. **[H] Statutory Reading Ambiguities (ADR-011):** Downstream `DEDVIA_FY2526` `RD-01..RD-05` (`ORDER_DEPENDENT` for 80G + 80GG circularity, 80D preventive check-up allocation, VDA base) remain unverified against primary Gazette text and emit both figures in `open_questions`.
4. **[M] Automatic `80TTA` / `80TTB` Eligibility Assumption:** Eligible savings / FD bank qualification (post office / co-operative society rules) is assumed from user's `eligible_savings` / `eligible_bank_fd` classification without bank-type verification.
5. **[M] `80CCD_1B` / `80C` / `80D` Simplification on Bare `RETURN_INPUT_V1`:** When rich `chapter_via` subfields (like parents senior status or itemized `80C` instruments) are omitted on bare `RETURN_INPUT_V1`, `ASSEMBLER` maps `80C` as `OTHER_80C` and `80D` under `self_family` with proof `UNKNOWN`.
6. **[L] Pre-execution Manifest Hash Fallback during Bootstrap:** If a pack's `MANIFEST.sha256` is temporarily absent during manifest generation, a zero-hex digest is substituted only for `make_manifest` bootstrapping; runtime checks in `PACK_MANIFEST_V1` fail closed against real digests.
