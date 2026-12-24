# Database Consistency Report (`docs/testing/DATABASE_CONSISTENCY_REPORT.md`)

## Actual Engines Tested in This Repository Session
1. **Disposable Real MariaDB `11.8.9-MariaDB-4` (`InnoDB`, `REPEATABLE-READ`, UTC, Unix socket):**
   - Harness: `integration/platform/test_mariadb_innodb_concurrency.py` (**`6/6` PASS**, `1.478 s`).
   - **Important distinction:** `MariaDB 11.8.9` is **NOT** Oracle MySQL `8.4`. On naive snapshot read-modify-write, MariaDB `11.8.9` throws `OperationalError(1020)` (`innodb_snapshot_isolation=ON`), whereas Oracle MySQL `8.4` silently overwrites unless `SELECT ... FOR UPDATE` / optimistic `WHERE version = %s` is used.
   - Verified: `20/20` concurrent `FOR UPDATE` zero-loss writes (`version=21`), trigger rollback atomicity (`SIGNAL SQLSTATE '45000'`), `12`-thread idempotency race (`1` inserted, `11` duplicate-key `1062`), restricted DML-only user denied `CREATE`/`DROP` (`1142`), `8`-thread refund cap (`2/8` refunded, `Rs 800 <= Rs 1000`), and `CHECK` constraint rejecting `status='APPROVED'`.
2. **SQLite WAL (local `integration/platform/` & `autoca/`):**
   - Verified `integration/platform` (`46/46` incl. `backup.py verify --expected-sha256` tamper `rc=2`, `prune_expired_auth_rows`, `crypto_shred` + `VACUUM`, `test_slice1_pricing_ops` concurrent refund `[201,409,409,409]`).
   - SQLite is **not** cited as proof of Oracle MySQL `8.4` locking semantics.

## External Gap Still Open
- Sealed `taxdesk/` `5.5.0` JAR reports **`mysql_evidence_current_for_this_jar: false`**.
- Re-running `taxdesk/startup_app/test_mysql.py` & `test_concurrent_mysql.py` requires **Oracle MySQL `8.4`** + pinned `mysql-connector-j-26.10.0.jar`.
