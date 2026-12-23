# AutoCA v7 — Multi-Act Indian Tax Workbench (FY 2025-26 & TY 2026-27)

Zero-dependency Indian tax computation, optimization, import, compliance, and B2B2C CA firm prototype built cleanly alongside the sealed baseline repo (zero edits to `taxdesk/`, `legacy/`, `qa/`, `team/`, or `rulepacks/_contracts/ICI_0_1/`).

## Modules

- **`autoca/cpp_engine/`** — C++20 `-O3 -Wall -Wextra -Werror -pedantic -fno-exceptions` exact `__int128` paise engine (zero floats!) with strict JSON parsing and persistent `--daemon` NDJSON mode:
  - `params_fy2526.json` (`FY2025-26`, `ITA_1961`, CII=`376` per CBDT Notification No. `70/2025`, buybacks as deemed dividend)
  - `params_ty2627.json` (`TY2026-27`, `ITA_2025`, effective `2026-04-01`, Budget 2026 buyback capital-gains switch & statutory notes)
  - `Makefile`: `all`, `asan` (`-fsanitize=address,undefined`), `test`, `clean`
  - Coverage: Salary/HRA/Perqs, HP (2 SOP + LOP), Capital Gains (`111A` 20%, `112A` 12.5% > ₹1.25L, `112` pre-Jul-2024 indexation comparator, `54/54EC/54F`, VDA `115BBH` 30%, dual-act retail share buyback switch), Business (`44AD`/`44ADA`/`F&O`/Speculative/`44AB`), Other Sources & Agri partial integration, BFLA + optimal set-off + s.80 guard, Chapter VI-A (OLD & NEW incl. 14% `80CCD(2)`), s.87A Finance Act 2025 special-rate exclusion + marginal relief, Surcharge + 15% cap proviso + marginal relief (`50L`/`1Cr`/`2Cr`/`5Cr`), `s.89(1)` arrears relief, `s.90/91` Form 67 FTC, `s.234A/B/C/F/244A`, and ITR-1/2/3/4 selector.
- **`autoca/backend/`** — Python stdlib hardened HTTP server (`127.0.0.1:8795`):
  - `engine_pool.py`: `select()` zero-thread-spawn daemon IPC pool + `CppEngineRegistry` multi-act router.
  - `importers.py`: Broker Realized P&L & FIFO Tradebook CSV parser (with `31-Jan-2018` s.112A grandfathering, ICAI F&O turnover, Crypto VDA, formula-injection neutralization), Form 16 JSON/CSV, AIS/26AS (`SFT-016/017/018`, `TDS-192/194/194A/194S`), Bank Interest CSV scanner.
  - `intelligence.py`: Auto-CA Tax-Saving Optimizer (`batch_compute` + break-even solver), AIS/26AS Reconciler, Notice Doctor (`143(1)`/`139(9)`/`156`/`245`/`142(1)`/`143(2)`/`148`/`132`), Draft Notice Reply / CA Handoff Brief generator (`DRAFT_NOT_LEGAL_ADVICE`), 0.001% CA Escalation Router.
  - `planners.py`: Zero-interest Advance Tax Schedule (`Q1–Q4` & `44AD/44ADA`), CTC Restructure Optimizer, **ITR-U Updated Return Estimator (`s.139(8A) / s.140B`, Finance Act 2025 48-month `25%/50%/60%/70%` slabs)**, Dynamic Document Checklist (incl. Form 10E, Form 67, Form 27D TCS), Draft ITR Schedule JSON exporter (`DRAFT_NOT_OFFICIAL_ITD_SCHEMA`).
  - `store_v3.py` & `kms_envelope.py`: Multi-tenant SQLite WAL store, lock-free PBKDF2-HMAC-SHA256 auth (`210_000` default iterations), 5-fail account lockout, CSRF protection, CA Firm client management & KPIs, SHA-256 hash-chained audit logs, **per-tenant DEK authenticated encryption (`ETM1:` bound to `tenant_id:rid` AAD)**, **optional `KMS1:` Envelope Encryption & zero-downtime KEK version rotation (`LocalEnvKekProvider` + `AwsKmsAdapterStub` blueprint)**, and crypto-shredding + `VACUUM` + WAL `TRUNCATE` on DPDP erasure.
  - `doc_parser.py`: Local PDF text extractor (`pdftotext` stdin-only + pure-stdlib `FlateDecode` fallback, zero cloud upload), Form 16 & CAMS/KFintech CAS text parsers, explicit refusal for encrypted/scanned PDFs (`PDF_ENCRYPTED_DECRYPT_REQUIRED`, `OCR_REQUIRED_SCANNED_PDF`).
  - `eri_adapter.py`: Deterministic ITR pre-flight business-rule validator (`PAN`, `Rule 114AAA`, `IFSC`, bank account, `s.288A/B` mod-10 rounding, `44AB`/`10-IEA`/`10E`/`67`, CA escalation) + `EriProvider` protocol + offline `MockEriSandbox` (`SANDBOX_NOT_OFFICIAL_CBDT`).
  - `ca_signoff.py`: Independent practicing CA golden-case sign-off workbench (`0/30` signed, `DRAFT_UNAPPROVED`, ICAI 6-digit membership + 18-char `UDIN` + SHA-256 snapshot binding validator — zero fake approvals).
  - `ops_v4.py`: Online SQLite `.backup()`, structural/FK/audit-chain `verify`, and SHA-256-checked atomic `restore` CLI.
  - `export_html.py`: XSS-escaped A4 printable computation sheet & CA Handoff Packet.
  - `server.py`: Hardened stdlib HTTP server (`TCP_NODELAY`, `431` header budget, dup-CL/`Transfer-Encoding` `400`, strict CSP, HttpOnly/SameSite=Strict cookie + CSRF guard, `/health`, `/ready`, zero-PII `/metrics` Prometheus endpoint).
