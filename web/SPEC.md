# SPEC - TaxDesk Web UI (`web/`, S6)

Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed).

## Architecture & Screens (`SC01..SC09`)

- Pure vanilla ES modules (`web/src/{main,api,format,i18n,payload,render}.js`) with strict CSP (`default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'`).
- Zero inline `<script>`, zero inline `<style>` / `style=`, zero `on*=` handlers, zero `.innerHTML` / `eval`, zero external CDN/font/API requests.
- Screens implemented:
  - `SC01` Anonymous Quick Calculator (`POST /api/v1/compute`) with quick presets.
  - `SC02` Draft Tax Comparison (`formatInr` string grouping, `R16` belated suppression, claim flags all `false`).
  - `SC03` Sign-in / Registration with explicit DPDP notice version & TOTP field.
  - `SC04` Static Pricing & Scope Disclosure (readable even with JS disabled).
  - `SC05` Full Guided Tax Wizard (dynamic employers, HRA/PT/80CCD(2), House Property, Chapter VI-A, `deduction_inventory_complete`, screening toggles, ETag + Idempotency-Key persistence).
  - `SC06` Detailed Breakdown Table, Pack Workings Trace, `ADR-011` Open Questions (both amounts shown), Warnings, and Pinned SHA-256 Manifests.
  - `SC08` Privacy & DPDP Data Centre (Consent Grant/Withdraw, Data Export, Cooling-Off Erasure, Audit Hash Chain Verification).
  - `SC09` Calm Scope-Blocked Explanation (`SCOPE_BLOCKED` with zero guessed tax numbers).
- Bilingual: `web/messages/en.json` and `web/messages/hi.json` (`status: "DRAFT_TRANSLATION"`).
- DEV-08 Z1 quality gate: `web/tools/check_web.py` enforces strict CSP, XSS-sink, URL, storage, accessibility, money-string, i18n, privacy and no-overclaim rules; `web/tests/test_web.py` runs that gate, same-origin HTTP asset checks, and optional `node --test` logic tests under `web/tests/*.test.mjs`.
- DEV-08 Z1 fixes: safe API problem mapping without echoing raw server detail, strict Indian-grouped money normalization, belated-filer comparison suppression, associated dynamic labels, remove-button disabled state, aria-live status regions, autocomplete attributes, higher-contrast focus token, and SC09 next-step guidance.
