# TaxDesk Repository Documentation Index (`docs/INDEX.md`, `WP E04`)

> **Honest Status (`DRAFT_UNAPPROVED`):** Practicing CA sign-offs: **`0/30` golden**, **`0/12` ITR**. All `8` `claims.*` flags are `false`. Benchmarks are `NOT_REPRESENTATIVE`. Not for electronic filing.

## Quick Start & Key Entry Points
- **Single Dev Launcher:** `python3 -I -B tools/run_dev.py` (Windows: `tools\run_dev.cmd`)
- **Architecture & Parity Map:** [`architecture/README.md`](architecture/README.md), [`architecture/PARITY.md`](architecture/PARITY.md), [`../team/ADR-016_one-product-architecture.md`](../team/ADR-016_one-product-architecture.md)
- **Full Test Runner:** `python3 -I -B integration/run_all_tests.py` (`47/47` runnable suites; `1` `SKIPPED_NOT_RUN` `app/tests`)
- **Mutation Audit (`46/46`):** [`../contrib/RELAY/MUTATION_AUDIT.md`](../contrib/RELAY/MUTATION_AUDIT.md)
- **Queue & Handoff:** [`../contrib/RELAY/STATE.md`](../contrib/RELAY/STATE.md), [`../contrib/RELAY/HANDOFF_LATEST.md`](../contrib/RELAY/HANDOFF_LATEST.md)

## Documentation Directories
- [`architecture/`](architecture/) — One-product architecture, parity comparison, retirement plan (`WP A18`).
- [`ux/`](ux/) — Chromium 156 audit (`D08`), journeys, one-frontend ADR, microcopy (`D10`), privacy UX (`D11`).
- [`security/`](security/) — Threat model, egress control (`EGRESS.md`, `WP C17`), dependency policy & CycloneDX SBOM (`SBOM_AND_DEPS.md`, `WP E07`).
- [`release/`](release/) — Honest status header & historical Phase 26-28 evidence notes (`CLAIMS_AUDIT.md`, `WP E08`).
- [`ca_review/`](ca_review/) — Independent CA review packet generator and sign-off validation (`0/30` golden, `0/12` ITR).
- [`privacy/`](privacy/) — DPDP notice, consent, retention, and breach response drafts (`SL1-12` counsel pending).
- [`../integration/assurance/`](../integration/assurance/) — `16` FY 2025-26 worked examples (`A03`), independent zero-import calculator (`A04`), `ASSURANCE_RESULT_V1` routing (`A05`), `20,000`-case differential fuzzer (`A06`).

## Retained Incoming Zips (`incoming-zips/`)
Retained intentionally until `WP B07` extracts `rulepacks/PRIVACY_DPDP/` (0/17 files present in tree):
- `DEV-01_HPOS_FY2526_M1_r1.zip` (`02553705bb105be1...`) — `10/16` files in tree (`contrib/DEV-01/tools/*` + `mutation_results.json` absent)
- `DEV-04_LIABILITY_FY2526_M1_r1.zip` (`e4cb1928b0a13eb0...`) — `12/15` files in tree
- `DEV-07_WIP_privacy-v002_20261210-0818.zip` (`81af9eb692cd45cf...`) — `0/16` in tree (`PRIVACY_DPDP`)
- `DEV-07_WIP_privacy-v003_20261210-1740.zip` (`6905fe388fdff7b2...`) — `0/17` in tree (`PRIVACY_DPDP`)
