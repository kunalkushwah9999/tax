# Wiring Proposal: `RESIDENCY_FY2526` (`WP B09` -> `WP A16`)

- Stage: pre-`HEAD` taxpayer status resolver (never mutates tax figures directly; emits `taxpayer.residency` via `to_ici_part()`).
- Scope gate lift (`ASSEMBLER_FY2526`): only replace `RESIDENCY_NOT_SUPPORTED` for `G26` / `ITR-form F07` once `LIABILITY` and `DEDVIA` enforce `NON_RESIDENT` `s.87A` / senior-citizen restrictions (`OQ-RES-01..03`).
- `NEEDS_INFO_*` blocks route straight to `WP A05` `NEEDS_INFO` (`H15`).
