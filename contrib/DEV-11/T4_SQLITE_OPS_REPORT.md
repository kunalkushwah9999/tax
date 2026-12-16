# T4 — SQLite Operations & Crypto-Shredding Report (DEV-11 / Neon)

Date: 2026-12-16
Branch: `neon/work`
Scope: `T4` online SQLite backup/restore, WAL checkpointing, forward-only checksummed migrations, per-tenant encrypted-blob crypto-shredding, and CLI (`integration/platform/{sqlite_ops.py,backup.py}`).

## 1. Deliverables Implemented

1. **Core SQLite Operations (`integration/platform/sqlite_ops.py`)**
   - **`online_backup()` & `wal_checkpoint_truncate()`:** Stages SQLite Online Backup API (`Connection.backup(..., pages=64)`) to a temporary sibling file, runs `PRAGMA wal_checkpoint(TRUNCATE)` (failing closed on busy/partial WAL frames), runs `verify_backup()` (`PRAGMA integrity_check == 'ok'`, `PRAGMA foreign_key_check == []`, and `verify_all_audit_chains()` across every tenant), and commits via atomic `os.replace()`.
   - **`verified_restore()`:** Verifies backup file checksum, structural integrity, FK consistency, and `audit_events` hash chains *before* touching the target path; creates an optional `.pre_restore_<hex>` snapshot if a live target DB exists; restores cleanly via `.backup()`, truncates WAL/SHM sidecars, and re-verifies post-restore.
   - **Forward-Only Checksummed Migrations (`DEFAULT_MIGRATIONS`, `apply_migrations()`, `check_migration_integrity()`, `migrate_db()`):**
     - Tracks `(version, name, checksum, applied_at)` in `schema_migrations` (`sha256` of SQL text).
     - Enforces strictly increasing migration versions (`v1`..`v3` built in: `0001_schema_migrations_table`, `0002_tenant_encrypted_blobs`, `0003_sqlite_perf_indexes`).
     - Refuses any run where an already-applied migration is missing, renamed, or has a modified checksum (`MigrationError`), refuses backfilling `version <= max_applied`, and executes multi-statement DDL inside an atomic `BEGIN IMMEDIATE ... COMMIT` transaction (rolling back partial tables on failure).
   - **Per-Tenant Encrypted Blobs & Key-Destruction Crypto-Shredding (`put_encrypted_blob()`, `get_encrypted_blob()`, `shred_tenant_keys()`):**
     - Generates a random 32-byte per-tenant DEK (`tenant_keys`) and random 16-byte per-blob nonce; encrypts using domain-separated HMAC/SHA-256 CTR + Encrypt-then-MAC (`EtM`) authenticated against `AAD = f"{tenant_id}|{blob_id}"` and verified with `hmac.compare_digest`.
     - `shred_tenant_keys()` overwrites the tenant's DEK with a non-key sentinel (`state = 'SHREDDED'`), marks tenant `status = 'ERASED'` + pending `ERASURE` `data_requests` as `'DONE'`, preserves the tamper-evident `audit_events` hash chain, and executes `PRAGMA wal_checkpoint(TRUNCATE)` + `VACUUM` so raw `.db` / `-wal` disk bytes contain neither plaintext nor prior DEK bytes.

2. **CLI (`integration/platform/backup.py`)**
   - Subcommands (`python -I -B integration\platform\backup.py ...`): `checkpoint`, `backup`, `verify`, `restore`, `migrate`, `shred`. Emits compact JSON output and non-zero exit `2` on validation/integrity/crypto errors.

## 2. Verification (Observed After Final Edit)

- `python -I -B integration\platform\test_sqlite_ops.py` -> `Ran 4 tests in 3.387s OK`:
  - Concurrent WAL `online_backup`, overwrite guard, `wal_checkpoint_truncate`, `PRAGMA integrity_check`, SHA-256 mismatch rejection, tampered `audit_events` / head refusal before overwrite, `verified_restore` + pre-restore snapshot.
  - Forward-only checksummed migrations (`v1..v3`, idempotent re-run, `v4` append, checksum/name/missing rejection, backfill refusal, atomic multi-statement DDL rollback).
  - Per-tenant crypto-shredding isolation (MAC tag tamper rejection, AAD tenant binding, Tenant A key destruction + `VACUUM` + WAL truncate leaving zero plaintext/DEK bytes on raw disk while Tenant B decrypts cleanly and `verify_all_audit_chains()` passes across both tenants).
  - End-to-end CLI subprocess tests for all 6 subcommands plus negative checksum failure exit code `2`.
- `python -I -B integration\platform\check_sqlite_ops_mutations.py` -> `mutants planted: 22, killed: 22` (`sqlite_ops.py` `01..21`, `backup.py` `22`).
- `python -I -B integration\scan_repo.py` -> `scan_repo: CLEAN (0 findings)`.
- `integration\prepush.cmd` -> verified `PREPUSH: PASS` (`16/16` suites PASSED, `14/14` manifests, `integration/MANIFEST.sha256` `52` files, seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact).

## 3. Boundaries & Claims

- Modified/created only permitted `DEV-11` files under `integration/platform/`, `integration/MANIFEST.sha256`, and `contrib/DEV-11/`.
- All compliance/approval claims remain `false` (`0/30` golden, `0/12` ITR CA-approved; `SNAPSHOT_NOT_EXPECTED_VALUE`).
