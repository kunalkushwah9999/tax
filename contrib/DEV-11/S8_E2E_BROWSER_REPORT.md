# S8 Report (`N1`) - Live Browser QA, UX Fixes & Concurrency Benchmark (`DEV-11`)

Date: 2026-12-15   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; runtime throughput benchmarks marked **NOT_REPRESENTATIVE**).

## 1. Code Changes Included in `N1` (`S8`)

1. **Web UI Fixes & UX Polish (`web/`, final `DEV-11` edit before handoff to `DEV-08` per `F-C`):**
   - `web/src/payload.js`: Fixed `extractAssemblerSummary()` so top-level `ASSEMBLER_FY2526` `workings`, `warnings`, `scope_blocked`, and `status` forward cleanly into UI state alongside `asm.results`.
   - `web/src/render.js`: Surfaced measured server `engine_ms` timing metadata in result summaries.
   - `web/styles/main.css`: Fixed `360px` mobile overflow via `.main-wrap { grid-template-columns: minmax(0, 1fr); }`, `.card { min-width: 0; overflow-wrap: anywhere; }`, `.table-scroll { display: block; max-width: 100%; overflow-x: auto; }`, table header word-wrap override (`th:first-child { min-width: 150px; }`, eliminating vertical single-letter wrapping on mobile), and checkbox/button spacing.
   - `web/src/main.js`, `web/index.html`, `web/messages/{en,hi}.json`: Added double-submit button guards (`withBusy`, `aria-busy`), serialized privacy refreshes (`refreshInFlight`), consent/auth inline error feedback in `#priv-action-msg`, auto `#wiz-return-status` state updates on sign-in/out, smooth result visibility scrolling, and `calc.residency` EN/HI label parity (`DRAFT_TRANSLATION`).
   - `web/tests/test_web.py` & `web/MANIFEST.sha256`: Added static regression checks for `extractAssemblerSummary` forwarding and mobile grid/overflow CSS rules (`15` manifest files OK).
2. **Engine & HTTP Server Hardening (`integration/`, `DEV-11`):**
   - `integration/engine/orchestrator.py`: Added eager `self.asm_mod._mods()` call in `Orchestrator.__init__` so pre-warmed engine workers preload all `11` contract/rulepack modules prior to serving the first `COMPUTE` request (cutting cold-after-warm `engine_ms` from `94 ms` down to `8-9 ms`).
   - `integration/platform/server.py` & `router.py`: Raised `TaxDeskHTTPServer.request_queue_size` from stdlib default `5` to `128`, added `EngineWorkerPool.warm_all()` triggered when starting `server.py` (`warm_workers=True`), sent explicit `Keep-Alive: timeout=5, max=100` ahead of the `10 s` server socket read timeout to eliminate stale keep-alive TCP drops, and respected `Connection: close` on `self.close_connection` + `204` bodyless flush (`31` manifest files OK).

## 2. Live Automated Browser QA Results (Headless Chromium)

Executed three end-to-end automated browser audits against the live Python HTTP + SQLite WAL + `ENGINE_PROTOCOL_V1` + `web/` stack (`http://127.0.0.1:8796/`):

