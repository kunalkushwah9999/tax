"""Tests for forward-only SQLite migrations and SQLite-vs-MySQL8 parity checker (WP C07)."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

DB_DIR = Path(__file__).resolve().parent


def _load_mod(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, DB_DIR / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_parity = _load_mod("c07_parity", "check_schema_parity.py")
_migrate = _load_mod("c07_migrate", "migrate.py")
compare_schemas = _parity.compare_schemas
inspect_sqlite_ddl = _parity.inspect_sqlite_ddl
parse_mysql_ddl = _parity.parse_mysql_ddl
MigrationRunnerError = _migrate.MigrationRunnerError
SqlMigration = _migrate.SqlMigration
apply_migrations = _migrate.apply_migrations
load_migrations = _migrate.load_migrations


class DbMigrationAndParityTests(unittest.TestCase):
    def test_0001_matches_platform_schema_sql_byte_for_byte(self) -> None:
        import ast

        repo = Path(os.environ.get("TAXDESK_REPO_ROOT", str(DB_DIR.parent.parent)))
        tree = ast.parse((repo / "integration" / "platform" / "store.py").read_text(encoding="utf-8"))
        schema_sql = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SCHEMA_SQL" for t in node.targets):
                schema_sql = ast.literal_eval(node.value)
                break
        assert isinstance(schema_sql, str)
        sql = (DB_DIR / "migrations" / "0001_initial_sqlite.sql").read_text(encoding="utf-8")
        self.assertEqual(sql, schema_sql.lstrip("\n"))

    def test_apply_dry_run_idempotent_backup_and_newer_db_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.sqlite"
            migs = load_migrations(DB_DIR / "migrations")
            dry = apply_migrations(db, migs, dry_run=True)
            self.assertEqual(dry["db_version"], 0)
            self.assertEqual(len(dry["pending"]), len(migs))
            self.assertFalse(db.exists())

            first = apply_migrations(db, migs)
            self.assertEqual(first["applied"], [m.name for m in migs])
            second = apply_migrations(db, migs)
            self.assertEqual(second["applied"], [])

            # Add migration 2: creates automatic backup before applying.
            m2 = SqlMigration(version=2, name="0002_add_flag", path=Path(td) / "0002.sql", sql="CREATE TABLE mig_flag (k TEXT PRIMARY KEY);")
            res2 = apply_migrations(db, [*migs, m2], backup_dir=Path(td) / "bak")
            self.assertEqual(res2["applied"], ["0002_add_flag"])
            self.assertTrue(Path(res2["backup_path"]).exists())

            # Running older code (max v1) against v2 DB must refuse.
            with self.assertRaises(MigrationRunnerError) as cm:
                apply_migrations(db, migs)
            self.assertIn("DB_NEWER_THAN_CODE", str(cm.exception))

    def test_mid_migration_crash_rolls_back_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "crash.sqlite"
            migs = load_migrations(DB_DIR / "migrations")
            apply_migrations(db, migs)
            bad = SqlMigration(
                version=2,
                name="0002_bad",
                path=Path(td) / "0002_bad.sql",
                sql="CREATE TABLE should_rollback (id INTEGER PRIMARY KEY);\nINVALID SQL HERE;",
            )
            with self.assertRaises(MigrationRunnerError):
                apply_migrations(db, [*migs, bad])
            conn = sqlite3.connect(str(db))
            tbl = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='should_rollback'").fetchone()
            ver = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
            conn.close()
            self.assertIsNone(tbl)
            self.assertEqual(ver, 1)

    def test_checksum_mismatch_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "cs.sqlite"
            m1 = SqlMigration(version=1, name="0001_a", path=Path(td) / "a.sql", sql="CREATE TABLE t1 (id INTEGER PRIMARY KEY);")
            apply_migrations(db, [m1])
            m1_tampered = SqlMigration(version=1, name="0001_a", path=Path(td) / "a.sql", sql="CREATE TABLE t1 (id INTEGER PRIMARY KEY, x TEXT);")
            with self.assertRaises(MigrationRunnerError) as cm:
                apply_migrations(db, [m1_tampered])
            self.assertIn("CHECKSUM_MISMATCH", str(cm.exception))

    def test_parity_checker_reports_real_stage_b_differences(self) -> None:
        s_ddl = (DB_DIR / "migrations" / "0001_initial_sqlite.sql").read_text(encoding="utf-8")
        m_ddl = (DB_DIR / "schema_mysql8.sql").read_text(encoding="utf-8")
        rep = compare_schemas(inspect_sqlite_ddl(s_ddl), parse_mysql_ddl(m_ddl))
        self.assertEqual(rep["sqlite_table_count"], 18)
        self.assertEqual(rep["mysql_table_count"], 16)
        self.assertIn("pricing_versions", rep["only_sqlite_tables"])
        self.assertIn("tenant_keys", rep["only_mysql_tables"])
        self.assertFalse(rep["parity_exact"])

    def test_parity_checker_detects_column_nullability_and_pk_diff(self) -> None:
        s_sql = "CREATE TABLE foo (id TEXT PRIMARY KEY, name TEXT NOT NULL, extra TEXT);"
        m_sql = "CREATE TABLE foo (id INT NOT NULL, name VARCHAR(50) NULL, PRIMARY KEY (id)) ENGINE=InnoDB;"
        rep = compare_schemas(inspect_sqlite_ddl(s_sql), parse_mysql_ddl(m_sql))
        self.assertFalse(rep["parity_exact"])
        self.assertEqual(rep["column_diffs"][0]["only_sqlite"], ["extra"])
        self.assertEqual(rep["column_diffs"][0]["nullability_diff"][0]["column"], "name")


if __name__ == "__main__":
    unittest.main()
