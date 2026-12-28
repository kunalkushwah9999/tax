"""Forward-only SQLite migration runner (WP C07, stdlib only).

Features:
- Tracks applied versions in `schema_version(version, name, checksum_sha256, applied_at)`.
- Refuses to start when the database is newer than the known migrations in code.
- Creates an automatic SQLite `.backup()` snapshot before applying pending migrations.
- Runs each migration inside a transaction (`BEGIN IMMEDIATE ... COMMIT` / `ROLLBACK`).
- Dry-run mode prints pending migrations without touching the database.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from typing import Sequence


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


class MigrationRunnerError(RuntimeError):
    """Raised on checksum mismatch, newer DB version, or transactional failure."""


@dataclass(frozen=True)
class SqlMigration:
    version: int
    name: str
    path: Path
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def load_migrations(migrations_dir: Path = MIGRATIONS_DIR) -> list[SqlMigration]:
    items: list[SqlMigration] = []
    for p in sorted(migrations_dir.glob("*.sql")):
        stem = p.stem
        prefix = stem.split("_", 1)[0]
        if not prefix.isdigit():
            raise MigrationRunnerError(f"Invalid migration filename (must start with digits): {p.name}")
        items.append(SqlMigration(version=int(prefix), name=stem, path=p, sql=p.read_text(encoding="utf-8")))
    versions = [m.version for m in items]
    if len(versions) != len(set(versions)):
        raise MigrationRunnerError("Duplicate migration version numbers detected.")
    return sorted(items, key=lambda m: m.version)


def _backup_sqlite(src: Path, backup_path: Path) -> None:
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(src))
    dst_conn = sqlite3.connect(str(backup_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


def _ensure_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        " version INTEGER PRIMARY KEY,"
        " name TEXT NOT NULL,"
        " checksum_sha256 TEXT NOT NULL,"
        " applied_at TEXT NOT NULL"
        ")"
    )


def apply_migrations(
    db_path: Path,
    migrations: Sequence[SqlMigration] | None = None,
    *,
    dry_run: bool = False,
    backup_dir: Path | None = None,
) -> dict:
    migs = list(migrations if migrations is not None else load_migrations())
    max_code = max((m.version for m in migs), default=0)

    existed = db_path.exists() and db_path.stat().st_size > 0
    if dry_run and not existed:
        return {
            "dry_run": True,
            "db_version": 0,
            "max_code_version": max_code,
            "pending": [m.name for m in migs],
            "applied": [],
            "backup_path": None,
        }

    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        has_sv = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'"
        ).fetchone() is not None
        applied_rows = {}
        if has_sv:
            for row in conn.execute("SELECT version, name, checksum_sha256 FROM schema_version ORDER BY version"):
                applied_rows[int(row["version"])] = dict(row)

        db_max = max(applied_rows.keys(), default=0)
        if db_max > max_code:
            raise MigrationRunnerError(
                f"DB_NEWER_THAN_CODE: database version {db_max} exceeds code max version {max_code}."
            )

        mig_map = {m.version: m for m in migs}
        for ver, row in applied_rows.items():
            if ver in mig_map and mig_map[ver].checksum != row["checksum_sha256"]:
                raise MigrationRunnerError(
                    f"CHECKSUM_MISMATCH: migration {ver} ({row['name']}) changed after apply."
                )

        pending = [m for m in migs if m.version not in applied_rows]
        if dry_run:
            return {
                "dry_run": True,
                "db_version": db_max,
                "max_code_version": max_code,
                "pending": [m.name for m in pending],
                "applied": [],
                "backup_path": None,
            }

        backup_path: Path | None = None
        if pending and existed:
            bdir = backup_dir if backup_dir is not None else db_path.parent / "backups"
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup_path = bdir / f"{db_path.stem}_pre_mig_v{db_max}_{stamp}.sqlite"
            conn.close()
            _backup_sqlite(db_path, backup_path)
            conn = sqlite3.connect(str(db_path), isolation_level=None)
            conn.row_factory = sqlite3.Row

        conn.execute("PRAGMA foreign_keys=ON")
        _ensure_version_table(conn)
        applied_now: list[str] = []
        for m in pending:
            conn.execute("BEGIN IMMEDIATE")
            try:
                # Split safely on semicolons outside string literals via sqlite3.complete_statement.
                buf = ""
                for line in m.sql.splitlines(keepends=True):
                    stripped = line.strip()
                    if not buf and (not stripped or stripped.startswith("--")):
                        continue
                    buf += line
                    if sqlite3.complete_statement(buf):
                        conn.execute(buf)
                        buf = ""
                if buf.strip():
                    conn.execute(buf)
                conn.execute(
                    "INSERT INTO schema_version(version, name, checksum_sha256, applied_at) VALUES (?,?,?,?)",
                    (m.version, m.name, m.checksum, _utc_now()),
                )
                conn.execute("COMMIT")
                applied_now.append(m.name)
            except Exception as exc:
                conn.execute("ROLLBACK")
                raise MigrationRunnerError(f"MIGRATION_FAILED at {m.name}: {exc}") from exc

        return {
            "dry_run": False,
            "db_version": max(db_max, max((m.version for m in pending), default=0)),
            "max_code_version": max_code,
            "pending": [m.name for m in pending],
            "applied": applied_now,
            "backup_path": str(backup_path) if backup_path else None,
        }
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TaxDesk forward-only SQLite migration runner (WP C07).")
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--migrations-dir", type=Path, default=MIGRATIONS_DIR)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    migs = load_migrations(args.migrations_dir)
    out = apply_migrations(args.db, migs, dry_run=args.dry_run, backup_dir=args.backup_dir)
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
