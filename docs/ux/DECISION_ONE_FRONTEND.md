# ADR-UX-001: One-Frontend Decision (`docs/ux/DECISION_ONE_FRONTEND.md`, `WP D08`)

Status: `PROPOSED` (consistent with `team/ADR-016_one-product-architecture.md`; brand `TaxDesk` vs `LowTax` remains human item `H-15`).

## Decision
**`autoca/web/` is THE single product frontend shell.**
`web/` contributes its guided `Haan / Nahi / Pata nahi` intake design, bilingual `en`/`hi` message keys, honest `0/30` & `0/12` draft wording, and regression rules. Nothing is deleted from `web/` until parity tests pass (`RETIREMENT_PLAN.md`).

## Evidence
- `autoca/web/` already provides the visual design system, persona Quick Check cards, `Simple | CA Pro` switch, `Hide Rs` privacy toggle, strict CSP, zero `.innerHTML`, zero browser storage, and connects directly to `autoca/backend/server.py` (which passed `138/138` tests, `egress_probe` `CLEAN`, and `6/6 + 24/24` mutants in `WP C17`).
- `web/` (`platform_web_1366x768.png`) exposes 11 raw inputs at once with developer labels (`SC01`, `R16`, `ROR`), lacks `Hide Rs`, and lacks CA Firm / Smart Import / GST / Notice screens, but has strong `Haan / Nahi / Pata nahi` intake semantics and full bilingual JSON parity (`web/messages/{en,hi}.json`).

## Parity & Retirement Steps
1. Port `Simple Mode` 5-destination shell & route guard (`WP D09`).
2. Port `Haan / Nahi / Pata nahi` guided flow & plain-language whole-rupee result (`WP D10`).
3. Switch `autoca/web/` to server-masked `email_masked`/`pan_masked`, remove `index.html` sensitive prefills, and add `P4` step-up reveal (`WP D11`).
4. Keep `web/` tests green during migration; retire `web/` only after full parity passes in `WP D15`.
