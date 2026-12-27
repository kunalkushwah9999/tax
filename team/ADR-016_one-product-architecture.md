# ADR-016 - One Product Architecture (Primary API, Dual Engine, Stage A DB, Single UI)

- **Date:** 2026-12-27 (IST)
- **Status:** PROPOSED (awaits founder confirmation under human items H-10 and H-15; no code deleted in WP A18)
- **Owner:** Founder (Kunal Kushwah)
- **Builds on:** `team/ADR-014_stack-decision.md` (Stage A triggers remain unchanged), `team/ADR-011_order-dependent-results.md`, `team/ADR-012_set-off-ownership.md`
- **Alignment:** Pairs with `WP D08` (frontend decision) and `WP C17` (P0 sensitive-data egress fixes)

## Context

After merging the relay line and the AutoCA line at checkpoint C4 (`ec2732e`), the repository holds two working backends (`autoca/backend/` and `integration/platform/`), two web frontends (`autoca/web/` and `web/`), two compute engines (`autoca/cpp_engine/` and Python `rulepacks/`), and overlapping docs. Building every feature twice and applying fixes to one side only wastes effort and lets security/privacy fixes diverge.

To decide with evidence rather than taste, WP A18 measured both stacks live on temporary loopback ports with fresh SQLite databases and synthetic data only.

- **Hardware note (`NOT_REPRESENTATIVE`):** Linux `7.3.7+kali.3-amd64` x86_64, `12` logical CPUs (`12th Gen Intel(R) Core(TM) i5-1235U`), `19 GiB` RAM, Python `3.14.11`, `g++ 16.2.0`. Not measured on the target Oracle VM (`2 OCPU`, `12 GiB` Ampere). No capacity claim is made.

## Evidence: Codebase Size & Inventory

| Metric | AutoCA (`autoca/`) | Platform (`integration/platform/` + `web/`) |
|---|---|---|
| API route literals / paths | `60` route literals in `autoca/backend/server.py` | `36` OpenAPI v1 paths (`52` ops) + `1` export route (`37` total) |
| Roles | `3` (`INDIVIDUAL`, `FIRM_OWNER`, `STAFF`) | `6` (`ANON`, `INDIVIDUAL`, `FIRM_OWNER`, `FIRM_ADMIN`, `STAFF`, `PLATFORM_OPS`) |
| Backend non-test LOC | `10,949` Python + `2,225` C++20 (`13,174`) | `6,269` platform + `1,643` engine (`7,912`) |
| Frontend non-test LOC | `5,115` (`autoca/web/`) | `3,405` (`web/`) |
| Unit tests (`def test_`) | `133` (+ `7,634` LOC in `autoca/tests/`) | `46` platform (+ `3` `web/tests`, `15` Node, `44` web mutants) |
| PBKDF2 default iterations | `210,000` (`store_v3.py:264`, semaphore `8`) | `600,000` (`app/config/params.json:30`, `MEMORY_ONLY`) |

## Evidence: 10-Task Live Comparison (`NOT_REPRESENTATIVE`)

| # | Task | AutoCA (`autoca/backend/server.py`) | Platform (`integration/platform/server.py`) |
|---|---|---|---|
| 1 | Register & login | PASS (`201/200`, `63.1 ms`, `210k` PBKDF2) | PASS (`201/200/201/200`, `162.2 ms`, `600k` PBKDF2 + firm + switch) |
| 2 | Create client | PASS (`201`, `1.4 ms`, `pan_masked='AB***1234F'` - P0 gap C17) | PASS (`201`, `1.3 ms`, `pan_masked='*****0000*'`) |
| 3 | Compute salaried return | PASS (`200`, `1.3 ms`, `engine_result.status='CALCULATED_UNAPPROVED'`) | PASS (`200`, `13.8 ms`, top-level `status='CALCULATED_UNAPPROVED'`) |
| 4 | Save & list returns | PASS (`201/200`, `4.5 ms`, count=`1`) | PASS (`201/200`, `2.8 ms`, count=`1`, `run=ok`) |
| 5 | Export draft | PASS (`itr_draft=200`, `html=200`, `2.3 ms`, `2105` bytes) | PASS (`html=200`, `json=200`, `2.2 ms`, `52003` bytes; no ITR schedule draft) |
| 6 | Import broker file | PASS (`200`, `0.9 ms`, `455` bytes) | ABSENT (only `/api/v1/client-imports` CSV) |
| 7 | Audit chain verify | PASS (`200`, `1.0 ms`, `audit.ok=True`, `checked=2`) | PASS (`200`, `1.0 ms`, `ok=True`, `checked=8`) |
| 8 | Backup, verify & restore | PASS (`rcs=0,0,0`, `165.4 ms`, `ops_v4.py`) | PASS (`rcs=0,0,0`, `264.0 ms`, `backup.py`) |
| 9 | Tenant isolation | PASS valid status (`return=404`, `client=404` on `DOCS_PENDING`, `DELETE=404`); NOTE: invalid status returned `422` before tenant lookup | PASS (`return=404`, `client=404`) |
| 10 | 50 parallel compute reqs | `50/50` HTTP `200`, `p95=21.18 ms`, `max=22.1 ms` | `50/50` HTTP `200`, `p95=243.03 ms`, `max=258.5 ms` |

