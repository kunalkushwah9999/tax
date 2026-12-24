# TaxDesk Architecture & Deep-Thinking Decision Records (`docs/agent/DECISIONS.md`)

Format follows Master Prompt Section 16 (A–K) for money, tax, authentication, authorization, storage, concurrency, and schema changes.

---

## DR-001: Preserve Sealed `taxdesk/` (`5.5.0` Java) & Implement Slice 1 Improvements in Active `integration/platform/` + `web/`

- **A. Problem statement:** The repo contains BOTH a sealed Java `5.5.0` release snapshot (`taxdesk/`, 739 files hashed in `checksums.sha256`, git tree `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`) and the active writable Slice 1 HTTP/UI implementation (`integration/platform/` + `web/` + `rulepacks/`). Editing `taxdesk/` would break its seal checksums; doing nothing leaves Slice 1 Master Prompt gaps (`test_authz_matrix.py`, ops user counts, non-retroactive pricing/credits, `Haan / Nahi / Pata nahi` intake, what-if disclaimer, CA Assist card, Terms/complaint email).
- **B. Facts from source files:**
  - `taxdesk/manage.py doctor` verifies `files_verified: 739`, `integrity_ok: true`, `application_version: "5.5.0"`.
  - `integration/run_all_tests.py` runs `16` suites including `integration/platform`, `rulepacks/*`, and `web/tests` (all `16/16` PASS in current session).
  - `integration/platform/router.py` (1,204 lines) serves `web/` directly and exposes all OpenAPI v1 routes (`app/api/openapi.json` 52 ops + `T5` `/export`).
- **C. Official source facts:** Not a tax-rate rule decision; repository integrity & honest verification require preserving sealed artifacts and golden blanks (`0/30`).
- **D. Assumptions:** Active development for Slice 1 targets `integration/platform/` and `web/` without altering `taxdesk/`, `legacy/`, `qa/`, `team/`, `app/`, or frozen `rulepacks/_contracts/ICI_0_1/`.
- **E. Verification plan:** Check `git rev-parse HEAD:taxdesk == d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` and `taxdesk/manage.py doctor` after every phase; verify `integration/make_manifest.py` and `web/make_manifest.py`.
- **F. Invariants:** `taxdesk/` remains byte-identical; `app/` remains byte-identical; zero fake CA approvals (`claims.*` always `false`).
- **G. Alternatives considered:**
  1. Edit `taxdesk/` Java source directly and re-hash `checksums.sha256` (breaks sealed auditability and rebuilds JAR).
  2. Build a second Spring Boot repo (explicitly forbidden without user approval).
  3. Extend active `integration/platform/` + `web/` while verifying sealed `taxdesk/` `8788` separately.
- **H. Trade-offs:** Option 3 keeps `taxdesk/` untouched and verifiable while delivering Slice 1 changes on the already-tested active platform; the Java `5.5.0` binary on `8788` will not automatically show new `web/` features until a future authorized release port.
- **I. Selected design:** Option 3.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Accidental edit inside `taxdesk/` -> Guard: `git rev-parse HEAD:taxdesk` assertion + `manage.py doctor`.
  2. Confusing users about `8788` vs `8790` -> Guard: report exact port & codebase tested for every browser check.
  3. Breaking `web/tests/check_mutations.py` target strings -> Guard: run `web/tests/check_mutations.py` after edits.
  4. Breaking `integration/MANIFEST.sha256` or `web/MANIFEST.sha256` -> Guard: regenerate & verify `--check`.
  5. Bypassing existing result gates -> Guard: assert `claims == {approved:false, filing_ready:false, ca_reviewed:false, production_ready:false}`.
- **K. Failure analysis:** Pure scoping decision; rollback is `git revert` on non-sealed paths only.

---

## DR-002: Automated Authorization Matrix (`test_authz_matrix.py`), `LIKE` Wildcard Escaping & CSV Formula Guard

- **A. Problem statement:** Master Prompt Section 13 mandates a `Route × Role × Own Resource / Other User / Anonymous` matrix where any route missing from the matrix fails verification. Code inspection also caught two concrete input-security flaws: unescaped SQL `LIKE` wildcards (`store.py:1044`) and unguarded CSV formula-injection cells (`store.py:1110-1155`).
- **B. Facts from source files:**
  - `integration/platform/router.py:592-1204` routes requests via `_dispatch` using `self._require_permission(...)` and `app/api/permissions.json` (`roles`: `ANON`, `INDIVIDUAL`, `FIRM_OWNER`, `FIRM_ADMIN`, `STAFF`, `PLATFORM_OPS`).
  - `integration/platform/store.py:1044`: `sql += " AND LOWER(c.display_name) LIKE ?"` with `params.append(q.lower() + "%")`.
  - `integration/platform/store.py:1119-1126`: `import_clients_csv` checks `display_name` length and `pan` regex, NOT leading `=`, `+`, `-`, `@`, `\t`, `\r`.
- **C. Official source facts:** OWASP ASVS / WSTG / API Security Top 10 (BOLA/BFLA, injection, CSV formula injection).
- **D. Assumptions:** Prefix search on client `display_name` should match literal characters (so `%` searches for literal `%`, not all rows). CSV cells starting with spreadsheet formula characters in `display_name` or `external_ref` are hostile/invalid in client imports.
- **E. Verification plan:** Write `integration/platform/test_authz_matrix.py` extracting every route literal from `router.py` AST/source, failing if any route is unregistered, and firing HTTP requests as all 6 roles across own/other/assigned/unassigned resources. Add RED→GREEN regression tests for `q=%`/`q=_` and CSV `=cmd|...` / `@SUM(1+1)`.
- **F. Invariants:**
  - Every route in `router.py` appears in the matrix.
  - Cross-tenant and unassigned-staff access returns `404 NOT_FOUND` (never `403` oracle).
  - Denied role access returns `403 FORBIDDEN` (and logs `DENY` audit event).
  - Unauthenticated access to non-public routes returns `401 UNAUTHENTICATED`.
- **G. Alternatives considered:**
  1. Static check of `openapi.json` only (misses `/export` and new Slice 1 routes).
  2. Manual spot-checks in `test_rest_attacks.py` (misses newly added routes).
  3. Static route extractor on `router.py` + live matrix test runner covering all 6 roles and resource ownership states.
- **H. Trade-offs:** Option 3 is slightly more code but enforces completeness mechanically in CI/local test runs.
- **I. Selected design:** Option 3 + literal `LIKE ... ESCAPE '\'` + rejecting leading `=`, `+`, `-`, `@`, `\t`, `\r` in `import_clients_csv`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Regex route extractor misses a new `path.startswith(...)` branch -> Guard: test cross-checks BOTH `openapi.json` paths AND `router.py` `_dispatch` AST string literals containing `"/api/v1/"`, `"/health"`, `"/ready"`.
  2. Matrix test skips `PUT`/`PATCH`/`DELETE` or `If-Match` -> Guard: test specifies exact method tuples and asserts status code `401/403/404` vs `2xx/4xx-validation`.
  3. Escaping `\` wrong breaks normal client search -> Guard: test literal `"Alpha"`, `"100%_test"`, and `"a\\b"`.
  4. Rejecting `-` breaks legitimate names? Wait: client `display_name` rarely starts with `-` (phone/number formulas start with `+`/`-`/`=`, e.g., `-1+1`), and `external_ref` starting with `-` is unlikely, whereas rejecting `=`, `+`, `-`, `@`, `\t`, `\r` prevents Excel formula evaluation -> Guard: explicitly test normal names (`"Mehta & Co"`, `"A-Z Traders"`, `"+91..."` rejected with clear `INVALID_FORMULA_PREFIX` code). Wait: keep mid-string `-` allowed (only leading char!).
  5. Test accidentally weakens auth error checks -> Guard: assert exact HTTP status AND RFC 9457 `code`.
- **K. Failure analysis:** Duplicate/concurrent requests unchanged; failed CSV dry-run/commit makes zero DB writes; wrong user gets `404`/`403` cleanly.

---

## DR-003: Versioned Non-Retroactive Admin Pricing / Credits / Refunds, CA Assist Formula & Ops User Metrics

- **A. Problem statement:** Master Prompt Section 3 requires:
  - CA Assist formula: `CA fee + platform fee - eligible credit`, no separate AI-agent fee, declining CA Assist costs `Rs 0.00`.
  - Admin controls for prices, credits, and refunds — ALL versioned; NO change may retroactively alter historical transactions/quotes.
  - Admin dashboard visibility: application health, registered users count, active users count, registered-but-never-used users count.
  - NO live payments released (quote/ledger simulation on synthetic data only; `live_payments_released: false`).
- **B. Facts from source files:**
  - `integration/platform/store.py:2040-2054` (`get_ops_metrics`) returns only `uptime_s, requests_total, errors_5xx_total, compute_queue_depth, engine_workers_alive, db_pool_in_use, tenants_total`.
  - No `pricing_versions`, `credit_ledger`, `refund_records`, or `ca_assist_quotes` tables exist yet.
- **C. Official source facts:** Product policy rules from Master Prompt Section 3 (NOT statutory tax rules).
- **D. Assumptions:**
  - Definition of "active user": a user with `status != 'ERASED'` who has at least one row in `tax_returns` (created via their tenant), `compute_runs` (`created_by = user_id`), OR `audit_events` action in `('returns.create','inputs.write','compute.return')`. Users registered in `users` (`status != 'ERASED'`) without any of those activity rows count as `registered_never_used_total`. Invariant: `registered_users_total == active_users_total + registered_never_used_total`!
  - All money stored as **integer paise** (`INTEGER` columns, never `REAL`/`FLOAT`, serialized as `"1234.56"` strings via exact `Decimal`/integer formatting!).
  - Credits eligible for a quote = `min(available_balance_paise, ca_fee_paise + platform_fee_paise)` so net payable is NEVER negative (`>= 0`).
  - `ai_agent_fee_paise` is strictly hardcoded/enforced `0` (cannot be set non-zero!).
  - Historical `ca_assist_quotes` store snapshot columns (`pricing_version`, `ca_fee_paise`, `platform_fee_paise`, `ai_agent_fee_paise=0`, `eligible_credit_paise`, `net_payable_paise`) at quote creation time — subsequent `pricing_versions` rows NEVER touch existing quotes!
  - Refund records are append-only against a `quote_id` and cannot exceed `net_payable_paise - already_refunded_paise` (enforced inside `BEGIN IMMEDIATE` transaction!).
- **E. Verification plan:** RED→GREEN tests verifying:
  - `registered == active + never_used` across 3 synthetic users (1 never-used, 1 created return, 1 ran compute).
  - Exact integer-paise arithmetic (`ca_fee + platform_fee - eligible_credit`), `ai_agent_fee == "0.00"`, decline records `net_payable == "0.00"` and consumes `0` credits.
  - Creating pricing v2 after quote v1 leaves quote v1 completely unchanged (`pricing_version=1`, original amounts).
  - Attempting refund > paid net payable raises `409 CONFLICT` / `422`.
  - Concurrent duplicate refund / quote calls guarded by `Idempotency-Key` + `BEGIN IMMEDIATE` + atomic balance check.
  - `PLATFORM_OPS` only for admin pricing/credits/refunds writes (`ANON → 401`, `INDIVIDUAL/FIRM_OWNER/FIRM_ADMIN/STAFF → 403`).
- **F. Invariants:**
  - `net_payable_paise == max(0, ca_fee_paise + platform_fee_paise - eligible_credit_paise)`
  - `ai_agent_fee_paise == 0`
  - `DECLINED` quotes have `net_payable_paise == 0`, `eligible_credit_paise == 0`, and emit `0` credit debit.
  - Historical `pricing_versions` rows are immutable (append-only `version = prev + 1`).
  - `total_refunded_paise <= quote.net_payable_paise` (for accepted synthetic quotes).
  - `registered_users_total == active_users_total + registered_never_used_total` (aggregate integers only, zero PII).
  - `live_payments_released` always `false`.
- **G. Alternatives considered:**
  1. Mutable `UPDATE pricing SET fee=?` (violates non-retroactivity and loses audit history).
  2. Float rupees in JSON/SQLite (violates money arithmetic rule).
  3. Append-only versioned integer-paise tables with snapshotted quotes & idempotent mutations (selected).
- **H. Trade-offs:** Slightly more SQL schema (4 small additive tables via `CREATE TABLE IF NOT EXISTS`, zero destructive migration), massively stronger auditability and safety.
- **I. Selected design:** Option 3 in `integration/platform/store.py` + `router.py`, reusing `ops:metrics` and `EXTENDED_PERM_MATRIX` (`ops:pricing_manage`, `ops:credits_manage`, `ops:refunds_manage` = `DDDDDG`; `ca_assist:quote` = `DSSSSS` / public fee schedule preview `GET /api/v1/pricing/current` = `PPPPPP`).
- **J. Pre-mortem (5 incident modes + guards):**
  1. Non-admin sets pricing or mints credits -> Guard: `EXTENDED_PERM_MATRIX` + `test_authz_matrix.py` asserts `403` for all non-`PLATFORM_OPS`.
  2. Double-refund drains more than quote net payable -> Guard: `BEGIN IMMEDIATE` sum check inside `record_refund` + concurrent test.
  3. Updating pricing v2 mutates v1 quote -> Guard: snapshot columns + test asserts byte-identical v1 quote before/after v2.
  4. User declines CA Assist and gets charged or loses credit -> Guard: `DECLINED` branch forces `0` debit & `0.00` payable + test.
  5. `ops/metrics` leaks user emails/IDs -> Guard: assert keys strictly numeric aggregates with no emails/IDs.
- **K. Failure analysis:**
  - Runs twice? `Idempotency-Key` returns cached replay (`Idempotent-Replay: true`).
  - Concurrent? `self._lock` + `BEGIN IMMEDIATE` serializes credit debits/refunds and pricing version increment (`UNIQUE(version)`).
  - Process dies mid-write? SQLite WAL transaction rolls back atomically.
  - DB unavailable? Raises `500` Problem JSON cleanly; never fakes success.
  - Wrong user? Cross-user quote lookup returns `404`; non-ops admin call returns `403`.

---

## DR-004: Slice 1 `Haan / Nahi / Pata nahi` Intake, What-If Disclaimer, CA Assist Card & Draft Legal Disclosures (`web/`)

- **A. Problem statement:** Master Prompt Section 3 specifies approachable PhonePe-style `Haan / Nahi / Pata nahi` choices, NO general-purpose chatbot, mandatory `"Suggestion only, not professional advice"` on financial what-if, transparent CA Assist disclosure, Terms & Conditions + complaint email placeholder, and Admin Ops visibility.
- **B. Facts from source files:**
  - `web/index.html` currently uses plain checkboxes for `deduction_inventory_complete`, `capital_gains`, and `company_director` (lines 176–180).
  - `web/messages/en.json` and `web/messages/hi.json` must maintain exact key parity (`web/tests/test_web.py:114`).
  - `web/tests/check_mutations.py` checks exact strings in `index.html`, `styles/main.css`, `src/{main,format,payload,render}.js`, `messages/hi.json`.
  - `docs/privacy/PRIVACY_NOTICE.md` documents placeholder `grievance-placeholder@example.invalid`.
- **C. Official source facts:** Master Prompt Section 3; no tax law change.
- **D. Assumptions:**
  - Three-state radio/button groups (`Haan`, `Nahi`, `Pata nahi`) govern:
    1. Did you have any Capital Gains (shares/mutual funds/property)? -> `Haan` sets `screening.capital_gains=true` (blocks scope safely); `Pata nahi` sets `screening.capital_gains=true`? Wait — **important!** Under strict financial safety, `"Pata nahi"` MUST NOT silently assume `false` (no tax) OR silently fabricate `0`! It marks `completeness.income_completeness = "UNKNOWN"` (or `deduction_inventory_complete = false` for deductions) and shows an explicit warning explaining verification is needed! Let's check what `RETURN_INPUT_V1` allows for `completeness.income_completeness` and `fact_status` before coding!
    2. Are you a Company Director?
    3. Are all your eligible deductions (80C/80D/NPS) known & complete? -> `Nahi` or `Pata nahi` sets `deduction_inventory_complete = false` and `fact_status.deductions = "UNKNOWN"` (G30 provisional mode, never silently zeroed!).
    4. Do you have any other income (business, foreign, house property, lottery/VDA)?
  - Financial What-If helper runs 100% deterministically in-browser using `BigInt` paise OR calls existing `POST /api/v1/compute` with candidate 80C/80CCD(1B) values — zero LLM, zero general-purpose chatbot, and ALWAYS displays `"Suggestion only, not professional advice"`.
  - Terms & Conditions + complaint email section explicitly marks `DRAFT_NOT_LAUNCHED` and `grievance-placeholder@example.invalid`.
- **E. Verification plan:** Extend `web/tests/test_web.py` checks + run `web/tests/check_mutations.py` (`22/22` killed) + `integration/scan_repo.py` + live browser E2E test confirming button sizes (`>= 44px`), `Pata nahi` behavior, disclaimer visibility, CA Assist quote flow (`Accept` vs `Decline = Rs 0.00`), Terms/email, and `PLATFORM_OPS` admin panel.
- **F. Invariants:** Strict CSP (`script-src 'self'; style-src 'self'`), zero inline scripts/styles/handlers, zero `innerHTML`, zero float money math (`parseFloat`/`toFixed`/`Number`), zero external URLs, EN/HI key parity, `DRAFT` banner intact.
- **G. Alternatives considered:**
  1. Replace `web/` with React/SPA framework (adds heavy deps & build step — forbidden).
  2. Extend vanilla ES modules in `web/` (zero deps, instant load, strict CSP preserved — selected).
- **H. Trade-offs:** Zero build tooling, clean accessibility, exact `check_mutations.py` compatibility.
- **I. Selected design:** Option 2.
- **J. Pre-mortem (5 incident modes + guards):**
  1. `"Pata nahi"` accidentally sends `false` or `"0.00"` silently -> Guard: automated payload test checks `"Pata nahi"` maps to `UNKNOWN` / `deduction_inventory_complete: false` / `null` (not `"0.00"`).
  2. Adding a JS money calc introduces `parseFloat`/`Number` -> Guard: `web/tests/test_web.py` forbids `parseFloat`/`toFixed`/`Number`! Use `POST /api/v1/compute` or `BigInt` paise only.
  3. Hindi/English key mismatch -> Guard: `test_web.py` enforces `_collect_keys(en) == _collect_keys(hi)`.
  4. External link or overclaim sneaks into Terms/CA Assist text -> Guard: `test_web.py` + `scan_repo.py` reject `https?://` and overclaims.
  5. General chatbot wording appears -> Guard: deterministic form controls only, permanent `"Suggestion only, not professional advice"` banner.
