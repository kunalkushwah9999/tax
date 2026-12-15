# PACK_MANIFEST_V1 Gaps

## High
- **G-PM-01:** `verify_repo_bindings()` handles legacy repo-relative `MANIFEST.sha256` paths (`rulepacks/DEDVIA_FY2526/...`, `rulepacks/SETOFF_FY2526/...`, plus `contrib/`) alongside folder-relative `MANIFEST.sha256` entries (`ICI_0_1`, `RETURN_INPUT_V1`, `COMPUTE_RESULT_V1`, `ICI_0_1_1`); full manifest format unification across older packs is deferred to `S2`/`S7`.

## Medium
- **G-PM-02:** `PACK_MANIFEST_V1` currently accepts `contract_version` in `{"0.1", "0.1.1"}` so `0.1.0` rulepacks can coexist alongside `ICI_0_1_1` adapters until downstream packs upgrade natively in `S2`.
- **G-PM-03:** Symlink checks inside `verify_repo_bindings()` reject symlinks cleanly; synthetic symlink negative tests are omitted in Windows sandbox execution where symlink creation requires elevated privileges (`WinError 1314`).

## Low
- **G-PM-04:** `test_live_repo_contracts_and_packs` verifies `SETOFF_FY2526`, `DEDVIA_FY2526`, and `_contracts/*` live in the workspace; `HPOS_FY2526` and `LIABILITY_FY2526` live disk bindings wait for their promotion into `rulepacks/` at `S2`.
