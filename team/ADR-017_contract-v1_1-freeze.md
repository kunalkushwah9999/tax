# ADR-017: Contract v1.1 Freeze and Default-Off Negotiation (`WP A07`)

Status: `ACCEPTED` (pre-authorised by Team Lead on 2026-12-23 under conditions C1-C6; default flag `ENGINE_ACCEPT_V1_1=0` until `WP A08` enables it).

## Context
`RETURN_INPUT_V1` (`1.0`), `ICI_0_1_1` (`0.1.1`), and `COMPUTE_RESULT_V1` (`1.0`) cannot carry optional capital-gains lots, property sales, VDA, ESOP, loss carry-forward, business/presumptive, compliance 234, or advisory ITR form-selection blocks. Additive drafts already exist under `rulepacks/_contracts/*/proposals/v1_1/`.

## Conditions Verified (C1-C6)
- **C1 (Backward compatibility):** All existing v1.0 valid/invalid fixtures pass untouched (proposal test suites `2/2`, `2/2`, `2/2` OK). `rulepacks/_contracts/ICI_0_1/` remains frozen.
- **C2 (Additive only):** Optional blocks only, closed sub-keys, Decimal strings, zero floats, `claims.* = false`.
- **C3 (Owning pack mapping):**
  - `capital_gains`, `cg_property_sales`, `vda_transactions`, `esop_deferrals`, `cg_exemptions_54` -> `CG`, `CG_PROPERTY`, `VDA`, `ESOP_RSU`, `CG_EXEMPT` (`WP A09`).
  - `brought_forward_losses` -> `BFCL` / loss ledger (`WP A12`).
  - `business_profession` -> `PRES` / `TRADER` (`WP A10`).
  - `advance_tax_installments` / `compliance_234` -> `COMPLIANCE` (`WP A11`).
  - `director_din_details` / `form_selection` (`draft_only: true`) -> `ITRFORM_SELECT` (`WP A08`).
  - `salary_perquisites_ext` / `other_sources_ext` -> `SALPERQ` / `OSRC` (`WP B01`).
- **C4 (Version negotiation):** `integration/engine/contract_version.py:resolve_contract_version()` accepts `"1.0"`, gates `"1.1"` behind `ENGINE_ACCEPT_V1_1`, and rejects unknown/malformed versions with `UNSUPPORTED_CONTRACT_VERSION`.
- **C5 (ADR & mutants):** Recorded here; `integration/engine/check_v11_mutations.py` kills `4/4` mutants.
- **C6 (Default OFF):** `ENGINE_ACCEPT_V1_1` defaults to `False` (`0`).

## Rollback
Keep `ENGINE_ACCEPT_V1_1=0` (default) or revert `integration/engine/contract_version.py` and this ADR; v1.0 behaviour is unaffected.
