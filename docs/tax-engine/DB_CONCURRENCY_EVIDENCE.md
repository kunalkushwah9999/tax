# Database Concurrency & Migration Evidence (Blocker 3 / SL1-10)

**Status:** `PARTIAL` (real disposable **MariaDB `11.8.9-MariaDB-4` InnoDB** verification passed `6/6`; **Oracle MySQL `8.4` + Connector/J `26.10.0` verification for sealed `taxdesk/` `5.5.0` remains `BLOCKED`**).
**`mysql_evidence_current_for_this_jar`:** `false` (intentionally preserved — NOT Oracle MySQL `8.4`, and sealed `taxdesk/` `5.5.0` JAR was not re-run against MySQL `8.4`).

## 1. Environment Measured (Live Disposable Instance)

- **Binary:** `/usr/sbin/mysqld` (`11.8.9-MariaDB-4 from Debian`) initialized in an isolated `0700` temp directory via `mariadb-install-db --skip-networking` (Unix socket only; torn down cleanly after tests).
- **Client Driver:** `pymysql` (`autocommit=False`).
- **Storage Engine / Isolation:** `InnoDB`, `REPEATABLE-READ`, `innodb_flush_log_at_trx_commit=1`, UTC (`+00:00`).
- **Harness:** `integration/platform/test_mariadb_innodb_concurrency.py` (`6/6` passed).

## 2. Key Real-World Finding: MariaDB 11.8 vs Oracle MySQL 8.4

During `test_01_repeatable_read_lost_update_and_for_update_fix`:
- Naive `SELECT ...` followed by `UPDATE` across two concurrent `REPEATABLE-READ` transactions triggered **`OperationalError (1020): "Record has changed since last read in table 'tax_returns'; try restarting transaction"`** on MariaDB `11.8.9` (`innodb_snapshot_isolation` enabled by default).
- This differs from Oracle MySQL `8.4`, which silently overwrites the first update (classic lost update) unless locking reads (`SELECT ... FOR UPDATE`) or optimistic `WHERE version = %s` checks are used.
- With the TaxDesk locking contract (`SELECT seq FROM control_lock WHERE id=1 FOR UPDATE` + row `FOR UPDATE` + `WHERE version = %s`), **all 20 concurrent updates succeeded with 0 errors and exact final state `(write_count=20, version=21)`**, and stale `version=1` updates affected `0` rows.

## 3. All 6 Real InnoDB Checks Verified on MariaDB 11.8.9

1. `REPEATABLE-READ` conflict reproduction + `FOR UPDATE` singleton lock & optimistic `version` (`20/20` threads, zero lost updates).
2. Atomic rollback on `BEFORE INSERT` trigger `SIGNAL SQLSTATE '45000'` (neither `tax_returns` update nor `receipts` row survives).
3. Duplicate idempotency key race (`12` concurrent threads -> exactly `1` insert, `11` handled duplicate-key `1062`).
4. Restricted DML-only account (`tax_dml` denied `CREATE TABLE` and `DROP TABLE` with error `1142`; cross-tenant query returned `0` rows).
5. Non-retroactive `DECIMAL(20,2)` pricing + `8` concurrent `Rs 400.00` refund threads against `Rs 1000.00` quote -> exactly `2` refunded (`Rs 800.00 <= Rs 1000.00`), `6` denied.
6. Idempotent `CREATE TABLE IF NOT EXISTS` migration preserves existing data; `CHECK` constraint rejects `status='APPROVED'`.

## 4. Historical vs Missing Oracle MySQL 8.4 Evidence

- Sealed `taxdesk/startup_app/build/mysql_test_results.json` records prior evidence on **MySQL `8.4.13` + Connector/J `26.10.0`** (`20` named groups, `certificate_identity_verified: true`) for an earlier build, NOT current `5.5.0` JAR (`mysql_evidence_current_for_this_jar: false`).
- **Missing external prerequisite:** Oracle MySQL `8.4` server binary + pinned `mysql-connector-j-26.10.0.jar` (SHA-256 `cef70caf532833c9ab8f41f74773ce22c08bf503fad215c9c2ee1e9db87e759e`) to run `taxdesk/startup_app/test_mysql.py` and `test_concurrent_mysql.py` against `tax-platform-startup-5.5.0.jar`.
