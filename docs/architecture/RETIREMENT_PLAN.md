# One-Product Retirement Plan (`docs/architecture/RETIREMENT_PLAN.md`)

Status: DRAFT_UNAPPROVED (no files deleted in WP A18; requires founder approval before any removal).
Paired with: `team/ADR-016_one-product-architecture.md` and `docs/architecture/PARITY.md`.

## 1. Frozen Immediately (No New Features)

Effective upon founder confirmation of `ADR-016` and `D08`:

- **`integration/platform/`**: Frozen for new product features. Only security/bug fixes, parity-port reference tests, and keeping `integration/run_all_tests.py` green are permitted until parity exit gates pass.
- **`web/`** (platform wizard UI): Frozen for new product features once `WP D08` confirms `autoca/web/` as the single shell. Existing `web/tests` Node tests and `44` mutation checks stay active as reference regression checks until ported to `autoca/web/`.
- **`app/`** (Java 17 / MySQL 8 skeleton): Remains deferred to Stage B per `ADR-014` (`app/api/openapi.json` and `app/api/permissions.json` remain active contract references). Note `G-INT-06`: `app/tests/test_s1_hygiene.py` fails inside the full monorepo (`SKIPPED_NOT_RUN`).
- **Protected / Never Retired:**
  - `taxdesk/` (sealed Java 5.5.0 baseline, tree hash `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`)
  - `legacy/` (byte-identical reference)
  - `rulepacks/` (independent second engine and statutory parameter reference)
  - `integration/engine/` (orchestrator, `ENGINE_PROTOCOL_V1`, `pack_intake.py`, `coverage_matrix.py`)

## 2. Removal Conditions (Parity Gates)

Nothing is removed until ALL listed gates pass in CI and on a clean clone:

| Component to Archive/Remove | Required Parity Gates Passing on Primary (`autoca/`) | Required Tests |
|---|---|---|
| `integration/platform/` HTTP server & store (keep `strict_json.py`, `ids.py`, `sqlite_ops.py` if reused) | `WP C17` (egress probe + cookie/masking), `WP C02` (OpenAPI, `Idempotency-Key`, `ETag`/`If-Match`, tenant-before-enum `404`), `WP C03` (TOTP + password change), `WP C05` (`/audit-events` list + off-box anchor), `WP C10` (DPDP consents + cooling-off erasure + cancel), `WP C13` (6 roles + switch-tenant), `WP E08` (8 `claims.*` flags + clean status enums) | Full `egress_probe.py` test `0` leaks, AuthZ matrix `100%` pass, audit tamper + backup/restore drill pass, `run_all_tests.py` green |
| `web/` (older wizard UI) | `WP D08`-`D15` (simple-mode shell, guided check-my-tax flow, privacy-by-default DOM test, EN/HI parity, Node logic + mutant suite ported into `autoca/web/tests/`) | Headless browser DOM privacy test `0` sentinels, Node + mutation checks green on `autoca/web/` |
| Redundant older docs (e.g. `autoca/README.md` duplicate sections, stale `HANDOFF.md` / `INTEGRATION_LOG.md`) | `WP E04` applies or retires `team/DOC_HYGIENE.patch` and updates root `README.md` | `team/test_team_docs.py` passes cleanly |

## 3. Root `README.md` Constraint

Root `README.md` still reflects the pre-merge 2026-12-08 state because `team/test_team_docs.py` (`test_05_patch_applies_cleanly_in_repo_and_passes_gnu_patch_dry_run`) asserts that `team/DOC_HYGIENE.patch` applies cleanly to root `README.md`. WP A18 therefore places the unified newcomer guide at `docs/architecture/README.md` and links `autoca/README.md` to it without breaking `team/test_team_docs.py`. `WP E04` (lane E, which owns `team/` and root docs) must either apply/retire `team/DOC_HYGIENE.patch` and replace root `README.md` with a pointer to `docs/architecture/README.md`.

## 4. Founder Approvals Required Before Any Deletion

1. Confirm `ADR-016` (primary backend = `autoca/backend/`, dual engine kept, Stage A DB = SQLite WAL).
2. Confirm `WP D08` (single UI = `autoca/web/`).
3. Confirm product name (`TaxDesk` vs `LowTax`, human item `H-15`) and trademark/domain review.
4. Explicitly approve archiving or deleting `integration/platform/` or `web/` in a dedicated post-parity PR (never delete silently).
5. Approve any future Stage B migration (`ADR-015`, `WP C16`).