- **K. Failure analysis:** Network error on `/api/v1/pricing/current` or `/api/v1/ca-assist/quote` renders inline `error-panel` via `textContent`; never shows fake success or fake payment confirmation.

---

## DR-005: Phase 2 — Loopback Host DNS-Rebinding Guard (`421`), Safe Local Form-16/Interest Preview, Document Checklist & Export Wiring, Full EN/HI i18n

- **A. Problem statement:** After Phase 1 (`0673b21`), three high-value local gaps remain inside Slice 1:
  1. `integration/platform/server.py` has no `Host` header validation against DNS-rebinding attacks (`421 Misdirected Request`).
  2. Existing backend APIs `/api/v1/returns/{ret_id}/documents` and `/api/v1/returns/{ret_id}/results/{run_id}/export?format=html|json` are not wired into `web/` (`SC05`/`SC06`), and taxpayers cannot preview a local structured Form 16 / Bank Interest CSV/JSON import with explicit human confirmation before applying.
  3. `web/messages/hi.json` leaves `SC04`/`SC05`/`What-If`/`Admin`/footer copy untranslated, and there is no automated headless Chromium regression test for `web/`.
- **B. Facts from source files:**
  - `grep` confirmed zero `Host` allowlist check in `integration/platform/server.py` (only `router.py:545` compares `Origin` vs `Host` on cookie mutations).
  - `integration/platform/router.py` already exposes `GET/POST /api/v1/returns/{id}/documents`, `PATCH/DELETE /api/v1/documents/{id}`, and `GET /api/v1/returns/{id}/results/{run_id}/export`.
  - `selenium` + `/usr/bin/chromium` + `/usr/bin/chromedriver` are available in this environment.
- **C. Official source facts:** OWASP ASVS (Host header / DNS-rebinding defense); Master Prompt Sections 3, 5, 10 (no unverified extracted values silently promoted!).
- **D. Assumptions:**
  - `TaxDeskHTTPServer` is strictly a loopback server (`127.0.0.1` / `localhost` / `[::1]`) unless explicitly configured with `allowed_hosts`.
  - Local CSV/JSON Form 16 / Bank Interest preview runs strictly client-side in `web/src/importer.js` (`<= 64 KiB`, `BigInt`-safe money normalization, rejects BOM / formula prefixes `=+-@\t\r` / floats with `>2` decimals / negative values / unknown duplicate headers), NEVER auto-applies values — user must inspect `USER_IMPORT_UNVERIFIED` preview and click **`Confirm & Apply to Wizard`**.
  - Export HTML uses `fetch` with `Authorization: Bearer <token>` and opens via `Blob` URL (`text/html`) or download link so bearer tokens are NEVER leaked in URL query strings! Wait: safer still — download HTML/JSON via temporary `Blob` + `<a download>` (never `innerHTML`, zero token in URL, zero iframe injection!).
- **E. Verification plan:**
  - RED→GREEN `test_slice1_edge_attacks.py` testing `Host: evil.attacker.invalid -> 421`, credit > fee partial deduction, `use_credit=False`, idempotency mismatch `422`, `SUSPENDED` tenant `403`, negative/float/zero money rejection, and backslash `LIKE` escape.
  - `web/tests/browser_e2e_slice1.py` driving real headless Chromium across all tabs, Form 16 preview→confirm, Documents persistence, Export download trigger, CA Assist, `PLATFORM_OPS` `v2`, full EN/HI toggle, `390x844` `scrollWidth <= innerWidth`, and `0` console/CSP/external errors.
