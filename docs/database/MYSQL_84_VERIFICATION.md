# MySQL 8.4 & Connector/J Verification (`docs/database/MYSQL_84_VERIFICATION.md`)

**Status:** **Python/PyMySQL InnoDB `6/6 PASS` on real Oracle MySQL `8.4.13` (CI run `51609928870`)**; sealed Java `5.5.0` JAR Connector/J test remains **`BLOCKED_EXTERNAL`**.

## 1. Real Oracle MySQL `8.4.13` Verified Evidence (GitHub Actions CI)
- **CI Run:** `51609928870` (`feat/blocker-closure-b1-b7`, commit `76058d07`, job `mysql-84-integration`, `SUCCESS`).
- **Engine Output:** `{"db_engine": "8.4.13", "isolation_level": "REPEATABLE-READ", "is_oracle_mysql_8": true, "sealed_jar_mysql_evidence_current": false}`
- **Result:** **`6/6 OK` in `0.210s`** — lost-update / `FOR UPDATE` locking, atomic trigger rollback, `12`-thread duplicate idempotency race, restricted `'tax_dml'@'%'` `1142` DDL denial & tenant isolation, non-retroactive pricing & `8`-thread refund cap, and idempotent migration + `CHECK` constraint.
- **Fixes verified in CI:** `unittest discover` (isolated `-I` mode), `cryptography` for `caching_sha2_password`, restricted `tax_dml` connection in TCP mode with ephemeral `secrets.token_urlsafe(12)` password, and `%%` escaping inside PyMySQL `mogrify()`.

## 2. Local Verified Evidence (MariaDB `11.8.9`)
- `integration/platform` `46/46` OK (`17.147s`), including `6/6` InnoDB concurrency tests on `11.8.9-MariaDB-4 from Debian` (`REPEATABLE-READ`).

## 3. Remaining External Requirement
- Run sealed `taxdesk/` Java `5.5.0` JAR Connector/J test suite against managed Oracle MySQL `8.4` / HeatWave (`sealed_jar_mysql_evidence_current` and `mysql_evidence_current_for_this_jar` remain `false` until executed).
