# External Blockers (`docs/final/EXTERNAL_BLOCKERS.md`)

All items below are **`BLOCKED_EXTERNAL`** — they cannot be closed purely in code without genuine third-party approvals, credentials, infrastructure, or legal sign-off. Zero items below have been fabricated or bypassed.

| ID | Blocker | Current Honest State | Exact Requirement to Close |
|---|---|---|---|
| `EXT-01` | **Practicing CA Sign-Off (`SL1-11`)** | `0/30` golden & `0/12` ITR `PENDING` / blank | Independent practicing CA(s) with valid ICAI COP + 18-char UDIN signing off `golden_cases_v0.json`, `reviewer_cases_v1.json`, and `TY 2026-27` FA 2026 promoter buyback top-up/cess rules. |
| `EXT-02` | **Official CBDT `Schema.zip` & ERI License (`FUTURE-08`)** | `official_cbdt_schema=false`, `eri_licensed=false` | Download official AY 2026-27 / TY 2026-27 schemas from `incometax.gov.in`, pin checksums, obtain licensed ERI credentials. |
| `EXT-03` | **Sealed Java `5.5.0` Connector/J on Oracle MySQL `8.4` (`SL1-10`)** | Python/PyMySQL InnoDB `6/6 PASS` on MySQL `8.4.13` (CI `51609928870`); sealed JAR flag `false` | Execute sealed `taxdesk/` Java `5.5.0` Connector/J tests against managed Oracle MySQL `8.4` / HeatWave. |
| `EXT-04` | **OCI Production Infrastructure & Vault/KMS** | `cloud_kms_configured=false`, `OciVaultKmsAdapterStub` fail-closed | Provision OCI VM, Vault Master Key, Instance Principal, domain TLS/HSTS, automated encrypted backups, and run prod-hardware benchmarks. |
| `EXT-05` | **Container Registry & Digest Pinning** | CI `container-build-smoke` **`PASS`** (`51609928870`, static C++20 + non-root + `/health` + `/ready`) | Pin SHA-256 base-image digests, scan image, and push to private OCI Container Registry. |
| `EXT-06` | **Legal & DPDP Counsel Sign-Off (`SL1-12`)** | `DRAFT_NOT_LAUNCHED`, `grievance-placeholder@example.invalid`, `hi.json` `DRAFT_TRANSLATION` | Indian legal counsel sign-off on Terms, Privacy Notice, Retention, named Grievance Officer email, and Hindi legal wording. |
| `EXT-07` | **Local Scanned-PDF OCR (`FUTURE-09`)** | `tesseract` absent locally (`ocr_engine_available: false`); `OCR_REQUIRED_SCANNED_PDF` fail-closed | Install verified `tesseract` on deployment host/container and execute scanned-PDF accuracy audit with mandatory human confirmation. |
| `EXT-08` | **Live Payments, CA Payouts & WhatsApp (`FUTURE-06/07`)** | `live_payments_released=false`, `whatsapp_live_enabled=false` | Payment gateway merchant onboarding/webhooks, CA payout GST/TDS setup, Meta/BSP WhatsApp Business API approved templates & user opt-in. |
| `EXT-09` | **Live GSTN/GSP & TRACES/NSDL FVU APIs** | `gstn_filed=false`, `irp_signed=false`, `fvu_validated=false`, `traces_filed=false` | Authorized GSP credentials (e-Invoice IRP / GSTR-1/3B/9) and official Protean/NSDL FVU validator binary + TRACES access. |
| `EXT-10` | **Native Android / Google Play Release** | Web + PWA manifest only; no native Android app | Decision to build native/TWA app targeting **API 36 (Android 16)** (mandatory for new apps/updates eff. `2026-08-31`) + Play Console listing. |