- **F. Invariants:**
  - Foreign `Host` headers rejected with `421` Problem JSON.
  - No imported file value enters wizard fields until explicit user confirmation.
  - Export never puts bearer token in query string or `localStorage`.
  - `hi.json` keeps `meta.status == "DRAFT_TRANSLATION"` and exact key parity with `en.json`.
  - Sealed `taxdesk/` (git tree SHA-1 `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), `app/`, and `ICI_0_1` remain byte-identical.
- **G. Alternatives considered:**
  1. Server-side PDF OCR upload with external APIs (violates zero-cost / no-paid-LLM policy).
  2. Auto-apply CSV directly into wizard fields (violates human-confirmation rule!).
  3. Client-side strict JSON/CSV preview with explicit confirm + existing `/documents` & `/export` API wiring (selected).
- **H. Trade-offs:** Does not parse arbitrary scanned PDFs yet (tracked honestly in `BACKLOG.md` `FUTURE-09`); delivers 100% deterministic zero-dependency Form 16 / Interest preview, real document persistence, and printable export downloads.
- **I. Selected design:** Option 3.
- **J. Pre-mortem (5 incident modes + guards):**
  1. IPv6 `[::1]:8790` host rejected mistakenly -> Guard: parse bracketed IPv6 host properly and unit-test `[::1]:8790`, `localhost:8790`, `127.0.0.1:8790`.
  2. Imported CSV with formula `=1+1` slips past UI -> Guard: reject leading `=`, `+`, `-`, `@`, `\t`, `\r` before parsing in `importer.js`.
  3. Imported file exceeds size / freezes tab -> Guard: cap `file.size <= 65536` bytes and reject immediately.
  4. `export` link passes token in URL -> Guard: fetch with `Authorization` header and save via `Blob` + `URL.revokeObjectURL`.
  5. `i18n` breaks static `check_mutations.py` target strings (e.g. `DRAFT - not reviewed by a CA - not for filing`) -> Guard: keep exact English defaults in `index.html` and run `check_mutations.py` after every edit.
- **K. Failure analysis:** Corrupt JSON/CSV shows inline `error-panel` and leaves wizard fields untouched; `/documents` or `/export` failure shows inline error without fake success.

---

## DR-006: Phase 3 — Saved Returns Switcher/Reload Persistence, TOTP & Password Change UI, DPDP Erasure Cancel, and Re-Enrollment Guard

- **A. Problem statement:** Existing verified backend routes (`GET /api/v1/returns`, `GET /api/v1/returns/{id}/income-inputs`, `GET /api/v1/returns/{id}/results`, `DELETE /api/v1/returns/{id}`, `POST /api/v1/auth/totp/enroll`, `POST /api/v1/auth/totp/verify`, `POST /api/v1/auth/password/change`, and `POST /api/v1/me/data-requests/{id}/cancel`) were NOT yet connected to `web/`, preventing users from reopening saved drafts after browser refresh, enrolling TOTP MFA, rotating credentials, or cancelling a cooling-off erasure request. Code inspection also caught a potential MFA downgrade bug in `store.py:enroll_totp` (overwrites an already-enabled `totp_secret` and resets `totp_enabled = 0` without disabling/re-verifying first).
- **B. Facts from source files:**
  - `integration/platform/store.py:824-841` (`enroll_totp`) runs `UPDATE users SET totp_secret = ?, totp_enabled = 0` unconditionally even when `totp_enabled == 1`.
  - `integration/platform/router.py:727-758, 800-808, 950-1045` already implement all return history, TOTP, password change, and erasure-cancel APIs with RBAC + ETag + idempotency.
- **C. Official source facts:** OWASP ASVS (MFA enrollment/re-enrollment downgrade resistance; session revocation on password change).
- **D. Assumptions:** Re-enrolling TOTP when `totp_enabled == 1` must NOT silently turn off MFA (`409 CONFLICT` unless reset via an explicit operator/verified flow). Returning to a saved draft in `SC05` restores inputs AND `activeInputsVersion` so subsequent `PUT /income-inputs` uses the exact server ETag.
- **E. Verification plan:**
  - RED→GREEN test in `integration/platform/test_slice1_edge_attacks.py` asserting that calling `enroll_totp` a second time while `totp_enabled == 1` returns `409 CONFLICT` and preserves `totp_enabled == 1`!
  - Extend `web/tests/browser_e2e_slice1.py` to test full `driver.refresh()` persistence (re-login -> Load Saved Returns -> Reopen -> verify `1450000.00` + `FORM_16 v2` survived reload -> archive/delete confirmation? Or keep test clean), `TOTP Enroll`, `Password Change` -> sign-in with new password, and `Erasure Request -> Cancel Erasure Request`!
- **F. Invariants:**
  - Existing active MFA (`totp_enabled == 1`) cannot be silently disabled by re-calling `/totp/enroll`.
  - Reopened return never drops `UNKNOWN` / `PATA_NAHI` back to `CONFIRMED` / `HAAN`.
  - Logout / account switch clears all saved-return list DOM, TOTP secret URI, and erasure ID from memory & DOM immediately (zero shared-device leak!).
  - Zero `localStorage` / `sessionStorage` storage of bearer tokens or `otpauth://` secrets.
- **G. Alternatives considered:**
  1. Persist bearer token in `localStorage` (rejected: XSS persistence risk on shared devices).
  2. Wire in-memory UI directly to existing backend endpoints + add `totp_enabled == 1` guard (selected).
- **H. Trade-offs:** Users re-authenticate after full browser refresh (safer for shared-device Indian households!), then click **Load Saved Returns** to resume seamlessly.
- **I. Selected design:** Option 2.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Reopening a draft with `deductions: {"80C": null}` silently populates `"0.00"` -> Guard: set `triState.ded_complete = "PATA_NAHI"` / `"NAHI"` when `completeness.deduction_inventory_complete === false` and leave input value intact or `"0.00"` with `UNKNOWN` flag preserved!
  2. TOTP URI stays visible after user logs out -> Guard: clear `#totp-secret-msg` inside `clearUserScopedUi()`.
  3. Attacker calls `/totp/enroll` once on hijacked session to strip victim's MFA -> Guard: `if int(row["totp_enabled"]) == 1: raise 409 CONFLICT` in `store.py:enroll_totp`.
  4. Deleting a return without confirmation loses draft -> Guard: two-step explicit UI confirmation / `If-Match` version check on `DELETE /api/v1/returns/{id}`.
  5. Reopening return misses `activeInputsVersion` -> Guard: fetch `/income-inputs` and sync `activeInputsVersion = inp.data.version`.
- **K. Failure analysis:** Network error on reopening or cancelling erasure displays inline `error-panel`; `If-Match` stale version returns `412 PRECONDITION_FAILED` cleanly without overwriting concurrent edits.

---

## DR-007: Phase 4 — Return Archive/Delete (`If-Match` + 2-Step Confirm), Compute Run History Viewer, Dynamic HI `tri-hint` & PR #1 Merge

- **A. Problem statement:** Slice 1 still lacked three UX/operational polish items:
  1. Saved draft returns could be reopened, but not archived/deleted from `SC05` (`DELETE /api/v1/returns/{id}` with `If-Match`).
  2. Users could only export the latest run (`activeRunId`), not browse/export older compute runs (`GET /api/v1/returns/{id}/results`).
  3. Dynamic `tri-hint-*` helper texts stayed English when switching to `हिंदी (Draft)`.
  4. User explicitly approved merging **`PR #1`** (`feat/autoca-v2` → `main`) after Phase 4 verification passes.
- **B. Facts from source files:**
  - `integration/platform/store.py:1730-1748` (`delete_return`) soft-deletes `tax_returns` using `expected_version` (`If-Match`), incrementing `version`; `store_compute_run` (`1806`) does NOT alter `tax_returns.version`.
  - All child reads/writes (`_get_return_row_scoped`) enforce `deleted_at IS NULL`.
- **C. Official source facts:** N/A (workflow/UX/safety decision).
- **D. Assumptions:** `activeReturnVersion` is tracked strictly separately from `activeInputsVersion`. Deleting a return requires an explicit 2-step confirmation click (`Archive Return` → `Confirm Archive`) without browser `window.confirm()` popups (cleaner UX & deterministic automation!).
- **E. Verification plan:**
  - Test `test_delete_return_hides_all_child_resources` in `test_slice1_edge_attacks.py`.
  - Extend `web/tests/browser_e2e_slice1.py` to test Compute Run History list (`>= 1` run, export from history button), `hi.json` dynamic `tri-hint`, and 2-step Archive/Delete of the return (confirming it disappears from `Load Saved Returns`!).
  - Re-run all `16/16` suites, `22/22` mutants, `scan_repo`, manifests, `taxdesk/` seal, push Phase 4, then merge PR #1 cleanly with `gh pr merge 1`.
- **F. Invariants:**
  - Soft-deleted return and ALL its child endpoints (`income-inputs`, `results`, `export`, `documents`, `compute`) return `404`.
  - `activeReturnVersion` never confuses `tax_returns.version` with `income_inputs.version`.
  - `hi.json` keeps `DRAFT_TRANSLATION` and exact key parity with `en.json`.
  - PR #1 merged only after green verification; `taxdesk/` seal remains `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`.
- **G. Alternatives considered:** Single-click delete (risks accidental draft loss) vs 2-step inline Confirm button (selected).
- **H. Trade-offs:** Zero modal popups, clear undo-prevention before deleting.
- **I. Selected design:** Inline 2-step `Archive Return` + `Confirm Archive` + Compute Run History list + `tri_hints` keys in `en.json`/`hi.json`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Using `activeInputsVersion` for `DELETE /returns/{id}` causes `412` -> Guard: track `activeReturnVersion` independently.
  2. Deleting return leaves stale `activeRunId` / export buttons visible -> Guard: reset `activeReturnId/activeRunId/export row/docs` on successful archive.
  3. Switching language loses current `triState` warning wording -> Guard: re-render all 4 `tri-hint-*` texts inside `switchLang()`.
  4. Deleting return orphans readable child run export -> Guard: `test_delete_return_hides_all_child_resources` asserts `404` on every child path.
  5. Merging PR #1 before pushing Phase 4 leaves Phase 4 stranded on branch -> Guard: push first, confirm `headRefOid` matches remote commit, then run `gh pr merge 1`.
- **K. Failure analysis:** Failed `DELETE` (e.g., `412`) preserves return UI and displays inline error; never removes row optimistically before `204`.

---

## DR-008: Phase 5 — ASCII-Only Digit Guards, Bounded Rate-Limit/Lockout Memory, Session/Idempotency Pruning, `VACUUM` Mutant Kill & Full TOTP MFA E2E

- **A. Problem statement:** Phase 5 deep audit uncovered 4 real hardening gaps:
  1. Python `str.isdigit()` accepts Unicode digits (e.g. Devanagari `"१०"`), affecting `ids.py:145` (`verify_totp_code`), `server.py:93,98,188,192` (`Host` port & `Content-Length`), and `router.py:375` (`limit`).
  2. `store.py` `_rate_buckets` and `_ip_failures` dicts are unbounded in memory (OOM DoS under sprayed keys/IPs).
  3. `store.py` has no `prune_expired_records()` cleanup method for expired/revoked `sessions` and expired `idempotency_keys`.
  4. `integration/platform/check_sqlite_ops_mutations.py` had 1 surviving mutant (`21_skip_vacuum_after_shred`: `21/22` killed) — the other 4 mutation suites killed `96/96` (`32+20+22+22`).
- **B. Facts from source files:** Verified directly via `grep`, `python3` check (`'\u0967\u0966'.isdigit() == True`), and running all 5 `integration/platform/check_*mutations*.py` scripts.
- **C. Official source facts:** OWASP ASVS / API Security Top 10 (Resource Consumption / Unbounded Memory, Strict Input Canonicalization, Post-Erasure Residual Data Scrubbing).
- **D. Assumptions:** `MAX_TRACKED_KEYS = 4096` bounds in-memory abuse trackers safely for single-node loopback/VM workloads; expired records are pruned deterministically using `clock_fn`.
- **E. Verification plan:**
  - RED→GREEN tests in `integration/platform/test_phase5_hardening.py` covering Devanagari `"१०"` rejection on `Content-Length`/`Host` port/`limit`/TOTP, 5,000-key rate-limit cap (`len(_rate_buckets) <= 4096` and `len(_ip_failures) <= 4096`), and `prune_expired_records()` deleting expired rows while keeping live ones.
  - Strengthen `test_sqlite_ops.py` to assert `VACUUM` executes and old DEK bytes are purged from raw DB file on disk -> kill `21_skip_vacuum_after_shred` (`22/22`!).
  - Extend `web/tests/browser_e2e_slice1.py` to verify full RFC 6238 TOTP enroll -> verify -> logout -> login blocked (`TOTP_REQUIRED`) -> login with valid 6-digit code succeeds, plus Hindi `<select>` option localization.
- **F. Invariants:**
  - Non-ASCII digits rejected identically to malformed numeric input (`400`/`401`/`421`).
  - `_rate_buckets` and `_ip_failures` never exceed `4096` keys.
  - `prune_expired_records()` never deletes active unexpired sessions or unexpired idempotency keys.
  - All 5 platform mutation suites reach `100%` kill (`22/22`, `32/32`, `22/22`, `20/20`, `22/22`) plus `web/` `22/22`!
- **G. Alternatives considered:** External Redis rate limiter (violates zero-cost / no-extra-dependency policy) vs bounded stdlib dict eviction (selected).
- **H. Trade-offs:** Under extreme distributed DDoS spraying >4,096 distinct IPs/min, oldest inactive bucket evicts (still mitigated at reverse-proxy layer in production).
- **I. Selected design:** Strict `.isascii() and .isdigit()`, bounded `4096`-key TTL eviction, `prune_expired_records()`, and `VACUUM` test guard.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Eviction drops an active attacker's bucket -> Guard: prune **expired** keys first, then evict oldest-last-hit key only if still `>= 4096`.
  2. `prune_expired_records()` deletes an in-flight `IN_PROGRESS` idempotency key -> Guard: filter strictly `WHERE expires_ms <= ?`.
  3. Valid ASCII `Content-Length: 0` rejected by helper -> Guard: test `0`, `10`, and Devanagari `१०` explicitly.
  4. `VACUUM` check in `test_sqlite_ops.py` flaky on cached pages -> Guard: close connection cleanly after `shred_tenant_keys`, assert `PRAGMA freelist_count == 0` and spy/raw-bytes check.
  5. TOTP login E2E hits 30s clock boundary -> Guard: compute `totp_code_at` using server's live `int(time.time()) // 30` right before submitting.
- **K. Failure analysis:** `prune_expired_records()` runs inside `BEGIN IMMEDIATE` transaction and rolls back on SQLite error.

---

## DR-009: Phase 6 — Repo-Wide Mutation Audit, ASCII-Digit Enforcement in `autoca/` & `pack_intake.py`, and Cross-Module Hardening

- **A. Problem statement:** Scanning the rest of the writable repository (`autoca/`, `integration/engine/`, `docs/security/`, `docs/ca_review/`, `rulepacks/`) uncovered 3 remaining Unicode-digit bypasses:
  1. `autoca/backend/eri_adapter.py:70` accepted Devanagari bank account digits (`१२३४५६`) with zero pre-flight blockers.
  2. `autoca/backend/kms_envelope.py:127` bypassed `KmsError("Malformed KMS1 wrapped DEK")` on Devanagari key versions (`KMS1:१:...`).
  3. `integration/engine/pack_intake.py:251` accepted non-ASCII digits in legacy 3-column manifest byte sizes.
- **B. Facts from source files:** Confirmed RED directly via `python3 -I -B` reproduction (`ERI Devanagari account blockers: []` and `kms.unwrap_dek` throwing `binascii.Error` instead of `KmsError`).
- **C. Official source facts:** Strict ASCII digit validation for Indian bank account refund pre-validation (NPCI/ITD), cryptographic envelope headers, and SHA-256 manifest sizes.
- **D. Assumptions:** `ops/loadtest/load_runner.py` reads kernel `/proc` files only, still tighten cleanly if needed; focus first on untrusted inputs (`eri_adapter.py`, `kms_envelope.py`, `pack_intake.py`).
- **E. Verification plan:** Add regression tests in `autoca/tests/test_deep_adversarial_v10.py` and `integration/engine/test_pack_intake.py` (check filename first), re-run ALL repo mutation suites + `autoca/tests` + `integration/run_all_tests.py` + `docs/security/tests/run_all.py` + `docs/ca_review/test_ca_review.py` + manifests (`integration`, `web`, `autoca`).
- **F. Invariants:** Devanagari/non-ASCII digits strictly fail closed (`INVALID_BANK_ACCOUNT`, `KmsError`, manifest error).
- **G. Alternatives considered:** Regex `^[0-9]+$` vs `.isascii() and .isdigit()` (equivalent, minimal surgical diff).
- **H. Trade-offs:** Zero extra deps, zero API change for valid ASCII digits.
- **I. Selected design:** `.isascii() and .isdigit()` across all 3 sites.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid ASCII bank account rejected -> Guard: test `"123456789012"` passes.
  2. Valid `KMS1:1:...` rejected -> Guard: existing `test_autoca_v7.py` + `test_deep_adversarial_v10.py`.
  3. Valid 3-column manifest rejected -> Guard: existing `integration/engine` tests + `check_pack_intake_mutations.py`.
  4. `autoca/MANIFEST.sha256` goes stale -> Guard: run `autoca/make_manifest.py` & `--check`.
  5. `integration/MANIFEST.sha256` goes stale -> Guard: run `integration/make_manifest.py integration` & `--check`.
- **K. Failure analysis:** Fail-closed errors returned cleanly on malformed input; zero data mutation.

---

## DR-010: Phase 7 — Final 8 Contract/Rulepack Mutation Suites (`27/27` Repo-Wide) & `ops/loadtest` ASCII Digits

- **A. Problem statement:** Phase 6 left 8 mutation suites unrun (`rulepacks/_contracts/*`, `DEDVIA_FY2526`, `SALPERQ_FY2526`) and 2 `.isdigit()` calls in `ops/loadtest/load_runner.py:111,165`.
- **B. Facts from source files:** Verified directly via `grep` and executing all 8 scripts (`TOTAL_FAILED=0`) plus `ops/tests` (`3/3`), `DEDVIA_FY2526` (`235/235`), `SALPERQ_FY2526` (`9/9`).
- **C. Official source facts:** N/A (verification & input-hygiene completion).
- **D. Assumptions:** Keeping `ICI_0_1` frozen & byte-identical while running its mutation suite in temp copies preserves contract immutability.
- **E. Verification plan:** Verify `ops/make_manifest.py --check`, `scan_repo.py`, `git rev-parse HEAD:taxdesk == d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, commit & push `feat/platform-hardening-p5`.
- **F. Invariants:** `27/27` mutation suites exit `0`; zero non-ASCII `.isdigit()` sites remain across `integration/`, `autoca/`, `ops/`.
- **G. Alternatives considered:** Skip remaining 8 suites (leaves incomplete audit) vs run all 8 cleanly (selected).
- **H. Trade-offs:** Zero runtime risk, complete repo-wide mutation verification.
- **I. Selected design:** Run all 8 mutation suites + tighten `load_runner.py`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. `ops/MANIFEST.sha256` goes stale -> Guard: `ops/make_manifest.py --check`.
  2. Mutation script dirties working tree -> Guard: check `git status` before staging.
  3. Frozen `ICI_0_1` modified -> Guard: mutation runner mutates temp copies only; check `git status`.
  4. `load_runner.py` breaks `/proc` parsing -> Guard: `ops/tests` (`3/3` OK).
  5. Overclaiming exact kill count when script printed only last line -> Guard: report `rc=0` / exact printed string only.
- **K. Failure analysis:** Pure test-verification + ASCII-digit tightening; rollback is `git revert` on `ops/loadtest/load_runner.py` and `ops/MANIFEST.sha256`.

---

## DR-011: Phase 8 — Single-Client Formula Guard, `backup.py prune` CLI, `ops/loadtest` Manifest Sync, Print CSS & Escape Cancel

- **A. Problem statement:** After merging PR #2 (`8ad0d10`), four targeted gaps were discovered:
  1. `ops/loadtest/MANIFEST.sha256` became stale after Phase 7 tightened `ops/loadtest/load_runner.py`.
  2. `create_client` and `update_client` did not share `import_clients_csv`'s formula-injection prefix guard (`=`, `+`, `-`, `@`, `\t`, `\r`).
  3. `prune_expired_records()` existed only as an in-process store method, with no ops CLI (`backup.py prune --db <path>`).
  4. `web/` lacked `@media print` styling for clean `SC02`/`SC06` printing and an `Escape` shortcut to cancel the 2-step `Archive Return` confirmation.
- **B. Facts from source files:** Verified directly via repo-wide `MANIFEST.sha256` scan, `store.py:1364,1458`, `backup.py`, and `web/styles/main.css`.
- **C. Official source facts:** OWASP CSV Formula Injection defense; operational DB retention hygiene.
- **D. Assumptions:** `prune` only deletes rows where `expires_ms <= now_ms` (`idempotency_keys`) or `revoked_ms IS NOT NULL OR absolute_expires_ms <= now_ms` (`sessions`).
- **E. Verification plan:** RED→GREEN `test_phase8_polish.py`, `ops/loadtest` tests & mutations, `web/tests/check_mutations.py`, `web/tests/browser_e2e_slice1.py`, `integration/run_all_tests.py`, `autoca/tests`, and `scan_repo.py`.
- **F. Invariants:** Valid names like `"A-Z Traders"` allowed; formula-prefixed single-client names/refs rejected `422`; `@media print` keeps permanent `DRAFT` banner visible.
- **G. Alternatives considered:** Only fix `ops/loadtest` manifest vs bundle all 4 crisp items in Phase 8 (selected).
- **H. Trade-offs:** Minimal additive surface, zero breaking API changes.
- **I. Selected design:** `_reject_formula_prefix` in `store.py`, `prune_expired_auth_rows` in `sqlite_ops.py` + `backup.py prune`, `@media print` in `main.css`, `Escape` handler in `main.js`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. `backup.py prune` runs on missing DB -> Guard: raise `SQLiteOpsError` exit `2`.
  2. `create_client` rejects `"A-Z Traders"` -> Guard: check leading character only; test `"A-Z Traders"` returns `201`.
  3. `@media print` hides `.draft-banner` -> Guard: explicitly keep `.draft-banner` visible in `@media print`.
  4. `check_mutations.py` mutant targets shifted -> Guard: run `web/tests/check_mutations.py` (`22/22`) and `integration/platform/check_mutations.py` (`32/32`).
  5. `ops/loadtest` manifest still stale -> Guard: run `ops/loadtest/make_manifest.py --check`.
- **K. Failure analysis:** `prune_expired_auth_rows` uses `BEGIN IMMEDIATE` and rolls back on error.

---

## DR-012: Phase 9 — Strict Loopback `Host` & Port Bounds, `autoca` CSV `422` Guard, Single-Client Formula Check & `ops/MANIFEST.sha256` Sync

- **A. Problem statement:** Post-Phase 8 audit discovered 4 concrete integrity & security defects:
  1. `ops/MANIFEST.sha256` failed `--check` (`sha256 mismatch: loadtest/MANIFEST.sha256`) after Phase 8 updated `ops/loadtest/MANIFEST.sha256`.
  2. `autoca/backend/server.py:97-106` (`_host_allowed`) accepted malformed loopback `Host` headers (`127.0.0.1:evil`, `127.0.0.1:80@evil.invalid`, `[::1]evil`, `127.0.0.1:99999`, `127.0.0.1:१०`) and did not reject duplicate `Host` headers; `integration/platform/server.py:_extract_hostname` also did not bound port numbers to `1..65535`.
  3. `autoca/backend/importers.py:124` (`_read_csv_rows`) passed `io.StringIO(csv_text)` without `newline=""`, did not reject NUL bytes, and let `csv.Error` escape past `except ValueError` in `server.py:917` as `500 INTERNAL` instead of `422 VALIDATION_FAILED`.
  4. `autoca/backend/store_v3.py:522` (`create_client`) did not guard against spreadsheet formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) on `display_name`/`notes`, and `server.py:338` allowed non-canonical `Content-Length` values on bodyless methods only via string equality `!= "0"`.
- **B. Facts from source files:** Directly reproduced in current session (`_host_allowed('127.0.0.1:evil') == True`, `_host_allowed('[::1]evil') == True`, `_read_csv_rows('a,b\n1,\r=1+1\n')` raised `csv.Error` which is not a `ValueError`, `ops/make_manifest.py --check` returned exit `1`).
- **C. Official source facts:** RFC 9110 (Host header syntax, duplicate Host rejection), OWASP CSV Injection & Fail-Closed Input Validation.
- **D. Assumptions:** `1 <= port <= 65535` covers all valid TCP HTTP ports; `AUTOCA_ALLOWED_HOSTS` env override retains exact hostname allowlist matching without bypassing port/syntax validation.
- **E. Verification plan:** RED->GREEN regression tests in `autoca/tests/test_deep_adversarial_v10.py` and `integration/platform/test_slice1_edge_attacks.py`; rebuild `ops`, `autoca`, and `integration` manifests; run `autoca/tests` (all files + `check_mutations_autoca.py`), `integration/run_all_tests.py`, `integration/platform/check_mutations.py`, `ops/tests`, `scan_repo.py`, and restart/verify `8795`? (note: keep `taxdesk/` untouched!).
- **F. Invariants:** Valid `127.0.0.1:8795`, `[::1]:8795`, `localhost:8795`, and `"A-Z Traders"` continue to succeed; malformed/duplicate `Host` -> `421`/`400`; malformed CSV -> `422`; `ops/MANIFEST.sha256` matches all files.
- **G. Alternatives considered:** Ignore `autoca` since Slice 1 is primary (leaves real `500` crash & `Host` bypass open) vs surgical defense-in-depth fix (selected).
- **H. Trade-offs:** Minimal diff, zero extra dependencies, zero API breaking changes for valid inputs.
- **I. Selected design:** Strict `_host_allowed` + duplicate `Host` `400` in `autoca/backend/server.py`, port bounds `1..65535` in `integration/platform/server.py`, `newline=""` + NUL guard + `except csv.Error -> ValueError` in `autoca/backend/importers.py`, leading formula-prefix guard in `store_v3.py:create_client`, regenerate `ops/MANIFEST.sha256`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid IPv6 `[::1]:8795` rejected -> Guard: explicitly test `[::1]:8795` returns `True`/`200`.
  2. `AUTOCA_ALLOWED_HOSTS` breaks proxy host -> Guard: preserve env allowlist after syntax + port validation.
  3. Valid CSV with quoted multiline fields breaks -> Guard: `newline=""` is the official Python `csv` requirement for quoted newlines!
  4. Valid client notes starting with `"- "` rejected by `store_v3` -> Guard: audit existing `autoca/tests/` first; reject formula chars `=+-@\t\r` on `display_name` (and `notes` if no test violates).
  5. `ops/MANIFEST.sha256` / `autoca/MANIFEST.sha256` / `integration/MANIFEST.sha256` stale -> Guard: regenerate & `--check` all three.
- **K. Failure analysis:** Fail-closed HTTP `400`/`421`/`422`; zero data mutation on rejected requests.

---

## DR-013: Phase 10 — AutoCA `STAFF` BFLA Hardening, Strict JSON Bool/Int/String Guards & Complete Route×Role AuthZ Matrix

- **A. Problem statement:** Deep audit of `autoca/backend/server.py` discovered:
  1. `DELETE /api/v2/clients/{cid}` (`826`) and `DELETE /api/v2/returns/{rid}` (`740`) lacked `STAFF` least-privilege checks (`STAFF` could permanently delete clients, cascade-delete returns/tasks, or DPDP-delete saved returns!).
  2. `server.py` had NO AST/regex-enforced `Route × Role × Own/Other/Anon` authorization matrix test (unlike `integration/platform/test_authz_matrix.py`).
  3. Non-string `client_id` (`dict`/`list`) passed to `save_return`/`create_task` crashes SQLite (`InterfaceError` -> `500`), JSON bool `True` coerced silently to `1` on `expected_version`/`months_*`/`days_*`, and `limit`/`offset` query params accepted Unicode digits via `int(...)`.
- **B. Facts from source files:** Verified directly by reading `autoca/backend/server.py:585-930`, `autoca/backend/store_v3.py:475-525, 672-765`, and `autoca/tests/test_autoca_v9.py:95-100`.
- **C. Official source facts:** OWASP API Security Top 10 (API5:2023 Broken Function Level Authorization, API1:2023 BOLA) and ASVS Input Validation.
- **D. Assumptions:** `STAFF` keeps read/create/status-update access on clients, returns, and tasks inside their firm workspace (matching `test_autoca_v9.py`), while permanent destructive deletes (`clients`, `returns`, `me/erase`), tenant export (`me/export`), and staff invites (`firm/staff`) require non-`STAFF` (`FIRM_OWNER` / `INDIVIDUAL`).
- **E. Verification plan:** RED->GREEN `autoca/tests/test_authz_matrix_autoca.py` parsing EVERY `/api/v2/*` route literal from `autoca/backend/server.py` and exercising `ANON`, `INDIVIDUAL` (own/other), `FIRM_OWNER` (own/other), and `STAFF` + bool/dict/Unicode-digit attack probes. Re-run `autoca/tests`, `check_mutations_autoca.py`, `browser_qa.py`, `scan_repo.py`, and `autoca/make_manifest.py --check`.
- **F. Invariants:** Zero unregistered `/api/v2/*` routes; `STAFF` gets `403` on destructive deletes/export/erase/staff invite; cross-tenant access returns `404`; malformed `client_id`/`expected_version`/`limit`/`offset` return `422` (never `500`).
- **G. Alternatives considered:** Restrict `STAFF` from `clients`/`tasks` entirely (breaks `test_autoca_v9.py`) vs deny permanent destructive actions (`DELETE /clients/{id}`, `DELETE /returns/{id}`) to `STAFF` (selected).
- **H. Trade-offs:** Zero breaking change for valid `STAFF`, `FIRM_OWNER`, or `INDIVIDUAL` workflows; closes BFLA permanently.
- **I. Selected design:** Explicit `STAFF` `403` guards on `DELETE /api/v2/clients/{cid}` & `DELETE /api/v2/returns/{rid}`, `_parse_strict_int` / `_parse_qs_ascii_int` / `_parse_opt_str_id` helpers in `server.py`, and `autoca/tests/test_authz_matrix_autoca.py`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. `ANON` local demo `DELETE /api/v2/returns/{rid}` broken -> Guard: guard only when `u is not None and u["role"] == "STAFF"`, keeping `ten_local_demo` unchanged.
  2. Valid `expected_version: 1` rejected -> Guard: test `1` succeeds, `True` rejected `422`.
  3. Valid `client_id: null` or `""` rejected -> Guard: treat `None`/empty string as `None`, reject non-`str` types (`dict`/`list`/`int`/`bool`) with `422`.
  4. Route added in `server.py` later skips AuthZ test -> Guard: AST/regex extraction asserts exact set equality against `AUTHZ_ROUTES`.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: run `autoca/make_manifest.py` & `--check`.
- **K. Failure analysis:** All rejected calls fail closed (`401`/`403`/`404`/`422`) before any DB mutation.

---

## DR-014: Phase 11 — Eliminate Non-Scalar JSON `500 INTERNAL` Crash Vectors Across `autoca/backend/server.py`

- **A. Problem statement:** Auditing `autoca/backend/server.py` after Phase 10 uncovered 4 non-scalar JSON type-confusion bugs that trigger `500 INTERNAL` instead of `422 VALIDATION_FAILED`:
  1. `POST /api/v2/clients/bulk-status` calls `list(body.get("client_ids") or [])` (`TypeError` on `int`/`bool`, char-splitting on `str`).
  2. `POST /api/v2/clients` passes raw `body.get("pan")` into `_mask_pan()` (`AttributeError: 'dict' object has no attribute 'strip'`).
  3. `POST /api/v2/auth/register` passes raw `body.get("workspace_name")` into `workspace_name[:100]` (`TypeError: 'int' object is not subscriptable`).
  4. `POST /api/v2/firm/bulk-recompute` coerces non-string `dedup_key` via `str(...)` instead of rejecting with `422`.
- **B. Facts from source files:** Verified directly in `autoca/backend/server.py:498-503, 825-845, 916-922` and `autoca/backend/store_v3.py:88-96, 310`.
- **C. Official source facts:** OWASP API8:2023 Security Misconfiguration / ASVS V5 Input Validation (fail closed with `4xx`, never `500`).
- **D. Assumptions:** Valid `pan`, `workspace_name`, and `dedup_key` are JSON strings or `null`/omitted; valid `client_ids` is a JSON array of strings.
- **E. Verification plan:** RED->GREEN `AutoCAAuthZMatrixTests.test_03_fuzz_non_scalar_fields_never_500` testing `int`/`bool`/`dict`/`str` on all 4 endpoints plus `POST /api/v2/gst/prepare-and-reconcile` (`[123]` invoice element), verifying zero `500` responses (`422` expected).
- **F. Invariants:** None of the tested endpoints ever return `5xx` on malformed JSON types; valid string/list requests continue unchanged.
- **G. Alternatives considered:** Catch `TypeError`/`AttributeError` globally as `422` (masks real internal bugs!) vs explicit field-level validation (selected).
- **H. Trade-offs:** Zero masking of real server bugs, minimal diff using existing `_parse_opt_str_id` helper.
- **I. Selected design:** Explicit `_parse_opt_str_id` on `pan`/`workspace_name`/`dedup_key`, `isinstance(raw_ids, list) and all(isinstance(x, str) for x in raw_ids)` on `client_ids`, and `isinstance(inv, dict)` checks in `gst_engine` caller.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid `pan: null` rejected -> Guard: `_parse_opt_str_id` maps `None` -> `None`.
  2. Valid `client_ids: []` crashes -> Guard: allow empty list returning `updated: 0`.
  3. Valid `workspace_name: ""` rejected -> Guard: `_parse_opt_str_id` maps `""` -> `None` (falls back to `display_name`).
  4. Non-dict `outward_invoices: [123]` still `500` -> Guard: validate every invoice array element is a `dict`.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict `422 VALIDATION_FAILED` prior to DB write; zero state mutation.

---

## DR-015: Phase 12 — Strict Base64 PDF Decoding, Non-Silent GST Decimal Errors & `ops_v4.verified_restore` Temp Cleanup

- **A. Problem statement:** Auditing `autoca/backend/` (`server.py`, `ops_v4.py`, `gst_engine.py`, `doc_parser.py`, `ca_signoff.py`) uncovered 3 concrete reliability/integrity bugs:
  1. `autoca/backend/server.py:616` decoded `pdf_base64` with `base64.b64decode(...)` without `validate=True`, silently stripping invalid characters (`!@#$%`) instead of returning `422`.
  2. `autoca/backend/gst_engine.py:35-40` (`_d`) caught all exceptions and silently coerced invalid/non-finite strings (`"NaN"`, `"Infinity"`, `"abc"`) to `Decimal("0.00")`, violating Section 9 ("never silently convert invalid financial data to zero").
  3. `autoca/backend/ops_v4.py:105-116` (`verified_restore`) did not clean up the staged `.restore` temp file if `verify_sqlite_and_audit(stage)` or `os.replace` failed (unlike `online_backup`), and compared SHA-256 digests with `!=` instead of `hmac.compare_digest`.
- **B. Facts from source files:** Directly verified in `autoca/backend/server.py:616`, `autoca/backend/gst_engine.py:35-40`, and `autoca/backend/ops_v4.py:98-117`.
- **C. Official source facts:** OWASP File Upload / Input Validation & Master Prompt Section 9 financial arithmetic integrity.
- **D. Assumptions:** Missing/empty optional GST fields (`None`, `""`) remain `0.00`; whitespace inside MIME-wrapped base64 PDFs (`\r`, `\n`, ` `) is stripped before strict `validate=True` decoding.
- **E. Verification plan:** RED->GREEN test `test_phase12_pdf_b64_gst_decimal_and_restore_cleanup` in `autoca/tests/test_deep_adversarial_v10.py` verifying corrupted base64 PDF -> `422`, `"NaN"`/`"Infinity"`/`"abc"` GST invoice tax -> `422` (not silent `0.00`), and corrupted backup restore leaves zero `.restore` temp files behind. Re-run `autoca/tests`, `check_mutations_autoca.py`, `browser_qa.py`, `scan_repo.py`, and `autoca/make_manifest.py --check`.
- **F. Invariants:** Valid wrapped base64 PDFs still decode cleanly; empty optional GST fields default cleanly to `0.00`; failed restores never leak `.restore` temp files or overwrite `target_db`.
- **G. Alternatives considered:** Leave silent `0.00` in `gst_engine._d` (risks understated GSTR-1/3B tax liability!) vs fail closed `ValueError` (`422`) (selected).
- **H. Trade-offs:** Callers passing corrupted invoice strings now get explicit `422` instead of silently wrong tax totals.
- **I. Selected design:** Strip ASCII whitespace + `validate=True` in `server.py:616`, strict finite `Decimal` in `gst_engine.py:_d`, `try/except BaseException` stage cleanup + `hmac.compare_digest` in `ops_v4.py:verified_restore`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid multi-line MIME base64 PDF rejected -> Guard: strip `\r\n\t ` before `validate=True`; test multi-line base64 PDF returns `200`/`NOT_A_PDF` cleanly.
  2. Valid optional GST field `""` or `None` rejected -> Guard: keep `None`/empty string -> `ZERO`.
  3. Existing `target_db` overwritten on corrupt restore -> Guard: `verify_sqlite_and_audit(stage)` runs before `os.replace`, and `except BaseException` unlinks `stage`.
  4. Non-string `pdf_base64: 123` crashes `500` -> Guard: check `isinstance(raw_b64, str)` (returns `422`).
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict fail-closed errors (`422` / `RuntimeError`) with zero corrupted state or leaked temp files.

---

## DR-016: Phase 13 — Block `NaN` in Broker CSV, Close ERI Form 10E/67 Bypass & Reject Negative ITR-U Tax

- **A. Problem statement:** Direct auditing of `importers.py`, `eri_adapter.py`, and `planners.py` reproduced 3 real financial-correctness bugs:
  1. `autoca/backend/importers.py:29-33` (`_d`) accepted `NaN`/`Infinity`, allowing `parse_broker_pnl_csv` to emit `'stcg_111a': 'NaN'` and `'gain': 'NaN'` with `200 OK`.
  2. `autoca/backend/eri_adapter.py:86-90` (`validate_itr_preflight`) used forgiving `_d()` for `relief_89_1` and `ftc_form67`, so `"10,000.00"` or `"NaN"` silently became `0.00` and **bypassed mandatory `FORM_10E_MISSING` / `FORM_67_MISSING` blockers** (`blockers: []`).
  3. `autoca/backend/planners.py:162` (`estimate_itru_140b`) silently clamped negative `additional_tax_payable` / `additional_interest` (e.g., `-5000`) to `0.00` and returned `eligible: True`, even though s.139(8A) forbids ITR-U from reducing tax liability or claiming refunds.
- **B. Facts from source files:** Directly reproduced via `python3 -I -B` in current session (`NAN_CSV` returned `'stcg_111a': 'NaN'`; `ERI_COMMA_10E` returned `[]`; `ITRU_NEG_TAX` returned `'eligible': True`).
- **C. Official source facts:** Income-tax Act, 1961 s.139(8A)/s.140B (Finance Act 2025 48-month window, no liability reduction/refund), Rule 21AA (Form 10E for s.89(1)), Rule 128 (Form 67 for FTC), and Master Prompt Section 9.
- **D. Assumptions:** Empty/null/`"-"`/`"N/A"` cells inside broker/AIS CSV statements remain `0.00`; non-empty unparseable/non-finite numeric values fail closed with `ValueError` (`422`) or ERI pre-flight blockers.
- **E. Verification plan:** RED->GREEN `test_phase13_nan_csv_eri_form10e_bypass_and_itru_negative` in `autoca/tests/test_deep_adversarial_v10.py`, followed by full `autoca/tests`, `check_mutations_autoca.py`, `browser_qa.py`, `scan_repo.py`, and `autoca/make_manifest.py --check`.
- **F. Invariants:** Broker CSV never outputs `NaN`/`Infinity`; ERI pre-flight never silently skips `FORM_10E_MISSING`/`FORM_67_MISSING` on non-canonical or corrupted credit strings; ITR-U rejects negative tax/interest (`eligible: False`) and non-finite Decimals (`ValueError`).
- **G. Alternatives considered:** Silently strip commas in `eri_adapter` only (still hides `"NaN"`/`"abc"`!) vs fail closed with explicit `INVALID_CREDIT_VALUE` blocker when unparseable/non-finite (selected; comma-formatted `"10,000.00"` also triggers `INVALID_CREDIT_VALUE` instead of silently bypassing Form 10E!).
- **H. Trade-offs:** Zero silent compliance bypasses; clean `422`/blocker feedback.
- **I. Selected design:** Finite `Decimal` guard in `importers.py:_d` (plus `bool` check + `InvalidOperation -> ValueError`), `_d_strict` + explicit `INVALID_CREDIT_VALUE` blocker in `eri_adapter.py`, finite + non-negative check in `planners.py:estimate_itru_140b`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid broker CSV with `"-"` or `"N/A"` breaks -> Guard: preserve `("", "-", "N/A", "null", "None")` -> `ZERO`.
  2. Valid ERI payload with `credits: {}` or `relief_89_1: ""` wrongly blocked -> Guard: `_d_strict` treats `None`/`""` as `None` (no blocker).
  3. Valid ERI payload with `relief_89_1: "10000.00"` and `form_10e_filed: true` blocked -> Guard: test valid case passes.
  4. Valid ITR-U `additional_tax_payable: 0, additional_interest: 500` rejected -> Guard: only `< ZERO` triggers `eligible: False`.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict fail-closed validation prior to output/transmission; zero mutation.

---

## DR-017: Phase 14 — Strict Base64 & Version Validation in KMS Envelope and ETM1 Decrypt

- **A. Problem statement:** Final audit of `autoca/backend/kms_envelope.py`, `autoca/backend/store_v3.py`, `autoca/backend/export_html.py`, and `autoca/web/` found zero XSS/external-URL sinks across both frontends, and 2 subtle crypto-boundary gaps:
  1. `kms_envelope.py:_etm_unwrap` lacked `validate=True` and threw `UnicodeEncodeError` (instead of `KmsError`) on non-ASCII wrapped DEKs (`KMS1:1:१२`); `from_env()` lacked `.isascii() and .isdigit()` on `AUTOCA_MASTER_KEK_VERSION` and `validate=True` on `AUTOCA_MASTER_KEK_B64`.
  2. `store_v3.py:_etm_decrypt` lacked `validate=True` on `ETM1:` base64 payloads, silently stripping garbage characters instead of failing cleanly before HMAC verification.
- **B. Facts from source files:** Directly reproduced `KMS1:1:१२` raising `UnicodeEncodeError` instead of `KmsError`; verified `autoca/web/` and `web/src/` have zero `innerHTML`/`outerHTML`/`eval`/`http(s)://` sinks.
- **C. Official source facts:** OWASP Cryptographic Storage Cheat Sheet (fail closed with domain error on malformed envelopes; strict canonical base64).
- **D. Assumptions:** Standard RFC 4648 base64 emitted by `_etm_wrap` and `_etm_encrypt` always satisfies `validate=True`.
- **E. Verification plan:** RED->GREEN `test_phase14_kms_and_etm_strict_base64` in `autoca/tests/test_deep_adversarial_v10.py`, followed by `autoca/tests` (`66/66`), `check_mutations_autoca.py` (`20/20`), `scan_repo.py`, `autoca/make_manifest.py --check`, and `taxdesk/` seal check.
- **F. Invariants:** Valid `KMS1:` and `ETM1:` round-trips continue unchanged; corrupted/non-ASCII envelopes always raise `KmsError` / `ValueError`.
- **G. Alternatives considered:** Leave permissive `b64decode` (allows non-canonical malleable ciphertext text strings!) vs `validate=True` with clean domain error (selected).
- **H. Trade-offs:** Zero extra deps, zero compatibility impact on valid envelopes.
- **I. Selected design:** `validate=True` + `(ValueError, UnicodeEncodeError)` wrapping in `kms_envelope.py` (`_etm_unwrap`, `from_env`) and `store_v3.py` (`_etm_decrypt`).
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid wrapped DEK rejected -> Guard: round-trip wrap/unwrap tested in `test_autoca_v7.py` + `test_phase14`.
  2. Valid `ETM1:` encrypted return rejected -> Guard: `test_autoca_v3..v10` + `browser_qa.py`.
  3. `AUTOCA_MASTER_KEK_VERSION="१"` slips past `int()` -> Guard: strict `.isascii() and .isdigit()` raising `KmsError`.
  4. Non-canonical `ETM1:!!!` silently passes decoding -> Guard: assert `ValueError("Malformed base64")` immediately.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Fail closed prior to key material or HMAC processing; zero plaintext leakage.

---

## DR-018: Phase 15 — Canonical `verify_cursor` Base64url, `prepush` Manifest Path-Traversal & ASCII Size Guard, and `scan_repo` Verhoeff ASCII Digits

- **A. Problem statement:** Final deep scan of `integration/` found 3 concrete hardening gaps:
  1. `integration/platform/ids.py:115-116` (`verify_cursor`) decoded `b_raw`/`b_sig` via `base64.urlsafe_b64decode` without validating the URL-safe base64 alphabet, allowing `valid_cursor + "!!!"` to verify as authentic.
  2. `integration/prepush.py:131-135` (`verify_manifest_fallback`) allowed `../secret.txt` path traversal outside `target_dir` (2-column) / `repo_root` (3-column) and used unguarded `tokens[1].isdigit()`.
  3. `integration/scan_repo.py:226` (`verhoeff_ok`) used unguarded `number.isdigit()`, returning `True` for Devanagari digits (`100000000004` translated to Devanagari).
- **B. Facts from source files:** Directly reproduced in current session (`TAMPERED B64 CURSOR` returned `{'f': {}, 'r': '/x', 't': 't1'}`; `PREPUSH TRAVERSAL` returned `(True, 'manifest verified (1 entry/ies)')`; `DEVANAGARI verhoeff_ok` returned `True`).
- **C. Official source facts:** RFC 4648 base64url canonicalization, OWASP Path Traversal, and UIDAI ASCII 12-digit Aadhaar format.
- **D. Assumptions:** Legitimate 2-column manifests list files strictly inside `target_dir`; legitimate 3-column manifests list files strictly inside `repo_root`.
- **E. Verification plan:** RED->GREEN tests in `integration/platform/test_phase5_hardening.py` (`verify_cursor`), `integration/tests/test_prepush.py` (traversal + Devanagari size), and `integration/tests/test_scan_repo.py` (Devanagari `verhoeff_ok`). Re-run `integration/run_all_tests.py` (`16/16`), `integration/tests/check_mutations.py` (`32/32`), `integration/tests/check_prepush_mutations.py` (`22/22`), `integration/platform/check_mutations.py` (`32/32`), `integration/make_manifest.py integration --check`, and `scan_repo.py`.
- **F. Invariants:** Valid signed cursors & legitimate 2-col/3-col manifests continue passing; tampered base64url cursors return `None`; escaping manifest paths and non-ASCII sizes fail closed (`False`); `check_mutations.py` (`32/32`) and `check_prepush_mutations.py` (`22/22`) anchors stay intact.
- **G. Alternatives considered:** Only check `"!"` (incomplete) vs strict `^[A-Za-z0-9_-]+$` + canonical round-trip check (selected).
- **H. Trade-offs:** Zero extra deps, zero API change for valid tokens/manifests.
- **I. Selected design:** `_RE_B64URL` + re-encode canonical check in `ids.py:verify_cursor`, `relative_to` containment + `.isascii() and .isdigit()` in `prepush.py:verify_manifest_fallback`, `.isascii() and .isdigit()` in `scan_repo.py:verhoeff_ok`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid signed cursor rejected due to stripped `=` padding -> Guard: check `sign_cursor` output round-trips `base64.urlsafe_b64encode(...).rstrip(b"=")` exactly.
  2. Legitimate 3-col repo-relative manifest rejected -> Guard: bound 3-col entries to `repo_root.resolve()`, not `target_dir.resolve()`.
  3. Existing `check_prepush_mutations.py` anchor broken -> Guard: preserve lines `if not fpath.is_file():` etc. verbatim; run `22/22`.
  4. Existing `check_mutations.py` (`M16`) broken -> Guard: preserve `if verhoeff_ok(digits):` verbatim; run `32/32`.
  5. `integration/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Pure fail-closed validation; zero silent acceptance of tampered cursors or escaped paths.

---

## DR-019: Phase 16 — Close `triage_notice` ₹5L Comma/NaN Escalation Bypass, Cap `pdftotext` Output & Reset Desynced Engine Worker

- **A. Problem statement:** Deep audit of `intelligence.py`, `doc_parser.py`, and `engine_pool.py` reproduced 3 real defects:
  1. `autoca/backend/intelligence.py:451` (`triage_notice`) used forgiving `_d()`, so `demand_amount: "5,00,000.00"` silently zeroed to `0.00` and **bypassed the ₹2,00,000 `MANDATORY_CA` gate** (emitting `SELF_RESOLVABLE_DRAFT_REPLY`!), while `"NaN"` crashed with `decimal.InvalidOperation` (`500 INTERNAL`).
  2. `autoca/backend/doc_parser.py:100-108` (`extract_text_from_pdf_bytes`) invoked `pdftotext` with unbounded `capture_output=True`, risking excessive memory usage on crafted PDFs with huge layout whitespace.
  3. `autoca/backend/engine_pool.py:138` (`_CppWorker.exchange`) did not call `self.close(force=True)` if `raw.decode`/`json.loads` failed, risking reuse of a desynced daemon worker.
- **B. Facts from source files:** Directly reproduced via `python3 -I -B` in current session (`'5,00,000.00'` -> `demand= 0.00 ca_required= False mode= SELF_RESOLVABLE_DRAFT_REPLY`; `'NaN'` -> `InvalidOperation`).
- **C. Official source facts:** Master Prompt Section 9 & Section 10 (fail closed on corrupted financial amounts, bounded local document processing).
- **D. Assumptions:** Empty/missing `demand_amount` (`None`, `""`) defaults to `0.00`; valid Indian-grouped amounts (`"5,00,000.00"`) parse accurately so high demands escalate to `MANDATORY_CA`.
- **E. Verification plan:** RED->GREEN `test_phase16_notice_escalation_pdftotext_cap_and_worker_reset` in `autoca/tests/test_deep_adversarial_v10.py`, followed by `autoca/tests` (`67/67`), `check_mutations_autoca.py` (`20/20`), `browser_qa.py` (`31/31`), `autoca/make_manifest.py --check`, `scan_repo.py`, and restart `8795`.
- **F. Invariants:** `"5,00,000.00"` u/s 156 triggers `ca_required=True` + `CA_HANDOFF_BRIEF`; `"NaN"`/`"Infinity"`/`"abc"`/`"-100"`/`True` return `422` (`ValueError`); `pdftotext` output > `MAX_TOTAL_OUT_BYTES` returns `PDF_DECOMPRESSION_BOMB`; corrupt IPC JSON kills desynced worker before raising `EngineError`.
- **G. Alternatives considered:** Silently zero invalid `demand_amount` (bypasses CA escalation!) vs strict finite non-negative parser returning `ValueError` (`422`) (selected).
- **H. Trade-offs:** Zero breaking changes for valid inputs; malformed demand inputs now fail closed with `422`.
- **I. Selected design:** `_d_notice` in `intelligence.py:triage_notice`, `Popen` capped reader in `doc_parser.py`, `try/except (UnicodeDecodeError, json.JSONDecodeError)` calling `self.close(force=True)` in `engine_pool.py`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid `demand_amount: ""` or omitted fails -> Guard: keep `None`/`""` -> `ZERO`.
  2. Valid `"5,00,000.00"` rejected -> Guard: strip `,`/`₹`/`Rs.` before `Decimal`.
  3. `pdftotext` deadlocks on stderr full while reading stdout -> Guard: `stderr=subprocess.DEVNULL` or `communicate`/bounded timeout; actually wait — `stderr=subprocess.PIPE` can deadlock if unread, so read via small `communicate` or `tempfile`? Even cleaner: redirect stderr to a bounded temp file OR drain via `stdout=PIPE, stderr=PIPE` with a small background thread/selector! Actually `select` / `stderr=subprocess.PIPE` isn't needed if we pass `stderr=subprocess.PIPE` and `selectors` OR write stderr to `tempfile.TemporaryFile()`. Using `stdout=PIPE, stderr=TemporaryFile` avoids ANY deadlock AND checks `"Encrypted"` in stderr cleanly! Wait: zero temp file comment in `doc_parser.py:80` ("stdin, no temp files") — let's use `select.select` on `[stdout, stderr]` (POSIX Linux) with fallback to `capture_output` + length check! Zero temp files, zero deadlock!
  4. `_CppWorker` leaves zombie process on `json.JSONDecodeError` -> Guard: `self.close(force=True)` calls `kill()` + `wait(timeout=1.0)`.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict fail-closed errors (`422`, `PDF_DECOMPRESSION_BOMB`, `EngineError`); zero silent CA escalation bypass or leaked worker state.

---

## DR-020: Phase 17 — Close `reconcile_ais` ₹7L Comma-Formatted Under-Reporting & `NaN` Crash Bug

- **A. Problem statement:** Direct audit of `autoca/backend/intelligence.py:261-340` (`reconcile_ais`) reproduced two severe financial-reconciliation defects:
  1. `ais = {"salary": "12,00,000.00"}` against declared `500000.00` silently zeroed AIS salary to `0.00` and reported **`overall_status: "CLEAN"`** (`HIGHER_THAN_AIS`), hiding a **₹7,00,000 under-reporting notice risk**!
  2. `ais = {"salary": "NaN"}` crashed with **`decimal.InvalidOperation` (`500 INTERNAL`)**.
- **B. Facts from source files:** Directly reproduced via `python3 -I -B` in current session (`comma_salary -> CLEAN 0.00 HIGHER_THAN_AIS`; `nan_salary EXC: InvalidOperation`).
- **C. Official source facts:** Master Prompt Section 9 & Section 10 (never silently coerce corrupted/grouped financial amounts to `0.00`; fail closed with `422`).
- **D. Assumptions:** Empty/missing AIS fields (`None`, `""`) remain `0.00`; valid Indian-grouped numeric strings (`"12,00,000.00"`) parse accurately; `NaN`/`Infinity`/`"abc"`/negative/`bool` raise `ValueError` (`422`).
- **E. Verification plan:** RED->GREEN `test_phase17_reconcile_ais_comma_and_nan` in `autoca/tests/test_deep_adversarial_v10.py`, followed by `autoca/tests` (`68/68`), `check_mutations_autoca.py` (`20/20`), `browser_qa.py` (`31/31`), `autoca/make_manifest.py --check`, `scan_repo.py`, live `8795` restart & smoke check.
- **F. Invariants:** Under-reporting ₹5L vs ₹12L AIS flags `MISMATCH_HIGH_RISK` (`UNDER_REPORTED`, `-700000.00`); invalid/non-finite/negative/bool AIS or declared amounts return `422`.
- **G. Alternatives considered:** Silently strip commas in `reconcile_ais` only (still crashes on `"NaN"`!) vs reuse `_d_nonneg_strict` helper across `reconcile_ais` and `triage_notice` (selected).
- **H. Trade-offs:** Zero extra deps, zero breaking change for valid inputs; reuses exact Phase 16 helper cleanly.
- **I. Selected design:** Extract `_d_nonneg_strict(val, field)` in `intelligence.py` and use it in both `triage_notice` and `reconcile_ais` (for all `ais` and `declared` lines).
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid `ais: {}` with omitted fields fails -> Guard: `None`/`""` returns `ZERO`.
  2. Valid negative capital gain in `declared` rejected -> Wait! `stcg_111a`/`ltcg_112a` can be negative (capital loss) in declared returns, so use `allow_negative=True` for `declared` CG fields only or `allow_negative=False` for `ais`/salary/TDS/demand! Great catch!
  3. `"12,00,000.00"` still zeroed -> Guard: test asserts `overall_status == "MISMATCH_HIGH_RISK"` and `difference == "-700000.00"`.
  4. `triage_notice` regresses -> Guard: `test_phase16` runs right alongside `test_phase17`.
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict `422 VALIDATION_FAILED` prior to returning misleading `CLEAN` reconciliation.

---

## DR-021: Phase 18 — Fix Form 16 `metro_city: "false"` HRA Inflation, AIS Non-List `entries` `500` & `export_html` `None` Crash

- **A. Problem statement:** Direct audit of `importers.py` and `export_html.py` reproduced 3 real bugs:
  1. `autoca/backend/importers.py:331` (`parse_form16_payload`) used `bool(doc.get("metro_city", False))`, so `"metro_city": "false"` evaluated to **`True`** (wrongly applying 50% metro HRA cap instead of 40% non-metro!).
  2. `autoca/backend/importers.py:409` (`parse_ais_statement`) iterated `doc.get("entries") or []` without checking `isinstance(..., list)`, crashing with `TypeError` (`500`) on `{"entries": 123}`.
  3. `autoca/backend/export_html.py:86` (`render_a4_report`) called `Decimal(str(rn.get(k, "0.00")))`, crashing with `InvalidOperation` if a key is explicitly present with value `None`.
- **B. Facts from source files:** Directly reproduced in current session (`METRO_STR_FALSE: True`; `AIS_ENTRIES_123: TypeError`; `EXPORT_NONE: InvalidOperation`).
- **C. Official source facts:** Income-tax Rules, 1962 Rule 2A (HRA exemption 50% metro vs 40% non-metro) and fail-closed input validation.
- **D. Assumptions:** `metro_city` in Form 16 JSON accepts JSON booleans (`true`/`false`), or canonical strings (`"true"`/`"false"`/`"yes"`/`"no"`/`"1"`/`"0"`), rejecting ambiguous values with `ValueError` (`422`).
- **E. Verification plan:** RED->GREEN `test_phase18_form16_metro_ais_entries_and_export_none` in `autoca/tests/test_deep_adversarial_v10.py`, followed by `autoca/tests` (`69/69`), `check_mutations_autoca.py` (`20/20`), `browser_qa.py` (`31/31`), `autoca/make_manifest.py --check`, `scan_repo.py`, live `8795` smoke check.
- **F. Invariants:** `"metro_city": "false"` -> `False`; `"metro_city": "maybe"` -> `422`; `{"entries": 123}` -> `422`; `render_a4_report` handles `None` field cleanly as `0.00` without crashing.
- **G. Alternatives considered:** Reject string `"false"` completely (could break exported CSV-to-JSON forms) vs strict canonical boolean parser `_parse_bool_strict` (selected).
- **H. Trade-offs:** Zero extra deps, zero breaking change for valid inputs.
- **I. Selected design:** `_parse_bool_strict` in `importers.py`, `isinstance(entries, list)` check in `parse_ais_statement`, and `_is_nonzero_money` safe helper in `export_html.py`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Valid `metro_city: true` / `false` / omitted breaks -> Guard: explicitly test all 3 + `"false"`.
  2. Valid `entries` omitted breaks -> Guard: `None` defaults to `[]`.
  3. Valid `"entries": ["garbage"]` crashes -> Guard: existing `if not isinstance(entry, dict): continue` preserved.
  4. `render_a4_report` hides real `NaN`? -> Guard: `_is_nonzero_money` shows any non-zero or unparseable row rather than silently hiding corrupted output!
  5. `autoca/MANIFEST.sha256` goes stale -> Guard: rebuild & `--check`.
- **K. Failure analysis:** Strict `422` on malformed Form 16/AIS inputs; safe non-crashing rendering on draft HTML packets.

---

## DR-022: Phase 19 — Dual-Engine Differential Verifier (C++20 vs Python Rulepacks), Formal Case-State Machine & Escalation Telemetry

- **A. Problem statement:** AutoCA's C++20 `__int128` engine and TaxDesk's Python `Decimal` modular rulepack pipeline (`integration/engine/orchestrator.py`) previously had no runtime cross-verification layer, no formal case-decision state machine, no structured discrepancy/escalation ledger, and no `docs/tax-engine/` specification set. Meanwhile, human practicing CA approvals remain `0/30` golden & `0/12` ITR — we must strengthen automated mathematical verification **without** fabricating CA approvals or bypassing result gates.
- **B. Facts from source files:**
  - Live cross-check executed in current session across all 30 golden cases (`taxdesk/golden_cases_v0.json`, read-only): **25/25** eligible cases (`G01`..`G24` 8 fields each, `G30` DUAL 16 fields = `208/208` exact assertions) matched **to the single paisa** between C++20 and Python rulepacks; 5 cases (`G25`..`G29`) were honestly `SCOPE_BLOCKED` by M1 Python rulepacks.
  - Seeded 150-case dual-regime differential fuzz (cloned G30 schema across age cliffs `1966-03-31`/`04-01`, `1946-03-31`/`04-01`, 87A cliff, `80TTA`/`80TTB`, `80C`/`80D`/`80CCD(1B)`): **147 matched, 0 mismatches, 3 `SURCHARGE_RANGE_NOT_IN_M1` blocked, 0 errors**.
- **C. Official source facts:** Preserves existing act separation (`FY2025-26` ITA 1961 vs `TY2026-27` ITA 2025) and existing `SECONDARY_SOURCE` / `NEEDS_VERIFICATION` tags without inventing legal citations.
- **D. Assumptions:** When a request maps cleanly to `RETURN_INPUT_V1` (`FY2025-26` salary/HP/interest/deductions), Path B runs as an independent cross-check; `TY2026-27` or out-of-M1-scope requests record `SCOPE_OUTSIDE_PATH_B` honestly rather than claiming dual-engine agreement.
- **E. Verification plan:** RED->GREEN `autoca/tests/test_verifier_dual_engine.py` covering state-machine illegal transitions, 30 golden cases, 50-case dual-engine differential fuzz, fault-injected ₹1.00 discrepancy -> `VERIFICATION_FAILED`, metamorphic properties (monotonic salary, reorder invariance, determinism), unknown completeness -> never zeroed, and live HTTP `/api/v2/compute/verified` + `/api/v2/verifier/metrics`.
- **F. Invariants:**
  - `claims.independent_ca_approved`, `claims.approved`, `claims.filing_ready`, `claims.production_ready` are **ALWAYS `false`**.
  - Discrepancy >= ₹0.01 between Path A and Path B forces `VERIFICATION_FAILED` + `ca_review_required=True`.
  - `VERIFICATION_FAILED` cannot transition to `VERIFIED_AUTOMATED` or `READY_FOR_NEXT_AUTHORIZED_STEP`.
  - `ca_escalation_rate_pct` is computed strictly from live measured counts (`numerator / denominator * 100`, `None` when denominator == 0).
- **G. Alternatives considered:** Re-running C++20 engine twice (NOT independent!) vs cross-checking C++20 `__int128` against Python `Decimal` modular rulepacks (selected — genuinely independent languages, data structures, and implementations).
- **H. Trade-offs:** Calling Path B adds a few ms on `/api/v2/compute/verified` while leaving ultra-fast `/api/v2/compute` untouched.
- **I. Selected design:** New pure-stdlib `autoca/backend/verifier.py`, wired at `POST /api/v2/compute/verified` & `GET /api/v2/verifier/metrics` in `autoca/backend/server.py`, registered in `test_authz_matrix_autoca.py` (45 routes), plus `docs/tax-engine/{ARCHITECTURE,RULE_CATALOG,COMPLEXITY_MATRIX,ESCALATION_POLICY,VERIFICATION_MODEL}.md`.
- **J. Pre-mortem (5 incident modes + guards):**
  1. Missing field in Path A or Path B silently skipped -> Guard: assert all 8 required fields exist before recording `DUAL_ENGINE_MATCH`.
  2. Dual-engine verification mislabelled as CA approval -> Guard: lock all statutory approval flags to `False` and assert in tests.
  3. Unknown completeness coerced to `0.00` -> Guard: route `UNKNOWN` directly to `DATA_INCOMPLETE` + `CA_REVIEW_REQUIRED`.
  4. Orchestrator import mutates `sys.path` or fails in isolated mode -> Guard: lazy-load `Orchestrator` with explicit repo root, record `PATH_B_UNAVAILABLE` if ever absent (never silently mark matched).
  5. Unbounded telemetry memory growth -> Guard: counters + capped fixed-key `reason_counts` dict (zero raw inputs/PII stored).
- **K. Failure analysis:** Any Path A/B exception or discrepancy fails closed (`VERIFICATION_FAILED` / `CA_REVIEW_REQUIRED`), never releasing an unverified result as `VERIFIED_AUTOMATED`.

---

## DR-023: Phase 20 — Blocker-Closure Hardening (`B1..B7`), MariaDB 11.8 vs MySQL 8.4 Finding & STAFF Policy Documentation

- **A. Problem statement:** Execute every safe local engineering, security, testing, and documentation action across Blockers 1–7 in strict order while keeping every real external blocker honestly `BLOCKED` and never weakening result gates or modifying sealed `taxdesk/`.
- **B. Facts verified from code & live execution:**
  - Blocker 1: `docs/ca_review/verify_review.py:52` accepted Unicode digits (`ch.isdigit()`) and self-approval names; `autoca/backend/ca_signoff.py` accepted `"000000"` membership and omitted `ca_name` checks.
  - Blocker 2: `autoca/backend/eri_adapter.py` lacked a strict draft ITR schedule JSON schema validator; official `Schema.zip` checksums and TY 2026-27 final schemas are not archived locally.
  - Blocker 3: Local sandbox provides **`mysqld 11.8.9-MariaDB-4`** (NOT Oracle MySQL `8.4`). Naive `REPEATABLE-READ` concurrent read-modify-write threw `OperationalError(1020)` (`innodb_snapshot_isolation=ON`), differing from MySQL `8.4` silent overwrite; singleton `control_lock FOR UPDATE` + optimistic `version` prevented all lost updates (`20/20`).
  - Blocker 4: `LocalEnvKekProvider` verified (`v1->v2` + cross-tenant `KmsError`); `AwsKmsAdapterStub` stays `cloud_kms_configured: false`; `autoca/deploy/nginx.conf.example` tightened to match `ops/nginx_taxdesk.conf.template`.
  - Blocker 5: No automated check blocked placeholder `grievance-placeholder@example.invalid` or `DRAFT_NOT_LAUNCHED` from passing launch checks -> added `integration/platform/launch_gate_check.py` (exits `1` / `LAUNCH_BLOCKED`).
  - Blocker 6: `autoca/backend/doc_parser.py` silently zeroed missing Form 16/CAS fields and fabricated `basic_plus_da = 50%`; `autoca/web/src/app.js` auto-ran `runCompute()` after PDF parse. Both fixed; `tesseract` is missing locally.
  - Blocker 7: Re-verified `test_slice1_pricing_ops.py` (`4/4` OK); live payment gateway, CA fulfilment, and WhatsApp Business API remain disabled.
  - **`autoca/` `STAFF` policy decision (preserved, documented):** Permanent deletes (`DELETE /api/v2/clients/{cid}`, `DELETE /api/v2/returns/{rid}`) remain `403` for `STAFF`; own-firm client status updates (`PATCH /api/v2/clients/{cid}`, `bulk-status`) remain permitted so junior firm staff can advance intake/docs workflow; cross-firm access stays `404`. Policy is unchanged pending explicit founder sign-off.
- **C. Invariants:** `taxdesk/` git tree SHA-1 unchanged (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), `0/30` golden & `0/12` ITR blank, `mysql_evidence_current_for_this_jar: false`, `cloud_kms_configured: false`, `live_payments_released: false`, `production_ready: false`.

---

## DR-024: Phase 21 — Independent Python Verifier v2 (Surcharge/CG/44AD/44ADA/TY26-27) & Live UI Verifier Transparency Card

- **A. Problem statement:** After Phase 19, `ASSEMBLER_FY2526` only covered M1 salary/interest cases (`25/30` golden), leaving surcharge cliffs, Capital Gains (`111A`/`112A`/`112`/`VDA`/buyback), presumptive business (`44AD`/`44ADA`), and `TY2026-27` (`ITA 2025`) with single-engine coverage (`SCOPE_OUTSIDE_PATH_B`). Also `autoca/web/` did not expose live `/api/v2/verifier/metrics` or a one-click dual-engine cross-check.
- **B. Design:**
  - New `autoca/backend/py_verifier_v2.py`: pure-Python exact integer-paise verifier reading ONLY versioned JSON params (`params_fy2526.json` / `params_ty2627.json`) with zero calls to the C++20 binary; checks **14 statutory fields per regime (`28` in `BOTH`)**.
  - `autoca/backend/verifier.py`: preserves `ASSEMBLER_FY2526_RULEPACKS` as primary Path B v1 (`25/25`), runs `PY_VERIFIER_V2_DECIMAL` automatically for `PATH_B_SCOPE_BLOCKED` (excluding `INFORMATION_REQUIRED`) and `SCOPE_OUTSIDE_PATH_B`, and checks `income_completeness == "UNKNOWN"` + `fact_status.{salary,interest} == "UNKNOWN"` so `G29` routes strictly to `CA_REVIEW_REQUIRED` (`DATA_INCOMPLETE`), while keeping `G30` (`deductions: UNKNOWN`) compatible with `ADR-011`.
  - `autoca/web/`: CSP-safe live card (`#verifier-card`) showing `GET /api/v2/verifier/metrics` (`Processed (Live)`, `Dual-Engine Matched`, `Verification Failed`, `CA Review Rate`, `0.001%` aspirational target, `independent_ca_approved=false`) and `#btn-dual-verify` invoking `POST /api/v2/compute/verified` with EN/HI (`DRAFT_TRANSLATION`) labels.
- **C. Invariants:** `claims.independent_ca_approved`, `approved`, `filing_ready`, `production_ready` remain `false`; any mismatch >= ₹0.01 trips `VERIFICATION_FAILED` + `CA_REVIEW_REQUIRED`; `G29` never promoted to `VERIFIED_AUTOMATED`.
- **D. Evidence:** `30/30` golden (`25` v1 + `4` v2 + `1` `G29` `CA_REVIEW_REQUIRED`, `0` diff), `12/12` complex scenarios (`28/28` fields, `0` diff), `200/200` complex fuzz (`0` diff), surcharge fault injection -> `VERIFICATION_FAILED`, `80/80` `autoca/tests`, `32/32` `browser_qa.py`, `57` manifest files, `scan_repo: CLEAN`.

---

## DR-025: Phase 22 — Extreme Backend Architecture (RuleRegistry, 15-Node DAG Orchestrator, LossLedger & O(N) TDS Reconciler)

- **A. Problem statement:** Phases 19–21 delivered dual-engine verification across complex Indian tax rules, but lacked (1) an immutable versioned rule-set registry with snapshot diffing, (2) a DAG-based case decomposition orchestrator with cycle detection, selective head execution, tenant-scoped memoization, fault isolation, and first-diverging-node localization, (3) a standalone exact-paise loss ledger with statutory expiry & duplicate-claim prevention, and (4) an `O(N)` multi-source Form 16/16A/26AS/AIS TDS/TCS reconciler.
- **B. Design:**
  - `autoca/backend/rule_registry.py`: frozen `RuleSetRecord`/`RuleEntry`, canonical `ruleset_sha256` (`parse_float=Decimal`), Asia/Kolkata `income_date` resolution, explicit 12-stage `STATUTORY_ORDER`, `diff_computation_snapshots()`.
  - `autoca/backend/dag_orchestrator.py`: 15-node Kahn topological DAG, `CircularDependencyError`, selective optional-head skipping, bounded LRU `DagNodeCache` (`4096` entries, strictly keyed by server-derived `tenant_scope` + `period` + `ruleset_sha256` + `engine_version` + `node_id` + `slice_sha256` + `upstream_hashes`), fault isolation (`DAG_NODE_FAILURE` -> `BLOCKED`, zero trace leak), `locate_first_diverging_node()`.
  - `autoca/backend/loss_ledger.py`: exact-paise FIFO-by-expiry ledger (`8`-yr HP/Biz/STCL/LTCL, `4`-yr Speculative, `0`-yr VDA u/s `115BBH`, `s.80` belated lock except HP, `s.71(2A)` no salary offset, unique `claim_id`).
  - `autoca/backend/tds_recon.py`: `O(N)` exact deduplication, PAN/TAN/period validation, `unmatched_credits_auto_confirmed: false`; unresolved anomalies downgrade DAG `VERIFIED_AUTOMATED` -> `CA_REVIEW_REQUIRED`.
  - Wired `GET /api/v2/rules/catalog` and `POST /api/v2/dag/execute` (server-derived `tenant_scope` from authenticated user or `"demo_public"`, never caller-spoofable!) into `autoca/backend/server.py` and locked all **47** routes in `test_authz_matrix_autoca.py`.
- **C. Invariants:** Zero LLM involvement, zero float money, zero cross-tenant cache hits, `production_eligible_rules == 0`, `claims.independent_ca_approved == false`, sealed `taxdesk/` untouched (same tree SHA-1 as baseline `d7a3622e...`).

---

## DR-026: Phase 23 — 1,950-Case Autonomous HTTP Simulation Bug Fixes (`BUG-P23-01/02/03`)

- **A. Problem statement:** Large-scale real-HTTP simulation (`simulate_1950_cases.py`, seed `20261224`) caught two silent-coercion bugs missed by static review: `POST /api/v2/compute/verified` silently fell back `FY2099-00` to `FY2025-26` (`200`), and `/compute`, `/compute/verified`, `/dag/execute` silently clamped negative `gross_salary: "-100.00"` to `0.00` (`200 VERIFIED_AUTOMATED`).
- **B. Root-cause fix:**
  - `verifier.py:classify_tax_case` and `cross_verify_return`: strict period allowlist (`ValueError` -> `422`), unpacking `RETURN_INPUT_V1` dict `period` (`income_fy`/`tax_year`/`act`) cleanly (`BUG-P23-01` & `BUG-P23-03`).
  - `server.py:_validate_non_negative_salary` + `py_verifier_v2.py`: reject negative salary components (`gross_salary`, `perquisites`, `basic_plus_da`, `hra_received`, `rent_paid`, `professional_tax`, `employer_nps_80ccd2`) with `422`, while keeping business/CG losses signed.
- **C. Evidence:** `88/88` `autoca/tests` OK (`8.449s`), **`1,950/1,950` simulation PASS (`0` failed, `19.162s`)**, 7 reports written under `docs/testing/`.

---

## DR-027: Phase 24 — Complete Indian Tax Domain Audit (`BUG-P24-01..08`) & GST Hot-Path Tuning

- **A. Problem statement:** Domain-level audit (`audit_tax_domains_p24.py`, `1,650` cases across GST/TDS/ITR/CG/44AD/Regime/Complex/Invalid) exposed silent coercions across `gst_engine.py` (negative taxable/rates/ITC/tolerance/TDS, B2C CN routed to `CDNR`, omitted `duplicate_books_skipped`, clamped excess CN), `importers.py` (negative broker/Form 16/AIS amounts, falsy `0` fallthrough, missing realized-PnL date warnings), and `server.py` (`tolerance_inr: 0` override, unvalidated non-salary heads and `taxpayer.residency`).
- **B. Root-cause fix & regression guard:** Hardened all 3 modules to fail closed (`422`) while preserving legitimate negative CG/business/F&O losses, the `NON_RESIDENT` alias, and the 4 boolean `deductions` flags (`parents_senior`, `severe_disability`, `ddb_senior`, `is_govt_employer`). Confirmed GST 2.0 `40%` slab (56th Council eff. `2025-09-22`), statutory `s.288A/B` truncation-before-rounding, and `RNOR` `s.87A` eligibility. Added per-call buyer GSTIN cache, ASCII `_norm_inv` fast path, and tuple `idx_2b` cache in `gst_engine.py`.
- **C. Evidence:** `1,650/1,650` Phase 24 audit PASS, `1,950/1,950` Phase 23 regression PASS, `93/93` `autoca/tests` OK, 10k GST prepare `161.36ms` / recon `77.03ms` / TDS recon `43.10ms` (`NOT_REPRESENTATIVE`), 11 reports in `docs/tax-audit/`. `0/30` golden & `0/12` ITR remain `DRAFT_UNAPPROVED`.

---

## DR-028: Phase 25 — Final Completion Closure & Local-Only Commit Boundary

- **A. Scope:** UI↔API cross-check flagged `/api/v2/dag/execute` and `/api/v2/rules/catalog` unconnected in `autoca/web/`, plus open Phase 24 items `BUG-P24-09`, `BUG-P24-10`, `BUG-P24-11`, and `194S` non-specified threshold.
- **B. Changes:** Fixed all 4 backend items cleanly (escalating `TY2026-27` promoter buybacks to `CA_REVIEW_REQUIRED` rather than fabricating unverified FA 2026 additional-tax math), wired live CSP-safe `#btn-run-dag` & `#btn-load-rules` buttons using exact API keys (`dag_stats.nodes_total`, `rulesets[period].ruleset_sha256`), added `<select>` `aria-label`, and authored `FINAL_COMPLETION_MATRIX.md` + `FINAL_APPLICATION_READINESS_REPORT.md`.
- **C. Governance:** Per Phase 25 change-management rule ("Do not push or merge without explicit authorization"), Phase 25 changes are committed locally on `feat/blocker-closure-b1-b7` only (no push, no PR merge, sealed `taxdesk/` untouched at `d7a3622e...`).

---

## DR-029: Phase 26 — Final Release Certification (`BUG-P26-01/02`) & Verdict

- **A. Findings fixed:** `8790` (`integration/platform/router.py`) and `8795` (`autoca/backend/server.py`) lacked `X-Frame-Options: DENY` and `Permissions-Policy: camera=(), microphone=(), geolocation=()` (`BUG-P26-01`); `autoca/web/index.html` lacked an `<h1>` landmark and `aria-label` on 3 textareas (`BUG-P26-02`).
- **B. Certification evidence:** Executed `certify_release_p26.py` covering SQLite WAL restart durability, `10/10` hand-worked `FY2025-26` `NEW` checks, RBAC/cross-firm/fake-CA checks, **Chromium `156`** (`9/9` tabs, `6/6` viewports `0 px`, a11y pass, reload session persistence `true`), and **Firefox `153.8.0esr`** (`PASS`, `0 px` at `390px`). Found zero Android/PWA/CI workflow files.
- **C. Final verdict:** **`NOT_READY_FOR_PUBLIC_RELEASE`** (`LAUNCH_BLOCKED` pending 7 external dependencies: `0/30` golden & `0/12` ITR CA sign-offs, official CBDT `Schema.zip`/ERI, Oracle MySQL `8.4`, cloud KMS/prod infra, DPDP legal/Grievance Officer/Hindi review, local OCR, live PG/WhatsApp). Committed locally only (no push/merge).

---

## DR-030: Phase 27 — Remaining Local Backlog Closure (`KI-01`, `KI-02`, `KI-06`, `KI-08`)

- **A. Changes:** Implemented `.github/workflows/ci.yml` (`contents: read`), persistent tenant-isolated `loss_ledger_entries` SQLite WAL table + `/api/v2/losses` API (DPDP erasure wired, `STAFF` `DELETE` `403`), verified FA 2025/2026 `compute_tcs_compliance()` (`206C(1G)`/`(1F)`/`(1)`/`(1H)` abolished) + `build_quarterly_tds_summary()`, PWA `manifest.webmanifest` + `icon.svg` (no private-data SW cache), Bulk Client Status UI, and compact `.tab-btn` styling.
- **B. Bug caught & fixed during execution:** Initial `store_v3.py` draft called `self._append_audit` instead of `self._audit_locked`; caught immediately by `test_p27_remaining_work.py` (`500` -> `201`), fixed, and re-verified.
- **C. Evidence:** `102/102` `autoca/tests` (all `51` routes in AuthZ matrix), `1,650/1,650`, `1,950/1,950`, `certify_release_p26.py` PASS, `browser_qa.py` `32/32`, live `#btn-run-tcs` & `#btn-add-loss` OK, `scan_repo.py` `CLEAN`, `AUTOCA_MANIFEST` `70` files. Only the 7 real external blockers remain before `PUBLIC_RELEASE`.

---

## DR-031: Phase 28 — OCI Deployment Artifacts, Draft-Safe SEO & Official Play Policy Check

- **A. Changes:** Added `.dockerignore`, `autoca/deploy/{.env.example,backup.sh,restore.sh,healthcheck.sh}`, `:80->:443` + `Permissions-Policy` in `nginx.conf.example`, CI seal/`bash -n`/`launch_gate_check` steps, `autoca/web/{robots.txt,sitemap.xml}`, and `.txt`/`.xml` MIME mappings.
- **B. Hygiene fix:** Initial draft `<link rel="canonical" href="https://tax.example.invalid/">` failed `test_web_static_csp_hygiene` & `test_v3_web_files_csp_and_no_external_urls`; removed from draft `index.html` and moved to launch-day checklist in `GOOGLE_SEARCH_READINESS.md` (zero tests weakened; `noindex, nofollow` kept active).
- **C. Evidence:** `nginx -t` OK, `backup.sh`/`restore.sh`/tamper-reject OK, `healthcheck.sh` OK, `102/102` `autoca/tests`, `32/32` `browser_qa.py`. Verified Play API 36 deadline (`2026-08-31`) via `developer.android.com`. `docker` build honestly `NOT_RUN`. Committed locally only (no push/merge/deploy).

---

## DR-032: Phase 29 — Deep 30-Golden/12-ITR Audit (`BUG-P29-01..04`) & High-Complexity Backend Upgrades

- **A. Statutory bugs caught & fixed (`RED -> GREEN`):**
  1. `BUG-P29-01` (`G30`): Incomplete `OLD` deduction inventory (`fact_status.deductions=UNKNOWN` / `None` core keys / `deduction_inventory_complete=false`) now suppresses `comparison.cheaper_regime` and escalates `CA_REVIEW_REQUIRED` (`DEDUCTION_INVENTORY_INCOMPLETE`).
  2. `BUG-P29-02` (`G27`): `from_return_input_v1` now maps `unmodelled_income.112A_LTCG` instead of dropping to `0.00`; unmapped `screening.capital_gains=true` escalates (`UNMODELED_CAPITAL_GAINS_FLAG`).
  3. `BUG-P29-03` (`F02`): CBDT Notification No. 45/2026 (G.S.R. 226(E), `2026-03-30`) expanded AY 2026-27 `ITR-1`/`ITR-4` to **<=2 house properties** (`hp_count > 2` pushes to `ITR-2`/`ITR-3`).
  4. `BUG-P29-04` (`F10`): Fixed dead `ITR-4` branch for presumptive `44AD`/`44ADA` + `LTCG 112A <= Rs 1.25L` and added missing `ROR`/agri/`115BB`/`115BBJ`/`hp_cf_out` guards.
- **B. Complex backend upgrades:** Persistent `LossLedger` auto-hydration inside authenticated `POST /api/v2/dag/execute` (read-only FIFO preview, tenant-isolated cache), corporate actions (`BONUS`/`SPLIT`/`RIGHTS`/`DEMERGER s.49(2C)/(2D)`), Rule 115 `TTBR` FX helper (zero fabricated FX rates), GST cess + `GSTR-9` annual summary + `INV-01 v1.1` draft validator (`irp_signed=false`), and TDS pre-FVU check (`fvu_validated=false`).
- **C. Evidence & honesty:** `30/30` golden (`24/24` 3-way match, `G29`/`G30` escalated), `12/12 + 6` ITR, `600/600` extreme multi-head (`1,493.9 RPS`), `108/108` unit (56/56 AuthZ routes), `ASan CLEAN`, `1,650/1,650`, `1,950/1,950`. `0/30` golden & `0/12` ITR remain `PENDING` / blank for external practicing CA sign-off pre-deploy.

---

## DR-033: Phase 30 — Unified Complex Auto-Solver & CSP-Safe UI Wiring for Phase 29/30 Tools

- **A. Scope:** User requested backend code solving very-high-complexity tax problems automatically while skipping true `0.001%` CA cases (without fabricating ICAI COP/UDIN sign-offs).
- **B. Implementation:** Added `autoca/backend/complex_solver.py` (`compute_relief_89_1_rule21a` FY 2020-21..2025-26 slabs + explicit override, `optimize_cg_exemptions` `s.54`/`54EC` Rs 50L/`54F` Rs 10Cr, `estimate_fa2026_promoter_buyback` `22%/30%` effective rate while keeping `CA_REVIEW_REQUIRED` locked, and `solve_complex_tax_case` chaining corporate actions + broker FIFO + Rule 115 `TTBR` + `s.89(1)` + CG exemptions + persistent `LossLedger` hydration + 15-node dual-engine DAG + AIS). Wired `POST /api/v2/complex/solve` + `GET /api/v2/complex/demo` (**58/58** AuthZ routes) and CSP-safe UI controls for all 6 Phase 29/30 tools inside `import` & `gst` tabs (preserving single-row 9-tab layout).
- **C. Live browser fix:** Live Chromium click caught wrong Mod-36 check digit (`29ABCDE1234F1Z5`) in default `#einvoice-input` JSON textarea; replaced with exact `29ABCDE1234F1ZW` / `29AAAAA0000A1ZY`. `0/30` golden & `0/12` ITR remain `PENDING`.

---

## DR-034: Phase 31 — Deterministic Critical-Thinking Advisor & Push of `feat/blocker-closure-b1-b7`

- **A. Scope:** Implement remaining deterministic CA-grade critical-thinking planning/risk engines locally (`zero LLM`) and push `feat/blocker-closure-b1-b7` (`P25..P31`) to GitHub per user authorization (no push/merge to `main`).
- **B. Implementation:** Added `autoca/backend/advanced_tax_ai.py` (`plan_3yr_regime_lockin_10iea`, `optimize_tax_loss_and_112a_harvesting`, `classify_gifts_56_2_x`, `check_clubbing_64_traps`, `check_15g_15h_and_197`, `audit_prefiling_red_flags` 12-rule `s.143(1)/148A/270A` risk score). Wired `POST /api/v2/advisor/critical-check` & `GET /api/v2/advisor/demo` (**60/60** AuthZ routes) + CSP-safe UI card in Tax Saver tab.
- **C. External blockers preserved honestly:** `0/30` golden & `0/12` ITR CA sign-offs, official CBDT `Schema.zip`/ERI, Oracle MySQL `8.4`, Cloud KMS/TLS/prod benchmarks, legal counsel/Grievance Officer/`hi.json`, local Tesseract OCR (`tesseract`/`docker`/`podman` confirmed absent), live PG/WhatsApp/GSTN/TRACES, and Play Store native app remain external/blocked.

---

## DR-035: Phase 32 — Final RC Closure, Fail-Closed OCI/OCR/UI Guards & CI-Prepared MySQL `8.4`/Container Jobs

- **A. Scope:** Close final locally achievable engineering items before external launch blockers: `OciVaultKmsAdapterStub`, `doc_parser.py` page provenance + `ocr_engine_available`, `Dockerfile` `STOPSIGNAL SIGTERM`, CI jobs `mysql-84-integration` and `container-build-smoke` (with optional TCP CI mode in `test_mariadb_innodb_concurrency.py`), `withButtonLock` anti-double-click guard on Phase 29/30/31 UI tools, 15-category extreme HTTP suite (`EX-01..EX-15`), and 12 final release reports.
- **B. Key honesty decisions:** Because `docker`, `podman`, `tesseract`, and Oracle MySQL `8.4` are absent locally, both new CI jobs are recorded as `NOT_RUN` (awaiting authorized push to a GitHub Actions runner), `OciVaultKmsAdapterStub` fails closed (`cloud_kms_configured: false`), and `EXT-01..EXT-10` keep the verdict strictly **`NOT_READY_FOR_PUBLIC_RELEASE`** (`LAUNCH_BLOCKED`, `launch_gate_check.py` `rc=1`, `15` blockers).
- **C. Evidence:** `118/118` `autoca/tests` (`60/60` routes), `15/15` extreme, `30/30` golden (`24/24` 3-way match, `G29`/`G30` escalated), `12/12+6` ITR, `600/600` complex, `1,650/1,650` domain audit, `1,950/1,950` sim, `46/46` `integration/platform`, `27/27 (2 skip)` `integration/tests`, `2/2` `web/tests`, `3/3` `ops/tests`, `28/28` `docs/ca_review`, `350/350` `docs/security`, `fuzz_asan.py` `CLEAN`, `32/32` `browser_qa.py`, `FINAL_P32_BROWSER_OK`, `taxdesk/manage.py doctor` (`739` files, `d7a3622e...`). Committed locally only; push/PR awaits explicit authorization & git credentials.
