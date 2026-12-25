# Final Release Test Matrix (Phase 26 Certification)

**Date:** 2026-12-24 | **Branch:** `feat/blocker-closure-b1-b7` | **Tag:** `phase-26-cert-start`  
Statuses: `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN`, `NOT_APPLICABLE`. (`BLOCKED` and `NOT_RUN` are NOT counted as `PASS`.)

| ID | Module | Requirement | Input / Scope | Expected Behavior | Actual Behavior | Test Type | Status | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `REL-01` | `taxdesk/` (5.5.0) | Sealed baseline integrity | 739 files | `integrity_ok: true`, SHA-1 unchanged | `739` files verified, SHA-1 `d7a3622e...` | Integrity | `PASS` | `manage.py doctor` (`rc=0`) |
| `REL-02` | `integration/platform/` | Slice 1 API, RBAC, pricing, DPDP, MariaDB `11.8.9` | 46 unit/integration tests | All pass incl. `REPEATABLE-READ` | `46/46` OK (`15.918s`) | Integration/DB | `PASS` | `unittest discover integration/platform` |
| `REL-03` | `integration/tests/` | Repo manifests & prepush guards | 27 tests | Pass (2 expected env skips) | `25` pass, `2` skipped (`1.579s`) | Integration | `PASS` | `unittest discover integration/tests` |
| `REL-04` | `web/` (Slice 1) | Slice 1 unit + Selenium E2E | `2` unit + `1` E2E | Full salaried flow + CSP | `2/2` OK, `1/1` E2E (`17.064s`) | Unit/Browser | `PASS` | `web/tests`, `browser_e2e_slice1.py` |
| `REL-05` | `autoca/` | Unit + regression + P24/P25 suites | 98 tests | All pass | `98/98` OK (`8.268s`) | Unit/Integration | `PASS` | `unittest discover autoca/tests` |
| `REL-06` | `autoca/` | 1,950-case HTTP simulation | 11 categories, seed `20261224` | 0 failures, `findings: []` | `1,950/1,950` PASS (`19.453s`) | E2E/Fuzz/Sec | `PASS` | `simulate_1950_cases.py` |
| `REL-07` | `autoca/` | 1,650-case Indian tax domain audit | 8 domains, seed `20261224` | 0 failures vs independent oracles | `1,650/1,650` PASS (`8.006s`) | Domain/Oracle | `PASS` | `audit_tax_domains_p24.py` |
| `REL-08` | `autoca/` | 10 hand-worked pencil-and-paper tax cases | `HW-01..HW-10` FY25-26 NEW | Exact match, `independent_ca_approved=false` | `10/10` exact match | Tax Audit | `PASS` | `certify_release_p26.py` |
| `REL-09` | `autoca/` | SQLite WAL restart durability | Register/save/client/task -> restart | All rows + hash-chained audit intact | `1/1/1` rows, `audit.ok=true`, `checked=5` | DB Durability | `PASS` | `certify_release_p26.py` |
| `REL-10` | `autoca/` | Cross-firm isolation, STAFF RBAC, fake CA block | Firm 1/2 owners + STAFF + fake CA | Cross-firm `404`, STAFF `DELETE` `403`, fake CA `false` | All matched expected codes | Security/RBAC | `PASS` | `certify_release_p26.py` |
| `REL-11` | `autoca/web/` | Chromium `156`: 9 tabs, 6 viewports, a11y, Journey A | `320px..1920px`, reload persistence | `0` overflow, `0` severe errors, `h1=1`, `main=1` | `9/9` tabs, `6/6` `0px`, `9` shots, reload `true` | Browser/A11y | `PASS` | `certify_release_p26.py` |
| `REL-12` | `autoca/web/` | Firefox `153.8.0esr` cross-browser core flow | Studio, verify, DAG, Rules, GST, `390px` | Core actions pass, `0px` overflow | `PASS`, `overflow_390_px: 0`, `1` shot | Cross-Browser | `PASS` | `certify_release_p26.py` |
| `REL-13` | Cross-browser | WebKit / Safari | Linux environment | N/A | Unavailable on Linux | Cross-Browser | `NOT_RUN` | `FINAL_ENVIRONMENT_AUDIT.md` |
| `REL-14` | `8790` / `8795` | HTTP security headers (`XFO`, `Permissions-Policy`, `CSP`) | Live `curl -sI` + anon admin probe | Headers present, `/api/admin/metrics` `401` | All headers present, `8790_ANON_ADMIN=401` | Security | `PASS` | Live probes |
| `REL-15` | `docs/security/` | Defensive security test suite | `run_all.py` | All pass | `350/350` PASS (`13.8s`) | Security | `PASS` | `docs/security/tests/run_all.py` |
| `REL-16` | `docs/ca_review/` | CA review verifier tamper/AI-name checks | 28 tests | All pass | `28/28` OK (`0.411s`) | Governance | `PASS` | `docs/ca_review` |
| `REL-17` | `ops/` | Backup & ops checks | 3 tests | All pass | `3/3` OK (`1.186s`) | Ops/DR | `PASS` | `ops/tests` |
| `REL-18` | `autoca/` | Live `browser_qa.py` E2E | `8795` | 32/32 OK | `32/32` OK (`0` CSP/ext errs) | Browser | `PASS` | `browser_qa.py` |
| `REL-19` | External: CA | Golden `30` & ITR `12` CA sign-off | Practicing CA + COP + UDIN | Independent human approvals | `0/30` golden, `0/12` ITR | Approval | `BLOCKED` | `REVIEW_TRACKER_42.md` |
| `REL-20` | External: CBDT | Official `Schema.zip` SHA-256 & ERI license | `AY2026-27` / `TY2026-27` | Pinned official schemas + ERI creds | Absent; live filing disabled | External | `BLOCKED` | `ITR_SCHEMA_AND_ERI_STATUS.md` |
| `REL-21` | External: DB | Oracle MySQL `8.4` + Connector/J vs sealed JAR | Real Oracle MySQL `8.4` | Verified MySQL `8.4` suite | Only `MariaDB 11.8.9` available | External | `BLOCKED` | `DB_CONCURRENCY_EVIDENCE.md` |
| `REL-22` | External: Infra | Cloud KMS, TLS certs, prod backups, prod bench | AWS/GCP KMS + prod hardware | Live KMS + representative benchmarks | `cloud_kms_configured: false` | External | `BLOCKED` | `PRODUCTION_DEPLOYMENT_READINESS.md` |
| `REL-23` | External: Legal | DPDP counsel review, real Grievance Officer, `hi.json` | `launch_gate_check.py` | `0` launch blockers | `rc=1`, `15` blockers (`LAUNCH_BLOCKED`) | Approval | `BLOCKED` | `launch_gate_check.py` |
| `REL-24` | External: OCR | Local Tesseract OCR (`FUTURE-09`) | Scanned PDF OCR | Verified OCR + human review | `tesseract` not installed | External | `BLOCKED` | `SCANNED_PDF_OCR_STATUS.md` |
| `REL-25` | External: PG/WA | Live payment gateway, CA payouts, WhatsApp (`FUTURE-06/07`) | Live credentials & approvals | Disabled until authorized | Not configured | External | `BLOCKED` | `PAYMENTS_CA_ASSIST_WHATSAPP_SPEC.md` |
| `REL-26` | Mobile / Play | Native Android / PWA Play Store packaging | Repo scan | N/A | Zero Android/PWA artifacts | Mobile | `NOT_APPLICABLE` | `PLAY_STORE_READINESS.md` |
| `REL-27` | CI/CD | `.github/workflows/` automated PR checks | Repo scan | N/A | Not present | DevOps | `NOT_RUN` | `FINAL_ENVIRONMENT_AUDIT.md` |
