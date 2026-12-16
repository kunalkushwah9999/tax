# T1 Report - End-to-End HTTP Regression (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed; all `claims` flags strictly `false`).

## 1. What Was Built

Built the live TCP end-to-end HTTP regression harness covering all `30` golden cases (`G01..G30`) and `12` ITR reviewer personas (`F01..F12`) across both stateless direct `POST /api/v1/compute` and full stateful stored-return workflows (`register -> create return -> get/put income-inputs with If-Match -> compute with Idempotency-Key -> replay/conflict -> get results -> hash stability`):

- **`integration/platform/e2e_regression.py` (`run_full_http_regression()`):**
  - Sends all `30` golden cases through anonymous `POST /api/v1/compute` (`30/min` quota verified by hitting `#31 -> 429 RATE_LIMITED`) and sends all `12` ITR cases through authenticated `POST /api/v1/compute`.
  - Runs every single `G01..G30` and `F01..F12` case through the full stored-return lifecycle (`/api/v1/auth/register`, `POST /api/v1/returns`, `GET`/`PUT /api/v1/returns/{id}/income-inputs`, `POST /api/v1/returns/{id}/compute`, `GET /results`, `GET /results/{run_id}`).
  - Enforces missing `If-Match` (`428`), stale `If-Match` (`409`/`412`), `Idempotency-Key` exact replay, `Idempotency-Key` body conflict (`409`/`422`), repeat compute SHA-256 hash stability, zero raw JSON/Python floats, strict 2-decimal rupee strings, `SCOPE_BLOCKED` reason codes, all `claims` flags `false`, `DRAFT_UNAPPROVED` disclaimer, and explicit `SNAPSHOT_NOT_EXPECTED_VALUE` labeling.
- **`integration/platform/test_e2e_regression.py` (`integration/platform` `8` tests):** Runs `run_full_http_regression()` live over `http.client` against `TaxDeskHTTPServer` on an ephemeral port + temp-dir SQLite WAL DB (`25/30` golden `CALCULATED_UNAPPROVED`, `5/30` `SCOPE_BLOCKED`, `2/12` ITR `CALCULATED_UNAPPROVED`, `10/12` `SCOPE_BLOCKED`, `0` approved).
- **`integration/platform/check_e2e_mutations.py` (`22` mutants):** Plants and kills `22` logic mutants against `e2e_regression.py` (`22/22`).

## 2. Files Added or Modified

- Added: `integration/platform/e2e_regression.py`, `integration/platform/test_e2e_regression.py`, `integration/platform/check_e2e_mutations.py`, `contrib/DEV-11/T1_E2E_HTTP_REPORT.md`, `contrib/DEV-11/T1_E2E_HTTP_HANDOFF.md`.
- Modified: `integration/MANIFEST.sha256`, `contrib/DEV-11/PROGRESS.md`.
- Untouched: `taxdesk/**`, `legacy/**`, `rulepacks/**`, `web/**`, `ops/**`, `docs/**`.

## 3. Verification Summary

| Check | Command (`python -I -B ...` / `cmd.exe`) | Result |
|---|---|---|
| E2E mutation suite | `integration\platform\check_e2e_mutations.py` | `mutants planted: 22, killed: 22` |
| Platform HTTP & E2E tests | `-m unittest discover -s integration\platform -p "test*.py"` | `Ran 8 tests in ...s` -> `OK` (`30` golden + `12` ITR live TCP) |
| Full prepush gate | `cmd /d /c integration\prepush.cmd` | `PREPUSH: PASS` (`16/16` suites, `14/14` manifests, `scan_repo: CLEAN`, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`) |

## 4. What I Did NOT Do

- Did not treat returned rupee outputs as CA-approved expected values (`SNAPSHOT_NOT_EXPECTED_VALUE`; `0/30` golden and `0/12` ITR approved).
- Did not alter server rate limits or production auth policies.
