# Tax Engine & Platform Security Model (`docs/tax-engine/SECURITY_MODEL.md`)

## Threat Surface & Verified Defenses

| Threat Category | Mechanism & Location | Verified Test Evidence |
|---|---|---|
| Loopback DNS rebinding & smuggling | Strict `Host` port `1..65535`, duplicate `Host` `400`, `Transfer-Encoding` rejected (`autoca/backend/server.py`, `integration/platform/server.py`) | `test_authz_matrix_autoca.py`, `test_deep_adversarial_v10.py` |
| BFLA / BOLA / Cross-tenant isolation | Server-side tenant scoping (`tenant_id`), `STAFF` `DELETE` -> `403`, cross-tenant -> `404` (`47/47` `/api/v2/` routes locked); `DagNodeCache` strictly keyed by `tenant_scope` | `test_authz_matrix_autoca.py`, `test_dag_orchestrator_p22.py` |
| Money precision & type confusion | Zero float money (`__int128` paise C++20, `Decimal`/int paise Python, `BigInt` paise JS); rejects `NaN`/`Infinity`/`bool`/non-scalar JSON/Unicode digits | `80/80` `autoca/tests`, `integration/scan_repo.py` (`CLEAN`) |
| XSS, CSP & CSV formula injection | Strict CSP `default-src 'self'`, `textContent`-only DOM rendering, `html.escape(..., quote=True)` exports, `=+-@\t\r` formula-prefix rejection/neutralization | `browser_qa.py` (`32/32`, `0` console/CSP errors), `browser_e2e_slice1.py` |
| CSRF & session hygiene | Custom header check on cookie-authenticated mutations, `HttpOnly`, timing-safe PBKDF2-SHA256 & `hmac.compare_digest`, TOTP downgrade `409` block, login lockout | `test_autoca_v7.py`, `integration/platform` (`46/46`) |
| Malicious PDF / OCR / prompt injection | Magic header check, 5 MB cap, FlateDecode bomb cap, zero-temp-file `pdftotext` stdout killer, `untrusted_ocr_data: true`, `human_confirmation_required: true`, missing fields stay `null` | `test_scanned_pdf_ocr_b6.py`, `test_deep_adversarial_v10.py` |
| Approval / self-certification bypass | ASCII-only membership/UDIN validation, `000000` rejected, self-approval/AI names rejected, `CHECK` constraints blocking `'APPROVED'`, automated `launch_gate_check.py` | `docs/ca_review` (`28/28`, `30/30` mutants), `test_launch_gate_check.py` |
| Fault injection & partial results | Node exceptions fail closed (`BLOCKED`, zero raw trace leak); Path A/B >= Rs 0.01 delta trips `VERIFICATION_FAILED`; unmatched TDS credits never auto-confirmed | `test_dag_orchestrator_p22.py`, `test_verifier_dual_engine.py` |
| Encryption, backup & audit integrity | `KMS1`/`ETM1` tenant-AAD envelope wrapping (`validate=True`), SHA-256 hash-chained `audit_events`, `backup.py verify --expected-sha256` (`tamper_rc=2`) | `KMS_AND_INFRA_STATUS.md`, `docs/security/tests/run_all.py` (`350/350`) |

## Remaining Security & Infrastructure Gaps
- Cloud KMS (`AWS KMS` / `GCP KMS`) not configured (`cloud_kms_configured: false`); `autoca` uses stdlib HMAC-CTR EtM rather than FIPS-certified AES-256-GCM library.
- Live TLS/Nginx termination, external penetration testing, and managed DB PITR backups are unexecuted on target infrastructure.
- Local `tesseract-ocr` binary is absent (scanned PDF OCR fails closed with `OCR_REQUIRED_SCANNED_PDF`).
- Official ICAI UDIN portal verification, CBDT ERI credentials, and legal counsel review of DPDP notices remain external dependencies.
