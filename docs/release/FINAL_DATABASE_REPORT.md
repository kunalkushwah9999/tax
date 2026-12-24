# Final Database & Recovery Report (Phase 26)

## 1. SQLite WAL Restart Durability (`autoca/backend/store_v3.py`)

Executed via `autoca/tests/certify_release_p26.py` (`run_wal_durability_test`) on a real temporary **file-backed SQLite WAL database**:
1. Started Server 1 -> registered user `wal.cert@example.invalid`, saved return `WAL-Ret-1` (`ac_cdf66dd633f9`), created client `WAL Client`, created task `WAL Form 16` (all `201`).
2. Executed clean `shutdown()` + `server_close()`.
3. Started brand-new Server 2 against the **same** SQLite WAL file -> logged in (`200`), confirmed `1` return, `1` client, `1` task, and `GET /api/v2/audit/verify` returned `{"ok": true, "audit": {"ok": true, "checked": 5, "head_hash": "..."}}`.
- **Snapshot history preservation:** Editing/saving a second return created a distinct snapshot ID (`snapshots_preserved: 2`); prior return record remained intact.

## 2. MariaDB `11.8.9` InnoDB `REPEATABLE-READ` Suite (`integration/platform/`)

Re-verified in Phase 26 after `router.py` security-header update:
- `integration/platform`: **`46/46` OK** (`15.918s`), including `test_mariadb_innodb_concurrency.py` (`mysqld 11.8.9-MariaDB-4`, `REPEATABLE-READ`, `is_oracle_mysql_8: false`, `sealed_jar_mysql_evidence_current: false`):
  - `20/20` zero-loss concurrent writes under `FOR UPDATE` + optimistic `version`
  - Trigger rollback, idempotency race (`1/12`), DML-only `1142` denial, refund cap (`2/8`)

## 3. Backup & Tamper Verification (`ops/tests`)

- `python3 -I -B -m unittest discover -s ops/tests -p "test_*.py"`: **`3/3` OK** (`1.186s`).
- Prior Phase 20 `backup.py` backup/verify/tamper drill (`tamper_rc=2`) remains recorded in `docs/tax-engine/KMS_AND_INFRA_STATUS.md`.

## 4. Oracle MySQL `8.4` Compatibility Status (`BLOCKED`)

**NOT VERIFIED.** Local environment provides `mysqld Ver 11.8.9-MariaDB-4`, NOT Oracle MySQL `8.4`. `mysql_evidence_current_for_this_jar` remains **`false`** on sealed `taxdesk/` `5.5.0`. Do NOT substitute SQLite or MariaDB evidence as Oracle MySQL `8` certification.
