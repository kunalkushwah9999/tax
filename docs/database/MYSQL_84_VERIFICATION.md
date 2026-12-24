# MySQL 8.4 & Connector/J Verification (`docs/database/MYSQL_84_VERIFICATION.md`)

**Status:** `PARTIALLY_COMPLETE` / `BLOCKED_EXTERNAL` for real Oracle MySQL `8.4` execution.

## 1. Local Verified Evidence (MariaDB != Oracle MySQL 8.4)
- **Server:** `11.8.9-MariaDB-4 from Debian` (disposable isolated Unix-socket instance via `integration/platform/test_mariadb_innodb_concurrency.py`).
- **Isolation:** `REPEATABLE-READ`.
- **Result:** `integration/platform` `46/46` OK (`17.147s`), including all `6/6` InnoDB concurrency tests (`1020` snapshot conflict detected on naive read-modify-write, `20/20` zero-loss under `FOR UPDATE`, rollback, idempotency, refund cap).
- **Explicit honesty flag:** `is_oracle_mysql_8: false`, `sealed_jar_mysql_evidence_current: false`, `mysql_evidence_current_for_this_jar: false`.

## 2. CI Job Prepared for Real Oracle MySQL 8.4 (`.github/workflows/ci.yml`)
- Added `mysql-84-integration` job using official `mysql:8.4` service container (`ports: 3306:3306`, health-check ping, `PyMySQL==1.1.1`).
- Updated `integration/platform/test_mariadb_innodb_concurrency.py` to support TCP CI env vars (`TAXDESK_TEST_MYSQL_HOST`, `TAXDESK_TEST_MYSQL_PORT`, `TAXDESK_TEST_MYSQL_USER`, `TAXDESK_TEST_MYSQL_PASSWORD`) while preserving isolated Unix-socket execution locally.
- YAML validated via `yaml.safe_load` (`CI_JOBS: ['container-build-smoke', 'mysql-84-integration', 'verify']`).
- **Actual execution status on Oracle MySQL 8.4:** **`NOT_RUN`** (requires GitHub Actions runner after authorized push to `feat/blocker-closure-b1-b7`).

## 3. Remaining External Requirement
- Run `mysql-84-integration` on GitHub Actions AND run sealed `taxdesk/` Java `5.5.0` JAR Connector/J tests against managed Oracle MySQL `8.4` / HeatWave before claiming production DB readiness.
