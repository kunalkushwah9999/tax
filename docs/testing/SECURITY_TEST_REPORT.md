# Security Test Report (`docs/testing/SECURITY_TEST_REPORT.md`)

**Status:** `PASS` across tested localhost suites (**not** an external penetration test or production security certification).

| Check Suite | Scope | Actual Result |
|---|---|---|
| `simulate_1950_cases.py` (`security`, `100` probes) | Anon `401`, `STAFF DELETE` `403`, `STAFF` invite `403`, cross-tenant `PATCH` `404`, bogus Bearer `401`, CSV formula `=CMD` `422`, foreign `Host` `421`, path traversal `/../../etc/passwd`, SQLi `' OR 1=1--`, self-approval `LLM`/`000000` rejected (`claims` all `false`) | **`100/100` PASS** (`0` findings) |
| `autoca/tests/test_authz_matrix_autoca.py` | Route-complete AuthZ matrix across all **47** `/api/v2/` endpoints | **PASS** (inside `88/88` `autoca/tests`) |
| `docs/security/tests/run_all.py` | Repo security static & policy verification | **`350/350` PASS** (`12.7 s`) |
| `autoca/tests/browser_qa.py` | Strict CSP, `textContent`-only XSS safety, zero external network requests | **`32/32` PASS** (`0` SEVERE console/CSP errors) |
| `integration/scan_repo.py` | Secret/PII/float-money/overclaim/abs-path static scan | **`CLEAN (0 findings)`** |
| `autoca/tests/check_mutations_autoca.py` | 20 security & correctness mutants (CSRF, TE smuggling, cross-tenant, ETM MAC, XSS, formula, audit hash) | **`20/20` killed** (pre-P22; see `PROGRESS.md`) |

## Remaining Security Gaps
- Cloud KMS (`AWS KMS`/`GCP KMS`) not configured (`cloud_kms_configured: false`).
- External TLS termination, Nginx `nginx -t` on target VM, and independent third-party penetration testing pending.
- Local `tesseract-ocr` not installed (scanned PDF OCR fails closed with `OCR_REQUIRED_SCANNED_PDF`).
- Offline CA review cannot query live ICAI UDIN portal.
