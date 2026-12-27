# Backend Evidence Report (Phase 28 - DRAFT_UNAPPROVED)

Verified on branch `feat/blocker-closure-b1-b7` (Python `3.14.11`, C++20 `g++ 16.2.0`, SQLite WAL, `MariaDB 11.8.9` on Slice 1).

- **Routes locked & AuthZ-tested:** **51/51** `/api/v2/` routes in `autoca/tests/test_authz_matrix_autoca.py` (incl. `/api/v2/losses`, `/api/v2/tcs/compute`, `/api/v2/tds/quarterly-draft`, `/api/v2/dag/execute`, `/api/v2/rules/catalog`).
- **Validation hardened:** Strict non-negative checks across salary, other sources, deductions (respecting 4 boolean keys), credits, business turnover/receipts, VDA/buyback, GST/TDS/TCS/importers; `NON_RESIDENT` alias & legitimate negative losses preserved.
- **Security headers:** `CSP` (`manifest-src 'self'` on `8795`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Permissions-Policy`, `Referrer-Policy: no-referrer`, `CORP: same-origin`, `Cache-Control: no-store`.
- **Test evidence:** `autoca/tests` **`102/102` OK**, `integration/platform` **`46/46` OK**, `audit_tax_domains_p24.py` **`1,650/1,650` PASS**, `simulate_1950_cases.py` **`1,950/1,950` PASS**, live `healthcheck.sh` **`HEALTH_OK`**.
- **Detailed sub-reports:** `docs/tax-audit/`, `docs/testing/`, `docs/release/FINAL_DATABASE_REPORT.md`, `docs/release/FINAL_SECURITY_REPORT.md`.