- **`autoca/web/`** — 8-tab zero-framework ES module UI (Tax Studio incl. Job-Switcher Employer #2, Schedule BFLA/CFL `s.80` guard & Comparison CSV export, Smart Import with local CSV/JSON file uploads, Tax Saver with Interactive What-If Simulator, Advance Tax/CTC/ITR-U, AIS/26AS Sync + 1-click Auto-Fix & file importer, Notice Doctor auto-synced dropdown + draft reply/CA brief, CA Firm Desk, Saved & Account with Vault `Load` reload), multi-act period switcher, inline SVG chart, strict CSP (`script-src 'self'`, zero inline `<script>`/`<style>`, zero `innerHTML`, zero external URLs), bilingual EN/HI (`DRAFT_TRANSLATION`), desktop & mobile responsive.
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

- `autoca/tests` (`test_autoca_all.py`, `test_autoca_v3.py`, `test_autoca_v4.py`, `test_autoca_v5.py`, `test_autoca_v6.py`, `test_autoca_v7.py`): `37/37` OK (includes `ASSEMBLER_FY2526` parity, 500-case Decimal oracle fuzz, pre-cess slab/surcharge monotonicity, Budget 2026 buyback dual-act switch, `s.89(1)`/`Form 67`/`TCS`, multi-employer single standard deduction, BFLA `s.80` guard, Notice draft reply / CA brief, Finance Act 2025 ITR-U `s.140B` `25/50/60/70%` slabs, encrypted `return_data` vault round-trip, `KMS1:` envelope wrap/tamper/KEK rotation, `postgres_schema.sql` RLS check, local PDF/Form 16/CAS extraction, ERI pre-flight & offline sandbox, CA sign-off workbench, `ETM1:` DEK encryption + crypto-shred, `ops_v4.py` CLI backup/verify/restore, `/metrics`, auth lockout, CSRF, cross-tenant isolation, audit tamper detection, CSP hygiene).
- `autoca/tests/check_mutations_autoca.py`: `20/20` mutants killed.
- `autoca/tests/fuzz_asan.py` (ASan + UBSan): `CLEAN` (`325` inputs × `2` periods).
- `autoca/tests/browser_qa.py` (Selenium + headless Chromium): `26/26` checks OK (incl. v7 ERI pre-flight Form 10E/67 block → sandbox receipt & honest `0/30` CA sign-off packet), `0` console/CSP errors, `0` external requests, `0` overflow on `1440x900` and `390x844`.
- `integration/run_all_tests.py`: `16/16` suites PASSED; `taxdesk/` seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact.

## Honest Status

- Calculations are **`DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED`** (`0/30` golden & `0/12` ITR independent CA sign-offs).
- Local benchmarks are strictly **`NOT_REPRESENTATIVE`** developer-machine telemetry, not measured production capacity.
- Draft ITR JSON is **not** an official CBDT upload schema; official ERI licensing, managed DB + KMS envelope encryption, PDF/CAS OCR, and practicing CA golden-case sign-off are required before public launch.
