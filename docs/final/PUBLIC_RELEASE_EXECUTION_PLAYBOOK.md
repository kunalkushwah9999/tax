# Public Release Execution Playbook (`docs/final/PUBLIC_RELEASE_EXECUTION_PLAYBOOK.md`)

**Date:** `2026-12-24`  
**Current Verdict:** **`NOT_READY_FOR_PUBLIC_RELEASE`** (`launch_gate_check.py`: `LAUNCH_BLOCKED`, `15` blockers)  
**Verified Engineering Baseline:** GitHub Actions CI run `51609928870` **`3/3 SUCCESS`** (`verify`, `mysql-84-integration` on Oracle MySQL `8.4.13`, `container-build-smoke`), Phase 33 browser audit `DEFECT_COUNT: 0` (`PARTIAL_BROWSER_VERIFICATION`), sealed `taxdesk/` SHA-1 `d7a3622e...` intact.

> This checklist lists every genuine external action required before legally flipping `launch_gate_check.py` to `PASS` and opening public access. Never bypass or fabricate any step below.

## Step 1 — Practicing CA Sign-Off (`2` launch-gate blockers)
- `GOLDEN_CA_SIGNOFF_PENDING` (`0/30` in `taxdesk/golden_cases_v0.json`)
- `ITR_CA_SIGNOFF_PENDING` (`0/12` in `taxdesk/itr_forms/reviewer_cases_v1.json`)
- **Action:** Engage licensed practicing CA(s) with valid ICAI COP + 18-char UDIN to independently complete `docs/ca_review/REVIEW_TRACKER_42.md` (plus FA 2026 `TY 2026-27` promoter buyback top-up/cess treatment). Validate returned CSVs via `docs/ca_review/verify_review.py`.

## Step 2 — Indian Legal & DPDP Counsel Sign-Off (`12` launch-gate blockers)
- Replace `grievance-placeholder@example.invalid` with named Grievance Officer email (`integration/platform/store.py`, `web/index.html`, `docs/privacy/PRIVACY_NOTICE.md`).
- Replace `user1@example.invalid` placeholder in `web/index.html` registration example if desired for launch.
- Remove `DRAFT_NOT_LAUNCHED` markers only after counsel approves Terms & Conditions (`store.py`, `web/index.html`).
- Approve & remove draft markers from `docs/privacy/{PRIVACY_NOTICE,CONSENT_AND_RIGHTS,BREACH_RESPONSE,RETENTION_POLICY}.md` and `docs/privacy/retention_params.json`.
- Review Hindi legal wording in `web/messages/hi.json` and update `meta.status` from `DRAFT_TRANSLATION`.

## Step 3 — Cloud KMS, OCI Infrastructure & Domain TLS (`1` launch-gate blocker)
- `CLOUD_KMS_UNCONFIGURED` (`autoca/backend/kms_envelope.py`)
- **Action:** Provision OCI VM + Vault Master Key + Instance Principal, wire live `OciVaultKmsAdapter`, pin SHA-256 base-image digests, configure domain TLS/HSTS + WAF using `autoca/deploy/nginx.conf.example`, schedule encrypted backups (`backup.sh` / `restore.sh`), and run production-hardware benchmarks.

## Step 4 — Sealed Java `5.5.0` Connector/J + Official Tax Portal Licenses
- Run sealed `taxdesk/` Java `5.5.0` Connector/J suite on managed Oracle MySQL `8.4` / HeatWave.
- Obtain official AY 2026-27 / TY 2026-27 CBDT `Schema.zip` + authorized ERI license (never enable e-filing before licensed).
- Obtain GSTN/GSP credentials (GSTR-1/2B/3B/9 & e-Invoice IRP) and Protean/NSDL FVU binary + TRACES access.

## Step 5 — Optional Host OCR, Live Payments & Mobile Release
- Install verified `tesseract` on production host/container and audit scanned-PDF accuracy with mandatory human confirmation.
- Onboard payment gateway, CA payout GST/TDS settlement, and Meta/BSP WhatsApp Business API templates + explicit user opt-in.
- For Google Play Store: build native/TWA Android app targeting **API 36 (Android 16)** (mandatory eff. `2026-08-31`).

## Step 6 — Final Gate Verification (Launch Day Only)
1. Re-run `python3 -I -B integration/platform/launch_gate_check.py` -> must exit `0` (`launch_ready: true`).
2. Re-run `python3 -I -B docs/ca_review/review_forms.py check` -> must confirm all signed cases.
3. Open & merge `feat/blocker-closure-b1-b7` -> `main` after green CI + explicit owner sign-off.
4. Switch `autoca/web/index.html` from `noindex, nofollow` to indexable only after legal launch clearance.