- **Run 1 (`0a67b109`, port `8795`):** Exercised `SC01..SC09` end-to-end; uncovered empty `.scope-panel <ul>`, `0 steps` workings, `#priv-action-msg` empty on consent grant, and `360px` card horizontal overflow (`363.75px`). All 3 fixed in `web/`.
- **Run 2 (`3dfbfed6`, port `8796` after UI fixes):** Confirmed `SC01..SC09`, hostile `1e3` validation, multi-employer + `LET_OUT` House Property + `G30` incomplete-deduction suppression, optimistic concurrency (`v2 -> v3`), `0` console/CSP/third-party errors, and `0px` page horizontal scroll at `360x720`; uncovered first-request `94 ms` lazy module delay, `9` idle keep-alive `status: 0` socket resets, English `Residency` label in Hindi mode, stale `#wiz-return-status` on login, and `<th>Component</th>` vertical letter wrap on `360x720`. All 5 fixed cleanly.
- **Run 3 (`3156fa34`, port `8796` after server Keep-Alive/backlog & table CSS fixes, BEFORE final eager `_mods()` one-line optimization):**
  - **Origins visited (host-verified):** `http://127.0.0.1:8796` only (**`0` third-party origins**, **`0` blocked origins**).
  - **Console / Page / CSP errors:** **`0`** console errors, **`0`** page errors, **`0`** CSP violations across `40` HTTP requests.
  - **HTTP `4xx` / `5xx` responses:** **`0`** (all `40` requests returned `200`, `201`, `202`, or `204`).
  - **TCP / aborted telemetry:** `status: 0` dropped from `9` -> **`0`** (`keep-alive: timeout=5, max=100` observed). **1** Chromium DevTools HUD `net::ERR_ABORTED` (`ok: false`) entry logged on `POST /api/v1/auth/logout` even while `status: 204 No Content` succeeded functionally and signed `#session-pill` back to `Anonymous Session` (`204` per OpenAPI contract has no response body).
  - **Functional Flows Verified Live:**
    1. `SC04` pricing (`Rs 0.00`, `TBD`, `0/30 golden cases`) & permanent DRAFT banner (`1280x800`).
    2. `SC01 -> SC02` Preset 1 (`DUAL`): `CALCULATED_UNAPPROVED`, `approved=false`, `filing_ready=false`, `ca_reviewed=false`, Indian rupee formatting (`Rs 14,65,000.00`, `Rs 1,03,740.00`), **`Step-by-step trace (9 steps)`** (`W-0001..W-0009`), and `5` Pinned Pack SHA-256 Digests.
    3. Hostile input `1e3`: blocked client-side inside `.error-panel[role="alert"]` (`0` bad API calls), cleanly recovered via Preset 1.
    4. R16 Belated Preset 2: `BELATED_REGIME_CHOICE_NEEDS_CA` rendered; zero `"saves Rs"`, `"cheaper"`, or `"optimal regime"` claims.
    5. `SC09` Preset 3 (`> 50L`): calm `SCOPE_BLOCKED` panel rendered with populated `SURCHARGE_RANGE_NOT_IN_M1 (LIABILITY_FY2526)` item and zero partial tax table.
    6. EN <-> HI bilingual toggle: verified Hindi banner, Hindi `H1`, and Hindi `calc.residency` (`निवास स्थिति`), then clean revert to English.
    7. `SC03` Register (`final-e2e@example.invalid`) -> `#wiz-return-status` auto-updated -> Logout (`204`) -> Login (`200`).
    8. `SC05 / SC06` Guided Wizard: 2 employers + `LET_OUT` House Property -> `G30` unchecked provisional run (`INCOMPLETE_DEDUCTION_INVENTORY` suppressed recommendation, `HPOS` `-350000.00` net / `-200000.00` aggregation / `SETOFF` `200000.00`, `v2`, `9` steps, `engine_ms=7`) -> re-checked complete run (`v2 -> v3` via `If-Match`, `NEW` `94380.00` vs `OLD` `115960.00`, `engine_ms=7`).
    9. `SC08` Privacy Centre: Grant `PRODUCT_ANALYTICS` (`201`) -> Withdraw (`200`) -> DPDP Export (`202` -> `DONE`) -> Audit chain `ok=true` (`events=10`).
    10. **Mobile `360x720` responsiveness (`step_28_shot_1` inspected visually):** Both `[data-view="privacy"]` and `#wiz-result` fit cleanly within `312.8px` card / `344.8px` layout (`0px` page horizontal scroll shift on `mouse.wheel(400, 0)`), and `<th>Component</th>` rendered single-line (`150px x 38.49px`) without vertical letter wrapping.

## 3. Local Concurrency & Latency Benchmark (`NOT_REPRESENTATIVE`)

**Disclaimer:** Status is **`NOT_REPRESENTATIVE`**. All timings below were measured on a single developer machine over Windows loopback against SQLite WAL and `2` local Python engine worker subprocesses. They are **NOT** production measurements on Oracle VM (`2 OCPU`, `12 GiB`, MySQL 8, Nginx), and production targets (`100,000` users, `30` concurrent VM sessions, `p95 <= 300 ms` on VM) remain **unmeasured targets**.

### Test Environment & Hardware
- **Hardware:** `12th Gen Intel(R) Core(TM) i5-1235U`, `12` logical cores, `19.68 GiB` RAM
- **OS & Runtime:** `Windows-11-10.0.26300-SP0`, `Python 3.14.3` (`-I -B`), SQLite WAL, `2` `ENGINE_PROTOCOL_V1` subprocesses, `request_queue_size=128`
- **Measured Timestamps (UTC):** `2026-12-15T09:38:03Z` (`scratch/bench_sandbox.py`) & `2026-12-15T06:03:44Z` / `06:08:16Z` (`ops/loadtest/load_runner.py` against `http://127.0.0.1:8796`)

### Observed Latency & Concurrency Results (`NOT_REPRESENTATIVE`)

