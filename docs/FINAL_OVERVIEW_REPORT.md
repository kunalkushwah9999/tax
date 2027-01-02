# ReduceTaxPe — Final Master Architecture & Feature Overview Report

> [!IMPORTANT]
> **Repository:** [`kunalkushwah9999/tax`](https://github.com/kunalkushwah9999/tax) · **`main` HEAD:** `7cd811bc` (post-merge CI [Run `53295614792`](https://github.com/kunalkushwah9999/tax/actions/runs/53295614792): **4/4 `success`**)
> **Live Repo Counts:** **3,211 files** · **29 merged PRs** (latest `#30`) · **0 open PRs** · **1 open Issue** ([Issue #23](https://github.com/kunalkushwah9999/tax/issues/23) — `TY2027-28` budget alert)
> **Honesty Guardrail:** `claims.approved=false`, `claims.filing_ready=false`, `production_ready=false`. This is a **draft preview** engineering platform until practicing CA sign-off (`0/30` golden cases, `0/12` ITR cases), vendor KYC, and live production deployment gates are completed.

---

## 1. What ReduceTaxPe Is (Executive Summary)

**ReduceTaxPe** is a full-stack Indian Income Tax, GST, TDS/TCS, and CA Practice platform built around **zero floating-point money math** (`C++20 __int128` exact paise + independent `Python Decimal` verifier), **privacy-first local processing**, **strict fail-closed security**, and an **Obsidian Black Glassmorphism** Progressive Web App (PWA) supporting **English & Hindi**.

It serves four real-world user segments from one codebase:
- **Salaried / Job taxpayers** (Form 16, salary slip photo/PDF import, HRA, 80C/80D/NPS, Old vs New regime)
- **Dukaandaar / Shop / Freelancers** (s.44AD 6%/8%, s.44ADA 50%, monthly GST cash saver, GSTR-1/2B/3B)
- **Active Investors / Crypto / RSU holders** (FIFO tradebook, 31-Jan-2018 grandfathering, F&O turnover, VDA s.115BBH, Rule 115 SBI TTBR)
- **CA Firms / Practices** (multi-tenant client vault, staff RBAC, bulk triage queue, tasks, hash-chained audit logs, DPDP export/erase, budget alert guard)

---

## 2. System Architecture

```mermaid
flowchart TD
  U["User Browser / Mobile PWA (Obsidian Black Glass, EN/HI)"] --> N["Nginx TLS Reverse Proxy (HSTS, Host Pinning, 8 MB Cap)"]
  N --> PY["AutoCA Python Stdlib Server (autoca/backend/server.py)"]
  N --> GO["Optional Go High-Throughput Gateway (services/gateway_go)"]

  PY --> POOL["CppEngineRegistry (Warm Multi-Period Worker Pool)"]
  GO --> CPP["C++20 __int128 Engine (tax_engine.cpp)"]
  POOL --> CPP
  POOL --> PAR["Versioned Tax Params (params_fy2526.json / params_ty2627.json)"]
  PY --> VER["Independent Python Decimal Verifier (py_verifier_v2.py)"]

  PY --> DB["SQLite WAL Store (store_v3.py, ETM1 + DEK/KEK Encrypted)"]
  DB --> JOBS["Durable Background Job Queue (jobs_v8.py)"]
  PY -.-> PG["PostgreSQL 18 Mirror Schema (autoca/deploy/postgres_schema.sql)"]
  PY -.-> EXT["Fail-Closed Adapters (CBDT ERI, GSTN GSP, TRACES, Razorpay, WABA, SMTP, Cloud KMS)"]
  PY --> OCR["Local-Only PDF / JPG / PNG Parser & Opt-In Tesseract OCR (doc_parser.py)"]
```

### Core Engineering Principles
1. **Zero external runtime dependencies in core Python:** pure Python standard library (`http.server`, `sqlite3`, `decimal`, `hmac`, `hashlib`, `zlib`, `csv`, `json`).
2. **Zero float money:** C++20 uses `__int128` exact paise; Python uses `Decimal` (`ROUND_HALF_UP`); static scanner `integration/scan_repo.py` blocks unannotated float literals (`# not money` required for non-money timers/geometry).
3. **Zero cloud leaks from the browser:** `autoca/web/` contains zero external CDN scripts, zero external fonts, zero trackers, zero `localStorage`/`sessionStorage` keys, and zero `innerHTML`.
4. **Dual-engine math parity:** every computation can be cross-checked across two independent languages (C++20 vs Python Decimal).
5. **Fail-closed everywhere:** missing credentials, missing KEK (when `AUTOCA_REQUIRE_KEK=true`), missing webhook amounts, unverified OCR extractions, or unapproved budget packs never silently succeed.

---

## 3. Complete Feature Map (All 9 Workspace Tabs)

### Simple Mode (Default — Max 3 Clean Tabs, Zero Clutter)
| Tab | Features |
|---|---|
| **1. Tax Studio** | 30-second quick check (`Salaried`, `Dukaandaar / Shop`, `Freelancer`, `Investor` cards), rupee prefix & live Indian unit hints (`18.00 Lakh`), `Yes / No / Not sure` (`हाँ / नहीं / पता नहीं`) completeness guard, privacy eye (`Hide ₹` blurs sensitive figures), instant **Old vs New Regime** hero verdict, dark-glass SVG comparison & take-home split bar, copy safe draft summary. |
| **2. Smart Import** | **Camera / Photo Upload (JPG/PNG, PR #30)** with mobile rear camera (`capture="environment"`), drag-and-drop obsidian dropzone, client-side `<canvas>` auto-resize (>5 MB), **`↻ Rotate 90°`**, **`Enhance Contrast`**, auto-pre-filled editable Form 16/Salary Slip/CAS fields, emerald `Extracted`/amber `Missing`/rose `Invalid` badges, live Indian unit hints, OCR low-confidence warning chips, full EN/HI labels, **mandatory Confirm checkbox + Confirm & Apply button** (nothing writes until user confirms). Plus **Local PDF Extractor** (Poppler/stdlib FlateDecode), **Broker P&L & FIFO Tradebook CSV**, **Form 16 JSON/CSV**, and **Bank Interest CSV**. |
| **3. Saved & Account** | Register / Sign In (`INDIVIDUAL` or `CA FIRM`), optional **RFC 6238 TOTP 2FA** + 8 single-use hashed backup codes, masked identity display (`o***@domain`), **DPDP Export** (full portability JSON including `loss_ledger` & `billing_orders`), **Erase Account** (cryptographic DEK shredding + VACUUM), Privacy Facts card, Help card, and planned SaaS pricing tiers (draft). |

### CA Pro Mode (1-Click Toggle Reveals All 9 Tabs)
| Tab | Features |
|---|---|
| **4. Tax Saver** | Counterfactual legal tax-saving simulator (`80C`, `80D`, `80CCD(1B)`, `Employer NPS 80CCD(2)`, `Home Loan 24(b)`), break-even deduction calculator, capital-loss harvesting detection, R16 belated-return suppression guard. |
| **5. Advance Tax & CTC** | Quarterly `15% / 45% / 75% / 100%` advance-tax schedule (prevents s.234B/234C interest), CTC structure optimizer (Basic+DA, HRA, 14% Employer NPS), ITR-U s.140B estimator. |
| **6. AIS / 26AS Sync** | Parses ITD AIS/26AS JSON/CSV (`SFT-016/017/018`, `TDS-192/194/194A/194S`), flags under-reported FD interest/dividends/VDA/TDS mismatches before CPC s.143(1). |
| **7. Notice Doctor** | Deterministic playbook & draft reply brief (`.txt`) for common ITD notices (`143(1)`, `139(9)`, `148`, `154`, etc.), deadlines, portal paths, documents checklist, automatic CA escalation flags. |
| **8. GST & TDS** | Simple monthly **Dukaan-daar GST Cash Saver**, offline **Mod-36 GSTIN validator**, **GSTR-1 preparation**, **GSTR-2B vs Books reconciliation**, **CGST Rule 88A optimal ITC set-off**, **GSTR-9 draft summary**, **e-Invoice INV-01 validator**, **TDS/TCS calculator**, **FVU pre-check**, and quarterly draft statement text generator. |
| **9. CA Firm Desk** | Multi-tenant client vault (encrypted PAN + masked list + optimistic locking + bulk status), staff RBAC (`FIRM_OWNER` vs least-privilege `STAFF`), task manager (formula-injection protected), **30-case CA Sign-Off Packet (`0/30` signed)**, offline **ERI Pre-Flight Validator**, **Bulk Triage Queue (up to 200 cases)**, durable **Bulk Portfolio Audit** background job, **Audit Hash Chain Verifier**, owner-only **Integrations Readiness** & **Budget Alerts (amber card)**, plus SaaS billing metrics & orders. |

---

## 4. File-by-File Codebase Guide

### A. Exact Computation Engine — `autoca/cpp_engine/` (4 files)
- `tax_engine.cpp`: Persistent JSON-lines C++20 daemon using `__int128` paise arithmetic (compiled `-O3 -Wall -Wextra -Werror -pedantic -fno-exceptions`). Handles Old vs New slabs, s.87A rebate + marginal relief, surcharge cliffs + relief + 15% cap on equity/dividends, HRA, HP, 44AD/44ADA/F&O, STCG/LTCG/VDA/115BB/115BBJ, pre-2024 property CII=376 comparison, s.234A/B/C/F, TY2026-27 buyback-as-CG, and step-by-step ITA 1961 → ITA 2025 workings.
- `params_fy2526.json` & `params_ty2627.json`: Versioned statutory parameter packs (both locked `DRAFT_UNAPPROVED` with `claims.*=false`).
- `Makefile`: Clean reproducible C++20 build.

### B. Backend — `autoca/backend/` (29 Python stdlib modules)
- **HTTP & Core Routing:** `server.py` (hardened `ThreadingHTTPServer`, CSRF/Origin/Fetch-Site checks, DNS-rebinding `Host` allow-list, mtime-keyed static cache + `ETag`/`304` + static-only `gzip`, conditional Razorpay CSP/COOP, strict `house_properties[]` money validation, 5 rate limiters).
- **Persistence & Security:** `store_v3.py` (SQLite WAL with `synchronous=NORMAL`, 32 MB cache, `temp_store=MEMORY`, ETM1 Encrypt-then-MAC at rest, PBKDF2 210k semaphore-bounded hashing, 5-fail account lockout on login/TOTP/`reveal_pii`, stale-session revocation on 2FA toggle, SHA-256 hash-chained audit trail, DPDP export incl. `loss_ledger` & `billing_orders` + crypto-shred erase), `kms_envelope.py` (KEK envelope wrapping + rotation + `AUTOCA_REQUIRE_KEK`), `totp.py` (RFC 6238 TOTP + monotonic replay protection + single-use hashed backup codes), `egress.py` (closed response allow-lists, P3 masking, log/error scrubbing), `jobs_v8.py` (SQLite durable job queue with crash recovery, retries, backoff, multi-process `IntegrityError` dedup recovery).
- **Dual-Engine Verification & Orchestration:** `engine_pool.py` (multi-period warm C++20 pool), `py_verifier_v2.py` (independent Python `Decimal` computation path), `verifier.py` (28-field differential comparator + formal 15-state case machine), `rule_registry.py`, `dag_orchestrator.py`, `complex_solver.py`, `ca_signoff.py`.
- **Tax Domains & Importers:** `gst_engine.py`, `tds_recon.py`, `loss_ledger.py`, `importers.py` (FIFO tradebook with same-day BUY-before-SELL fix, corporate actions Bonus/Split/Rights/Demerger, Rule 115 SBI TTBR, AIS, Form 16, bank interest CSV), `doc_parser.py` (local PDF FlateDecode/Poppler, CAS phantom-gain fix, JPEG/PNG magic-byte + dimension-bomb guard, salary-slip aliases, opt-in local Tesseract TSV OCR), `intelligence.py`, `advanced_tax_ai.py`, `planners.py`, `presets.py`, `export_html.py` (XSS-escaped printable A4 packet), `eri_adapter.py`.
- **SaaS, Adapters & Ops:** `saas_billing.py`, `external_adapters.py` (7 fail-closed integration adapters — zero outbound calls when flags off/creds absent), `practice_v8.py` (compliance calendar + bounded O(1) sliding-window rate limiter), `ops_v4.py`.

### C. Frontend PWA — `autoca/web/` (14 files)
- `index.html`, `styles/app.css` (**Obsidian Black Glassmorphism** `#05070d` base, frosted `backdrop-filter` cards, electric indigo-violet & emerald accents, responsive `1440×900` → `390×844` with `0px` overflow), `manifest.webmanifest`, `icon.svg`, `sw.js` (`reducetaxpe-shell-v8`, never caches `/api/`), `robots.txt`, `sitemap.xml`, `.well-known/assetlinks.json.template`.
- `src/`: `app.js` (controller, Camera Photo Canvas tools, confirmation gates, privacy blur, API wrapper), `format.js` (exact BigInt paise formatting — zero JS float money!), `i18n.js` (100% EN/HI parity), `render.js` (XSS-safe DOM & dark-glass SVG charts), `render_v3.js` & `render_v8.js` (CA Firm Desk, Billing, Budget Alerts, GST/TDS, Triage Queue).

### D. Companion Services, Tools, Deploy & CI
- **`services/` (5 dirs):** `gateway_go` (Go HTTP gateway with warm C++20 workers, rate-limiter oldest-entry eviction, security headers, `-race` verified), `assist`, `billing`, `docextract`, `notifications`.
- **`autoca/tools/` (2 files):** `budget_update.py` (strict Finance Act draft builder + `check-upcoming` monitor) and `approve_and_apply_budget.py` (approval-gated applicator).
- **`autoca/deploy/` (19 files):** `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `nginx.conf.example`, `autoca.service.example`, `postgres_schema.sql`, `backup.sh`, `restore.sh`, `healthcheck.sh`, `oci_preflight_and_boot.sh`, `env_check.py`, `external_launch_readiness.py`, `post_deploy_smoke.py`, `smoke_check.py` (PR #29 read-only HTTPS/header/gzip/ETag/BREACH/traversal verifier), `generate_pwa_icons.py`, `RUNBOOK.md`, `PLAYSTORE_TWA_CHECKLIST.md`, `.env.example`, `ci.yml.example`.
- **`integration/platform/` (40 files):** orchestrator, platform security, launch gate checker, MariaDB/InnoDB concurrency suite.
- **`taxdesk/` (740 files):** sealed Java 5.5.0 baseline (SHA tree seal `d7a3622ea42384dbde87fe7bd3b3ccfd3f7ede8`, untouched).
- **`.github/workflows/` (3 files):**
  - `ci.yml` — 4 jobs (`verify`, `mysql-84-integration`, `gateway-go-race`, `container-build-smoke`).
  - `budget_watch.yml` — automated upcoming tax-year check opening deduplicated GitHub Issue alerts ([Issue #23](https://github.com/kunalkushwah9999/tax/issues/23)).
  - `budget_apply_approval.yml` — 1-click approval-gated draft PR workflow for future Union Budgets.

---

## 5. Security, Privacy & Hardening Highlights (Incl. PRs #27–#30)

- **Auth & Sessions:** `PBKDF2-HMAC-SHA256` (210k iters, semaphore-capped), `__Host-ac_sid` `HttpOnly` + `SameSite=Strict` + `Secure` cookie, 15-min idle timeout, 5-fail account lockout across login, TOTP enable/disable, and `reveal_pii()` step-up; `totp_setup()` blocked when locked; stale sessions revoked on 2FA enable/disable.
- **Data Protection:** per-tenant DEK + optional KMS KEK envelope (`AUTOCA_REQUIRE_KEK=true`), ETM1 Encrypt-then-MAC at rest, 30 s auto-hidden step-up PAN/email reveal, masked-by-default APIs, closed response allow-lists (`egress.py`), DPDP export (`loss_ledger` + `billing_orders` included, zero card data/secrets), crypto-shred erase + `VACUUM`.
- **Web & Transport Defense:** strict `Content-Security-Policy` (Razorpay origins added only when live payments enabled), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `X-Permitted-Cross-Domain-Policies: none`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin`, conditional `Cross-Origin-Opener-Policy`, CSRF Origin/Fetch-Site/custom-header checks, double-unquote path traversal guard, static-only `gzip` (API never gzipped — BREACH defense), Go gateway active-bucket preservation against rotating-IP floods.
- **Upload & Parser Safety:** strict PDF/JPEG/PNG magic-byte checks, 5 MB file caps, 10,000×10,000 px PNG IHDR & JPEG SOF dimension guards, anti-zip-bomb FlateDecode limits, CSV formula-prefix blocking on clients & tasks, `human_confirmation_required=true` & `auto_applied_to_tax_engine=false` on every PDF/photo extraction.

---

## 6. Verified Testing & CI Record

- **`autoca/tests` (66 files, latest runs):** all passing — includes `test_hardening_and_complex_suite.py` (extreme cliffs, concurrency stress, PR #27 regressions), `test_round2_hardening.py` (same-day FIFO, CAS section-number fix, multi-process job dedup), `test_round3_fuzz_and_smoke.py` (**600/600 randomized multi-head returns, 16,800 exact-paise field checks, 0 discrepancies in 0.97 s**), `test_camera_photo_import.py` (JPEG/PNG magic & bomb guards, salary-slip aliases, EN/HI keys, OCR contract), `test_egress_privacy.py`, and `test_authz_matrix_autoca.py`.
- **`integration/platform`:** **53/53 OK** · **`integration/tests`:** **45 OK** (2 skipped) · **`web/tests`:** **3/3** · **`ops/tests`:** **7/7** · **`docs/ca_review`:** **30/30** · **`docs/security/tests/run_all.py`:** **350/350 PASS**.
- **`services/gateway_go`:** `go vet ./... && go test -race -v ./...` → **5/5 PASS** (`12.41 ms` for 400 complex returns, `[NOT_REPRESENTATIVE]`).
- **`integration/scan_repo.py`:** **CLEAN (0 findings)** across active dirs.
- **`taxdesk/manage.py doctor`:** `integrity_ok: true` (739 files, seal intact).
- **Headless Chromium Selenium QA:** verified across all 9 tabs (`1440×900` desktop & `390×844` mobile) + Camera Photo Import E2E (rotate, contrast enhance, `18.00 Lakh` unit hints, low-conf chips, Hindi live labels, confirm-to-Tax-Studio): **`0px` overflow**, **`0` severe console errors**.
- **Latest `main` CI ([Run `53295614792`](https://github.com/kunalkushwah9999/tax/actions/runs/53295614792)):** **4/4 `success`** (`verify`, `mysql-84-integration`, `gateway-go-race`, `container-build-smoke`).

---

## 7. Remaining Non-Code Launch Gates (Owner Action Needed)

Engineering code is merged and green (`0` open PRs). Only external/human gates remain before public launch:

1. **Cloud Deployment:** Provision OCI/Linux VM, configure TLS Nginx host pinning, and run `docs/launch_packets/OCI_DEPLOY_COMMANDS.md` followed by `python3 -I -B autoca/deploy/smoke_check.py https://<domain> --expect-hsts`.
2. **Real Credentials & KMS:** Set strong secrets, cloud KMS KEK (`AUTOCA_REQUIRE_KEK=true`), SMTP/WABA creds, and keep `AUTOCA_LOCAL_OCR_ENABLED=true` + install `tesseract` if you want server-side auto-OCR on uploaded photos.
3. **Vendor & Legal Approvals:** Complete Razorpay / CBDT ERI / GSTN GSP / TRACES KYC and DPDP legal counsel review (privacy notice, SAC/GST rate verification).
4. **Practicing CA Sign-Off:** Review and cryptographically sign the **30 golden tax cases (`0/30`)** and **12 ITR form cases (`0/12`)** before removing draft banners or enabling live filing.
5. **Annual Budget Update:** When Union Budget 2027 Finance Act is enacted, review [Issue #23](https://github.com/kunalkushwah9999/tax/issues/23) and trigger the approval-gated `budget_apply_approval.yml` workflow.
