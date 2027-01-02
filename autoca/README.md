# AutoCA v9 — Multi-Act Indian TaxTech Prototype (FY 2025-26 & TY 2026-27)

> **HONEST STATUS (`DRAFT_UNAPPROVED` — NOT READY FOR PUBLIC RELEASE):**
> - Practicing CA sign-offs: **`0/30` golden cases** and **`0/12` ITR-form cases**.
> - All 8 `claims.*` flags are **`false`**; benchmarks are **`NOT_REPRESENTATIVE`** (no production capacity claim). Not for electronic filing.
> - **Newcomer entry point:** See [`docs/architecture/README.md`](../docs/architecture/README.md) for the single start command (`python3 -I -B tools/run_dev.py` / `tools\run_dev.cmd`), full test runner, and repository map. Architecture decision: [`team/ADR-016_one-product-architecture.md`](../team/ADR-016_one-product-architecture.md) (`PROPOSED`).

Zero-dependency Indian tax computation, optimization, import, compliance, and B2B2C CA firm prototype built cleanly alongside the sealed baseline repo (zero edits to `taxdesk/`, `legacy/`, `qa/`, `team/`, or `rulepacks/_contracts/ICI_0_1/`).

## Modules

- **`autoca/cpp_engine/`** — C++20 `-O3 -Wall -Wextra -Werror -pedantic -fno-exceptions` exact `__int128` paise engine (zero floats!) with strict JSON parsing and persistent `--daemon` NDJSON mode:
  - `params_fy2526.json` (`FY2025-26`, `ITA_1961`, CII=`376` per CBDT Notification No. `70/2025`, buybacks as deemed dividend)
  - `params_ty2627.json` (`TY2026-27`, `ITA_2025`, effective `2026-04-01`, Budget 2026 buyback capital-gains switch & statutory notes)
  - `Makefile`: `all`, `asan` (`-fsanitize=address,undefined`), `test`, `clean`
  - Coverage: Salary/HRA/Perqs, HP (2 SOP + LOP), Capital Gains (`111A` 20%, `112A` 12.5% > ₹1.25L, `112` pre-Jul-2024 indexation comparator, `54/54EC/54F`, VDA `115BBH` 30%, dual-act retail share buyback switch), Business (`44AD`/`44ADA`/`F&O`/Speculative/`44AB`), Other Sources & Agri partial integration, BFLA + optimal set-off + s.80 guard, Chapter VI-A (OLD & NEW incl. 14% `80CCD(2)`), s.87A Finance Act 2025 special-rate exclusion + marginal relief, Surcharge + 15% cap proviso + marginal relief (`50L`/`1Cr`/`2Cr`/`5Cr`), `s.89(1)` arrears relief, `s.90/91` Form 67 FTC, `s.234A/B/C/F/244A`, and ITR-1/2/3/4 selector.
- **`autoca/backend/`** — Python stdlib hardened HTTP server (`127.0.0.1:8795`):
  - `engine_pool.py`: `select()` zero-thread-spawn daemon IPC pool + `CppEngineRegistry` multi-act router.
  - `importers.py`: Broker Realized P&L & FIFO Tradebook CSV parser (exact calendar-month leap-year holding rules, `31-Jan-2018` s.112A grandfathering, ICAI F&O turnover, Crypto VDA, formula-injection neutralization), Form 16 JSON/CSV & AIS/26AS (`SFT-016/017/018`, `TDS-192/194/194A/194S`) using strict JSON parsing, Bank Interest CSV scanner (word-boundary regex).
  - `intelligence.py`: Auto-CA Tax-Saving Optimizer (`batch_compute` + break-even solver), AIS/26AS Reconciler, Notice Doctor (`143(1)`/`139(9)`/`156`/`245`/`142(1)`/`143(2)`/`148`/`132`), Draft Notice Reply / CA Handoff Brief generator (`DRAFT_NOT_LEGAL_ADVICE`), deterministic CA Escalation Router.
  - `planners.py`: Zero-interest Advance Tax Schedule (`Q1–Q4` & `44AD/44ADA`), CTC Restructure Optimizer, **ITR-U Updated Return Estimator (`s.139(8A) / s.140B`, Finance Act 2025 48-month `25%/50%/60%/70%` slabs)**, Dynamic Document Checklist (incl. Form 10E, Form 67, Form 27D TCS), Draft ITR Schedule JSON exporter (`DRAFT_NOT_OFFICIAL_ITD_SCHEMA`).
  - `gst_engine.py`: Indian **GSTIN Mod-36 checksum validator** (38 states/UTs + PAN/entity extract), **GSTR-1 preparation** (`B2B`/`B2CL` >₹1L per Notif `12/2024`/`B2CS`/`CDNR`/`HSN`/dedup), **O(n) GSTR-2B vs Purchase Books reconciliation**, exact **CGST Rule 88A ITC set-off** (IGST-first, zero CGST↔SGST cross-utilization), and **TDS Finance Act 2025 calculator** (`194C/J/I/H/A/S`, `206AA` 20%, `201(1A)`, `234E` cap). Strictly `PREPARATION_DRAFT_NOT_GSTN_FILED`.
  - `jobs_v8.py` & `practice_v8.py`: Durable SQLite job queue (idempotent `dedup_key`, exponential backoff retries, crash/restart `RUNNING` recovery), **Compliance Calendar**, sliding-window **rate limiter (`429 Retry-After`)**.
  - `store_v3.py` & `kms_envelope.py`: Multi-tenant SQLite WAL store, bounded PBKDF2-HMAC-SHA256 (`600,000` default iterations, transparent rehash on login, semaphore `8` concurrent), 5-fail lockout, single-use expiring hashed password-reset & email-verify tokens, CSRF protection, **least-privilege `STAFF` invites & RBAC**, **atomic `BEGIN IMMEDIATE` `Idempotency-Key` SHA-256 payload-bound replay (`409` on mismatch)**, optimistic locking (`409`), search/filter/sort/pagination, CA tasks, SHA-256 audit chains, **`GCM1:` AES-256-GCM (`cryptography` dependency) with legacy `ETM1:` read compatibility + `KMS2:` AES-256-GCM Envelope Encryption (legacy `KMS1:` read compatibility) & KEK rotation**, **full decrypted DPDP s.11 portability export**, TTL pruning (`prune_expired_records`), and crypto-shredding.
  - `doc_parser.py`: Local PDF text extractor (`pdftotext` stdin-only + pure-stdlib `FlateDecode` fallback, zero cloud upload), Form 16 & CAMS/KFintech CAS text parsers, explicit refusal for encrypted/scanned PDFs (`PDF_ENCRYPTED_DECRYPT_REQUIRED`, `OCR_REQUIRED_SCANNED_PDF`).
  - `eri_adapter.py`: Deterministic ITR pre-flight business-rule validator (`PAN`, `Rule 114AAA`, `IFSC`, bank account, `s.288A/B` mod-10 rounding, `44AB`/`10-IEA`/`10E`/`67`, CA escalation) + `EriProvider` protocol + offline `MockEriSandbox` (`SANDBOX_NOT_OFFICIAL_CBDT`).
  - `ca_signoff.py`: Independent practicing CA golden-case sign-off workbench (`0/30` signed, `DRAFT_UNAPPROVED`, ICAI 6-digit membership + 18-char `UDIN` + SHA-256 snapshot binding validator — zero fake approvals).
  - `ops_v4.py`: Online SQLite `.backup()`, structural/FK/audit-chain `verify`, and SHA-256-checked atomic `restore` CLI.
  - `export_html.py`: XSS-escaped A4 printable computation sheet & CA Handoff Packet.
  - `server.py`: Hardened stdlib HTTP server (`TCP_NODELAY`, `431` header budget, dup-CL/`Transfer-Encoding` `400`, strict CSP, HttpOnly/SameSite=Strict cookie + CSRF guard, `/health`, `/ready`, zero-PII `/metrics` Prometheus endpoint).
