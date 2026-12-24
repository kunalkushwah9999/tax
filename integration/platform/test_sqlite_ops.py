"""Tests for T4 SQLite WAL operations: online backup/restore, migrations, crypto-shredding, CLI."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.sqlite_ops import (  # noqa: E402
    DEFAULT_MIGRATIONS,
    CryptoShreddedError,
    Migration,
    MigrationError,
    SQLiteOpsError,
    apply_migrations,
    file_sha256,
    get_encrypted_blob,
    migrate_db,
    online_backup,
    put_encrypted_blob,
    shred_tenant_keys,
    verified_restore,
    verify_all_audit_chains,
    verify_backup,
    wal_checkpoint_truncate,
)
from integration.platform.store import TaxDeskStore  # noqa: E402


class SqliteOpsTests(unittest.TestCase):
    """Verify backup, restore, WAL checkpointing, checksummed migrations, and crypto-shredding."""

    def _seed_store(self, db_path: Path) -> tuple[str, str]:
        st = TaxDeskStore(str(db_path), pbkdf2_iterations=100)
        try:
            cred = "SqlOps#" + str(12345678)
            r1 = st.register(
                email="ten1@example.invalid",
                password=cred,
                display_name="Tenant One",
                accepts_notice_version="v1",
                request_id="req_seed_1",
                ip="127.0.0.1",
            )
            r2 = st.register(
                email="ten2@example.invalid",
                password=cred,
                display_name="Tenant Two",
                accepts_notice_version="v1",
                request_id="req_seed_2",
                ip="127.0.0.1",
            )
            return r1["tenant"]["id"], r2["tenant"]["id"]
        finally:
            st.close()

    def test_online_backup_wal_checkpoint_and_verified_restore(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_t4_bak_") as td:
            root = Path(td)
            live_db = root / "live.db"
            bak_db = root / "backups" / "live_bak.db"
            restored_db = root / "restore" / "live.db"
            t1, t2 = self._seed_store(live_db)

            # Live concurrent connection open in WAL mode while online_backup runs
            live_conn = sqlite3.connect(str(live_db), isolation_level=None)
            try:
                live_conn.execute("PRAGMA journal_mode=WAL")
                live_conn.execute("UPDATE tenants SET display_name = 'Tenant One WAL' WHERE id = ?", (t1,))

                res_bak = online_backup(live_db, bak_db)
                self.assertEqual(res_bak["integrity_check"], "ok")
                self.assertEqual(res_bak["fk_errors"], 0)
                self.assertEqual(res_bak["tenants_verified"], 2)
                self.assertGreaterEqual(res_bak["audit_events_verified"], 2)

                with self.assertRaises(SQLiteOpsError):
                    online_backup(live_db, bak_db, overwrite=False)
                online_backup(live_db, bak_db, overwrite=True)
            finally:
                live_conn.close()

            ckpt = wal_checkpoint_truncate(bak_db)
            self.assertEqual(ckpt["busy"], 0)

            # Wrong expected sha256 rejected BEFORE touching target
            with self.assertRaises(SQLiteOpsError):
                verified_restore(bak_db, restored_db, expected_sha256="0" * 64)
            self.assertFalse(restored_db.exists())

            # Tampered audit event in backup copy is detected and refused before overwrite
            bad_audit_bak = root / "bad_audit.db"
            online_backup(bak_db, bad_audit_bak)
            c_bad = sqlite3.connect(str(bad_audit_bak), isolation_level=None)
            c_bad.execute("UPDATE audit_events SET action = 'evil.tamper' WHERE tenant_id = ?", (t1,))
            c_bad.close()
            with self.assertRaises(SQLiteOpsError):
                verify_backup(bad_audit_bak)
            with self.assertRaises(SQLiteOpsError):
                verified_restore(bad_audit_bak, restored_db)
            self.assertFalse(restored_db.exists())

            # Sequence gap / head mismatch caught
            bad_head_bak = root / "bad_head.db"
            online_backup(bak_db, bad_head_bak)
            c_h = sqlite3.connect(str(bad_head_bak), isolation_level=None)
            c_h.execute("UPDATE tenants SET audit_head = ? WHERE id = ?", ("a" * 64, t2))
            c_h.close()
            with self.assertRaises(SQLiteOpsError):
                verify_backup(bad_head_bak)

            # Corrupt SQLite bytes rejected cleanly
            corrupt_bak = root / "corrupt.db"
            corrupt_bak.write_bytes(b"not a valid sqlite file at all" * 64)
            with self.assertRaises(SQLiteOpsError):
                verify_backup(corrupt_bak)

            # Verified restore onto an existing valid DB creates pre-restore snapshot and preserves WAL update
            restored_db.parent.mkdir(parents=True, exist_ok=True)
            online_backup(bak_db, restored_db)
            res_rest = verified_restore(bak_db, restored_db, expected_sha256=file_sha256(bak_db))
            self.assertEqual(res_rest["integrity_check"], "ok")
            self.assertIsNotNone(res_rest["pre_restore_snapshot"])
            self.assertEqual(res_rest["source_sha256"], file_sha256(bak_db))
            c_ver = sqlite3.connect(str(restored_db))
            c_ver.row_factory = sqlite3.Row
            name_after = c_ver.execute("SELECT display_name FROM tenants WHERE id = ?", (t1,)).fetchone()["display_name"]
            c_ver.close()
            self.assertEqual(name_after, "Tenant One WAL")

    def test_forward_only_checksummed_migrations(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_t4_mig_") as td:
            db_path = Path(td) / "mig.db"
            self._seed_store(db_path)

            r1 = migrate_db(db_path, DEFAULT_MIGRATIONS)
            self.assertEqual(r1["newly_applied"], [1, 2, 3])
            self.assertEqual(r1["head_version"], 3)

            # Idempotent re-run applies nothing
            r2 = migrate_db(db_path, DEFAULT_MIGRATIONS)
            self.assertEqual(r2["newly_applied"], [])

            # Append forward migration v4 cleanly
            m4 = Migration(4, "0004_notes_tbl", "CREATE TABLE notes_t (id TEXT PRIMARY KEY, body TEXT);")
            r3 = migrate_db(db_path, (*DEFAULT_MIGRATIONS, m4))
            self.assertEqual(r3["newly_applied"], [4])

            # Checksum tampering of already-applied v2 MUST be refused loudly
            bad_m2 = Migration(2, DEFAULT_MIGRATIONS[1].name, DEFAULT_MIGRATIONS[1].sql + "\n-- tampered")
            with self.assertRaises(MigrationError):
                migrate_db(db_path, (DEFAULT_MIGRATIONS[0], bad_m2, DEFAULT_MIGRATIONS[2], m4))

            # Missing applied migration or renamed migration MUST be refused
            with self.assertRaises(MigrationError):
                migrate_db(db_path, (DEFAULT_MIGRATIONS[0], DEFAULT_MIGRATIONS[2], m4))
            renamed_m2 = Migration(2, "0002_wrong_name", DEFAULT_MIGRATIONS[1].sql)
            with self.assertRaises(MigrationError):
                migrate_db(db_path, (DEFAULT_MIGRATIONS[0], renamed_m2, DEFAULT_MIGRATIONS[2], m4))

            # Backfilling an older skipped version <= max_applied MUST fail forward-only check
            conn = sqlite3.connect(str(db_path), isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                backfill = Migration(2, "0002_dup", "SELECT 1;")
                with self.assertRaises(MigrationError):
                    apply_migrations(conn, (DEFAULT_MIGRATIONS[0], backfill, DEFAULT_MIGRATIONS[2], m4))
                # Atomic rollback on failed DDL: table created in statement 1 must NOT survive statement 2 failure
                bad_ddl = Migration(
                    5,
                    "0005_partial_fail",
                    "CREATE TABLE should_rollback (id TEXT PRIMARY KEY);\nCREATE INVALID SQL SYNTAX HERE;",
                )
                with self.assertRaises(MigrationError):
                    apply_migrations(conn, (*DEFAULT_MIGRATIONS, m4, bad_ddl))
                survived = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='should_rollback'").fetchone()
                self.assertIsNone(survived)
            finally:
                conn.close()

    def test_per_tenant_crypto_shred_isolation_and_unrecoverability(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_t4_shred_") as td:
            db_path = Path(td) / "shred.db"
            t_a, t_b = self._seed_store(db_path)

            secret_a = b"SENSITIVE_TAXPAYER_A_SECRET_DOC_2026"
            secret_b = b"ACTIVE_TAXPAYER_B_PROTECTED_DOC_2026"
            conn = sqlite3.connect(str(db_path), isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                put_encrypted_blob(conn, tenant_id=t_a, blob_id="doc_1", plaintext=secret_a)
                put_encrypted_blob(conn, tenant_id=t_b, blob_id="doc_1", plaintext=secret_b)
                # Create & delete a large filler table before a trailing table so freelist_count > 0 before VACUUM
                conn.execute("CREATE TABLE IF NOT EXISTS _vac_probe (payload BLOB)")
                conn.execute("INSERT INTO _vac_probe (payload) VALUES (?)", (b"Z" * 131072,))
                conn.execute("CREATE TABLE IF NOT EXISTS _vac_anchor (payload BLOB)")
                conn.execute("INSERT INTO _vac_anchor (payload) VALUES (?)", (b"A" * 4096,))
                conn.execute("DROP TABLE _vac_probe")
                self.assertGreater(int(conn.execute("PRAGMA freelist_count").fetchone()[0]), 0)
                self.assertEqual(get_encrypted_blob(conn, tenant_id=t_a, blob_id="doc_1"), secret_a)
                self.assertEqual(get_encrypted_blob(conn, tenant_id=t_b, blob_id="doc_1"), secret_b)

                # Tamper MAC tag -> rejected
                row_b = conn.execute("SELECT tag_b64 FROM encrypted_blobs WHERE tenant_id = ? AND blob_id = 'doc_1'", (t_b,)).fetchone()
                bad_tag = bytearray(base64.b64decode(row_b["tag_b64"].encode("ascii")))
                bad_tag[0] ^= 0xFF
                conn.execute("UPDATE encrypted_blobs SET tag_b64 = ? WHERE tenant_id = ? AND blob_id = 'doc_1'", (base64.b64encode(bytes(bad_tag)).decode("ascii"), t_b))
                with self.assertRaises(SQLiteOpsError):
                    get_encrypted_blob(conn, tenant_id=t_b, blob_id="doc_1")
                # Restore original tag for t_b
                conn.execute("UPDATE encrypted_blobs SET tag_b64 = ? WHERE tenant_id = ? AND blob_id = 'doc_1'", (row_b["tag_b64"], t_b))

                # Capture raw DEK of t_a before shredding so we verify key destruction on disk
                dek_a_b64 = conn.execute("SELECT key_b64 FROM tenant_keys WHERE tenant_id = ?", (t_a,)).fetchone()["key_b64"].encode("ascii")
            finally:
                conn.close()

            shred_res = shred_tenant_keys(db_path, tenant_id=t_a, vacuum=True)
            self.assertTrue(shred_res["had_active_key"])
            self.assertEqual(shred_res["blobs_unrecoverable"], 1)

            # Verify plaintext & shredded DEK are absent from raw SQLite + WAL bytes on disk
            raw_disk = db_path.read_bytes()
            wal_path = Path(str(db_path) + "-wal")
            if wal_path.exists():
                raw_disk += wal_path.read_bytes()
            self.assertNotIn(secret_a, raw_disk)
            self.assertNotIn(dek_a_b64, raw_disk)

            conn2 = sqlite3.connect(str(db_path), isolation_level=None)
            conn2.row_factory = sqlite3.Row
            try:
                # VACUUM must reclaim all freelist pages created before shredding
                freelist = int(conn2.execute("PRAGMA freelist_count").fetchone()[0])
                self.assertEqual(freelist, 0, msg=f"Expected VACUUM to clear freelist pages, got {freelist}")
                with self.assertRaises(CryptoShreddedError):
                    get_encrypted_blob(conn2, tenant_id=t_a, blob_id="doc_1")
                with self.assertRaises(CryptoShreddedError):
                    put_encrypted_blob(conn2, tenant_id=t_a, blob_id="doc_2", plaintext=b"nope")
                # Tenant B unaffected and audit hash chain remains cryptographically valid
                self.assertEqual(get_encrypted_blob(conn2, tenant_id=t_b, blob_id="doc_1"), secret_b)
                audit_check = verify_all_audit_chains(conn2)
                self.assertEqual(audit_check["tenants_verified"], 2)
                t_a_status = conn2.execute("SELECT status FROM tenants WHERE id = ?", (t_a,)).fetchone()["status"]
                self.assertEqual(t_a_status, "ERASED")
            finally:
                conn2.close()

    def test_backup_cli_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_t4_cli_") as td:
            root = Path(td)
            db = root / "cli.db"
            bak = root / "cli_bak.db"
            rest = root / "cli_rest.db"
            t_a, _ = self._seed_store(db)

            def run_cli(*args: str) -> dict[str, object]:
                cp = subprocess.run(
                    [sys.executable, "-I", "-B", str(PLATFORM_DIR / "backup.py"), *args],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp.returncode, 0, msg=f"CLI failed {args}: {cp.stderr}\n{cp.stdout}")
                return json.loads(cp.stdout)

            m_out = run_cli("migrate", "--db", str(db))
            self.assertEqual(m_out["result"]["head_version"], 3)
            run_cli("checkpoint", "--db", str(db))
            b_out = run_cli("backup", "--db", str(db), "--out", str(bak))
            sha = b_out["result"]["sha256"]
            run_cli("verify", "--db", str(bak), "--expected-sha256", str(sha))
            run_cli("restore", "--backup", str(bak), "--target", str(rest), "--expected-sha256", str(sha))
            sh_out = run_cli("shred", "--db", str(rest), "--tenant-id", t_a)
            self.assertEqual(sh_out["result"]["tenant_id"], t_a)

            bad = subprocess.run(
                [sys.executable, "-I", "-B", str(PLATFORM_DIR / "backup.py"), "verify", "--db", str(bak), "--expected-sha256", "f" * 64],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