## Decision (Proposed)

1. **Primary Product API:** **`autoca/backend/`** is THE API of the unified product. It already serves end-to-end auth, tenants, clients, returns, importers (broker CSV, Form 16, AIS, bank interest, corporate actions, foreign RSU, PDF), planners, GST/TDS tools, notice triage, durability (`jobs_v8`), and `133` tests, with `10.6x` faster single compute and `11.5x` lower 50-way p95 on this sandbox (`NOT_REPRESENTATIVE`).
2. **Dual Compute Engines (Intentional, Kept):**
   - **Primary compute path:** `autoca/cpp_engine/` (C++20 exact `__int128` paise daemon pool).
   - **Independent secondary verifier & legal reference:** Python `rulepacks/` (`ASSEMBLER_FY2526` + `integration/engine/`) called through `autoca/backend/verifier.py`. Rule packs stay the single source of truth for versioned statutory parameters, reading levels, and citations. Any disagreement between C++ and rule packs is resolved by reading the law (never by silencing a mismatch).
3. **Stage A Database:** **SQLite WAL** (single-host Stage A, matching `ADR-014`). Promote to PostgreSQL/MySQL (`WP C16` / `ADR-015`) only when measured target-VM triggers fire (`SQLITE_BUSY > 0.5%`, sustained `p95 > 300 ms` for `5` minutes, multi-VM HA, or verified external DB toolchain).
4. **Primary Frontend (Pending `WP D08`):** Default shell is **`autoca/web/`** (9-tab zero-framework UI already served by `autoca/backend/server.py` on one port). The guided wizard UX, plain-language EN/HI strings, strict privacy assertions, and Node/mutation test suite from `web/` are ported into it under `WP D08`-`D15`.
5. **Security & Contract Parity Ported (Not Rewritten):** The stricter controls of `integration/platform/` are ported directly into `autoca/backend/` via `WP C17`, `C02`, `C07`, `C09`, and `A05` (specifically: `*****0000*` 4-char PAN mask, no bearer token in JSON body, `__Host-` + `Secure` session cookie, `6` roles incl. `FIRM_ADMIN`/`PLATFORM_OPS`, `TOTP`, `ETag`/`If-Match` across resources, DPDP consent/cooling-off erasure, `8` `claims.*` flags, OpenAPI contract, and full `/audit-events` listing).
6. **Build Route Without a C++ Compiler (`H18`):** `tools/run_dev.py` (and `tools/run_dev.cmd`) compiles `autoca/cpp_engine` when `g++` is available. On Windows/Linux hosts without `g++`, users must use the Docker image (`autoca/deploy/Dockerfile`; daemon was down here so container build is `NOT_RUN`) or a verified prebuilt binary matched by SHA-256 (future release artifact under `WP E05`).

## Consequences & Risks

- **Zero deletions today:** Neither `integration/platform/` nor `web/` is removed in WP A18; see `docs/architecture/RETIREMENT_PLAN.md`.
- **P0 privacy gap before any public use:** `autoca/backend/` currently exposes `AB***1234F` (7/10 PAN chars), full email/`tenant_id` in `/auth/me`, `access_token` in JSON bodies, and cookies lacking `Secure` and `__Host-`. `WP C17` MUST close all of these before release.
- **Validation ordering gap:** `PATCH /api/v2/clients/{cid}` returns `422` for an invalid status before checking tenant ownership (`404` on valid status). Fix in `WP C02` so cross-tenant probes always return `404`.
- **Honest approval status:** Independent CA sign-offs stay `0` of `30` golden and `0` of `12` ITR-form cases (`DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED`); all `claims.*` flags remain `false`.
- **Product naming:** `TaxDesk` vs `LowTax` stays open for the founder (`H-15`); this ADR makes no rename.