| Scenario (Loopback, Date UTC) | Sample / Requests | Statuses / Errors | Measured Latency | Throughput / Notes |
|---|---|---|---|---|
| First `POST /api/v1/compute` after warm startup (`09:38:03Z`) | `1` req | `200` (`0` err) | HTTP `122 ms`, Engine **`8 ms`** | Eager `_mods()` preload eliminated `94 ms` lazy-import lag |
| Static UI assets (`/`, CSS, JS, i18n) (`09:38:03Z`) | `25` reqs | `25` x `200` (`0` err) | `p50=3 ms`, `p95=21 ms`, `max=26 ms` | Same-origin stdlib static server |
| Sequential warm `/api/v1/compute` (`09:38:03Z`) | `20` reqs | `20` x `200` (`0` err) | HTTP `p50=18 ms`, `p95=46 ms`, `max=46 ms`; Engine `p50=13 ms`, `p95=20 ms` | Distinct synthetic TEST-NET-2 `X-Real-IP` headers |
| `PBKDF2-HMAC-SHA256` `600,000`-round `/auth/register` (`09:38:03Z`) | `10` reqs | `10` x `201` (`0` err) | `p50=221 ms`, `p95=278 ms`, `max=278 ms` | Matches `params.json` `~250 ms` security design |
| Simultaneous `10`-thread `/compute` burst (`09:38:03Z`) | `10` concurrent reqs | `10` x `200` (`0` err) | Wall `65 ms`, `p50=40 ms`, `p95=60 ms`, `max=60 ms` | `152.29 req/s` loopback burst (`2` workers) |
| Simultaneous `30`-thread `/compute` burst (`09:38:03Z`) | `30` concurrent reqs | `30` x `200` (`0` err) | Wall `190 ms`, `p50=93 ms`, `p95=152 ms`, `max=152 ms` | `157.89 req/s` loopback burst (`2` workers) |
| Staggered `30`-worker `/compute` loopback run (`09:38:03Z`) | `30` reqs (`~1.8 s` span) | `30` x `200` (`0` err) | `p50=22 ms`, `p95=37 ms`, `max=52 ms` | Zero `503 OVERLOADED` |
| Persisted SQLite WAL flow via `ops/loadtest/load_runner.py` (`c=2`, `06:03:44Z`) | `8` full flows (`SC01`..`SC05`) | `0` errors | `return_compute` `p50=26 ms`, `p95=228 ms`; `returns_list` `p50=4 ms`, `p95=24 ms`; `register_login` `p50=513 ms`, `p95=731 ms` | Full DB write + audit hash-chain + engine run |
| Single-IP anti-abuse rate-limit check (`09:38:03Z`) | `35` reqs from one IP | `30` x `200`, `5` x `429` | Enforced `30 req/min` limit cleanly | Multi-worker single-IP `c=5`/`c=10` in `load_runner` likewise hit `429` (`10/hr` register) |

## 4. Full Verification Suite Counts (After Final `N1` Edits)

| Check | Command | Observed Result |
|---|---|---|
| Full repository suite (`16` suites) | `python -I -B integration/run_all_tests.py` | **`SUMMARY: 16/16 suites PASSED; failed=[]`** (`221` tests OK) |
| Golden + ITR corpus (`30` / `12`) | `python -I -B integration/engine/golden_runner.py` | `30/30` golden (`0` approved), `12/12` ITR (`0` approved), all `claims` `false` |
| Mutation suites (`5` owned targets) | `check_mutations.py` (`integration/tests`, `engine`, `platform`, `web`, `ASSEMBLER`) | `30/30`, `22/22`, `24/24`, `22/22`, `26/26` killed (`124/124` total) |
| Manifest verification (`--check`) | `make_manifest.py --check` (`integration`, `web`, `ASSEMBLER_FY2526`) | `31`, `15`, `35` file(s) OK |
| Security & hygiene scan | `python -I -B integration/scan_repo.py rulepacks/ASSEMBLER_FY2526 integration web ops docs/privacy contrib/DEV-11` | `scan_repo: CLEAN (0 findings)` |
| `taxdesk/` seal verification | `git rev-parse "HEAD:taxdesk"` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact |

## 5. Honest UX & Technical Gaps vs Production Consumer Apps (`What I Did NOT Do`)

1. **Unverified Tax Rules & Approvals:** `0/30` golden cases and `0/12` ITR-form cases have independent CA approval; `docs/privacy/` remains **DRAFT - needs lawyer review**; `hi.json` remains `DRAFT_TRANSLATION`.
2. **Stage B Infrastructure Deferred (`ADR-014`):** `app/src/` Java tests (`53` `SKIPPED_NO_JDK`) were NOT run (`Q11-001`), MySQL 8 was NOT tested, and `ops/` Oracle VM / Nginx / systemd configs remain `UNTESTED_ON_TARGET`.
3. **Browser UX Polish Opportunities Noted (post-cutoff -> `DEV-08` ownership per `F-C`):** `<select>` option labels inside `<select id="qc-residency">` / `#qc-regime` / `#qc-timeliness` remain English in Hindi mode; Chromium DevTools HUD flags bodyless HTTP `204` on `POST /api/v1/auth/logout` with `net::ERR_ABORTED` even though HTTP `204` completes cleanly; and `S8` UI edits were frozen here per `F-C`.
4. **No Eager Browser Re-run After Last 1-Line Optimization:** Automated browser Run 3 (`3156fa34`) verified all `web/` & HTTP server changes cleanly prior to adding the final 1-line `self.asm_mod._mods()` preload in `integration/engine/orchestrator.py` (which was verified afterwards by `engine` `5/5`, `22/22` mutants, `16/16` suites, and `bench_sandbox.py`).
