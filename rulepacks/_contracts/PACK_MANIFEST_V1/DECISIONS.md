# PACK_MANIFEST_V1 Decisions

## DEC-PM-01: Pin Both `manifest_sha256` and `entrypoint_sha256`

- **Decision:** Every `pipeline[]` entry pins `manifest_sha256` (hash of the pack's `MANIFEST.sha256`) and `entrypoint_sha256` (hash of its entry module).
- **Why:** Pinning `MANIFEST.sha256` covers every helper, parameter JSON, and test vector inside the pack directory; additionally pinning `entrypoint_sha256` catches standalone edits or accidental `MANIFEST.sha256` stale mismatches immediately at startup.

## DEC-PM-02: Accept Heterogeneous Legacy `pack.json` Key Names Safely

- **Decision:** In `verify_repo_bindings()`, support both `pack_id` (used by `DEDVIA_FY2526`, `SETOFF_FY2526`, `HPOS_FY2526`, `LIABILITY_FY2526`, `ICI_0_1`) and `id` (used by `_contracts/*`), both `pack_version` and `version`, and both `claims` and `claim_flags` (`DEDVIA_FY2526`).
- **Why:** Observed real repository `pack.json` files use these exact aliases; supporting both prevents false binding failures while keeping strict claim-false enforcement across all flags.

## DEC-PM-03: Strict `ADR-012` Stage Rank Enforcement

- **Decision:** Assign fixed stage rank `HEAD: 0`, `SETOFF: 1`, `DEDVIA: 2`, `LIABILITY: 3` and reject strictly descending ranks or duplicate singleton stages (`SETOFF`, `DEDVIA`, `LIABILITY`).
- **Why:** Guarantees startup failure before compute execution if pipeline configuration ever reorders deductions before set-off or liability before deductions.