- **`autoca/web/`** — 9-tab zero-framework ES module UI (Tax Studio, Smart Import incl. local PDF/CAS, Tax Saver + What-If Sim, Advance Tax/CTC/ITR-U, AIS/26AS + Auto-Fix, Notice Doctor + auto-sync draft/CA brief, **GST & TDS Suite**, CA Firm Desk + search/filter/tasks/calendar/bulk job/ERI pre-flight/0/30 CA sign-off, Saved & Account + Vault reload), multi-act switcher, strict CSP, bilingual EN/HI (`DRAFT_TRANSLATION`), desktop & mobile responsive.
- **`autoca/deploy/`** — Deployment pack (`Dockerfile`, `docker-compose.yml`, `postgres_schema.sql` with `NUMERIC(20,2)` + `FORCE ROW LEVEL SECURITY` + immutable audit trigger, `nginx.conf.example`, `autoca.service.example`, `ci.yml.example`, `RUNBOOK.md`) marked `UNTESTED_ON_TARGET_VM`.
- **`autoca/run.py`** — One-click launcher (auto-compiles C++20 engine if missing/stale).

## Run

```bash
python3 -I -B autoca/run.py --port 8795
```

Open `http://127.0.0.1:8795/`.

## Backup / Verify / Restore

```bash
python3 -I -B autoca/backend/ops_v4.py backup autoca/data/autoca.db autoca/data/backup.db
python3 -I -B autoca/backend/ops_v4.py verify autoca/data/backup.db
python3 -I -B autoca/backend/ops_v4.py restore autoca/data/backup.db autoca/data/autoca_restored.db --sha256 <SHA256>
```

## Verification Suite

- `autoca/tests` (`test_autoca_all.py` .. `test_autoca_v9.py`): `46/46` OK (incl. leap-year 12-mo STCG calendar rule, strict JSON Form 16/AIS, `Idempotency-Key` SHA-256 mismatch `409`, `STAFF` RBAC `403`, full DPDP export, pruning, A4 embedded CSP + `OLD` workings, red-team regressions, concurrency, GST/TDS, KMS, PDF, ERI, CA sign-off).
- `autoca/tests/check_mutations_autoca.py`: `20/20` mutants killed.
- `autoca/tests/fuzz_asan.py` (ASan + UBSan): `CLEAN` (`325` inputs × `2` periods).
- `autoca/tests/browser_qa.py` (Selenium + headless Chromium): `31/31` checks OK (incl. v9 `STAFF` RBAC invite), `0` console/CSP errors, `0` external requests, `0` overflow on `1440x900` and `390x844`.
- `integration/run_all_tests.py`: `45/45` runnable suites PASSED (`1` explicit `SKIPPED_NOT_RUN`: `app/tests`, `G-INT-06`); `taxdesk/` seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact.

## Honest Status

- Calculations are **`DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED`** (`0/30` golden & `0/12` ITR independent CA sign-offs).
- Local benchmarks are strictly **`NOT_REPRESENTATIVE`** developer-machine telemetry, not measured production capacity.
- Draft ITR JSON is **not** an official CBDT upload schema; official ERI licensing, managed DB + KMS envelope encryption, PDF/CAS OCR, and practicing CA golden-case sign-off are required before public launch.
