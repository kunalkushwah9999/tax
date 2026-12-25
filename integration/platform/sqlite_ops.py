"""SQLite WAL operations: verified online backup/restore, checksummed migrations, and crypto-shred."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
from typing import Any, Sequence

from .store import ZERO_HEX64


class SQLiteOpsError(RuntimeError):
    """Base error for SQLite backup, restore, migration, or verification failures."""


class MigrationError(SQLiteOpsError):
    """Raised when forward-only checksummed migration invariants fail."""


class CryptoShreddedError(SQLiteOpsError):
    """Raised when attempting to decrypt a blob whose tenant key has been destroyed."""


@dataclass(frozen=True)
class Migration:
    """Single forward-only SQL schema migration."""

    version: int
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


SCHEMA_MIGRATIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS schema_migrations (\n"
    "  version INTEGER PRIMARY KEY,\n"
    "  name TEXT NOT NULL,\n"
    "  checksum TEXT NOT NULL,\n"
    "  applied_at TEXT NOT NULL\n"
    ");"
)

DEFAULT_MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        name="0001_schema_migrations_table",
        sql=SCHEMA_MIGRATIONS_DDL,
    ),
    Migration(
        version=2,
        name="0002_tenant_encrypted_blobs",
        sql=(
            "CREATE TABLE IF NOT EXISTS tenant_keys (\n"
            "  tenant_id TEXT PRIMARY KEY,\n"
            "  key_b64 TEXT NOT NULL,\n"
            "  state TEXT NOT NULL CHECK (state IN ('ACTIVE','SHREDDED')),\n"
            "  created_at TEXT NOT NULL,\n"
            "  shredded_at TEXT\n"
            ");\n"
            "CREATE TABLE IF NOT EXISTS encrypted_blobs (\n"
            "  tenant_id TEXT NOT NULL,\n"
            "  blob_id TEXT NOT NULL,\n"
            "  aad TEXT NOT NULL,\n"
            "  nonce_b64 TEXT NOT NULL,\n"
            "  ciphertext_b64 TEXT NOT NULL,\n"
            "  tag_b64 TEXT NOT NULL,\n"
            "  created_at TEXT NOT NULL,\n"
            "  PRIMARY KEY (tenant_id, blob_id)\n"
            ");"
        ),
    ),
    Migration(
        version=3,
        name="0003_sqlite_perf_indexes",
        sql=(
            "CREATE INDEX IF NOT EXISTS idx_audit_events_req ON audit_events(tenant_id, request_id);\n"
            "CREATE INDEX IF NOT EXISTS idx_returns_tenant_updated ON tax_returns(tenant_id, deleted_at, updated_at);"
        ),
    ),
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            blk = f.read(65536)
            if not blk:
                break
            h.update(blk)
    return h.hexdigest()


def _open_sqlite(path: Path, *, readonly: bool = False, busy_timeout_ms: int = 5000) -> sqlite3.Connection:
    if readonly:
        uri = path.resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    else:
        conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    return conn


def wal_checkpoint_truncate(db_path: Path, *, require_full: bool = True, busy_timeout_ms: int = 5000) -> dict[str, Any]:
    """Run PRAGMA wal_checkpoint(TRUNCATE) and fail closed if WAL frames remain busy."""
    if not db_path.is_file():
        raise SQLiteOpsError(f"Database not found: {db_path}")
    conn = _open_sqlite(db_path, busy_timeout_ms=busy_timeout_ms)
    try:
        jm = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        busy, log_frames, ckpt_frames = int(row[0]), int(row[1]), int(row[2])
        if require_full and (busy != 0 or ckpt_frames < log_frames):
            raise SQLiteOpsError(
                f"WAL checkpoint incomplete: busy={busy}, log={log_frames}, checkpointed={ckpt_frames}"
            )
        return {
            "journal_mode": jm,
            "busy": busy,
            "log_frames": log_frames,
            "checkpointed_frames": ckpt_frames,
        }
    finally:
        conn.close()


def verify_all_audit_chains(conn: sqlite3.Connection) -> dict[str, int]:
    """Verify SHA-256 hash chain continuity and head anchors across every tenant."""
    has_tenants = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenants'"
    ).fetchone()
    if has_tenants is None:
        return {"tenants_verified": 0, "audit_events_verified": 0}
    has_audit = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_events'"
    ).fetchone()
    if has_audit is None:
        raise SQLiteOpsError("Missing required table: audit_events")

    tenants = conn.execute("SELECT id, audit_seq, audit_head FROM tenants ORDER BY id ASC").fetchall()
    total_events = 0
    for t in tenants:
        tid = str(t["id"])
        expected_seq_max = int(t["audit_seq"])
        expected_head = str(t["audit_head"])
        rows = conn.execute("SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC", (tid,)).fetchall()
        if len(rows) != expected_seq_max:
            raise SQLiteOpsError(
                f"Audit count mismatch for {tid}: rows={len(rows)} vs audit_seq={expected_seq_max}"
            )
        prev_hash = ZERO_HEX64
        for idx, r in enumerate(rows, start=1):
            if int(r["seq"]) != idx:
                raise SQLiteOpsError(f"Audit sequence gap in {tid}: expected {idx}, got {r['seq']}")
            if str(r["prev_hash"]) != prev_hash:
                raise SQLiteOpsError(f"Audit prev_hash mismatch in {tid} at seq {idx}")
            chain_input = (
                f"{r['tenant_id']}|{r['seq']}|{r['ts']}|{r['actor_user_id'] or ''}|{r['actor_role']}|"
                f"{r['action']}|{r['resource_type']}|{r['resource_id'] or ''}|{r['outcome']}|"
                f"{r['request_id']}|{r['detail_json']}|{prev_hash}"
            ).encode("utf-8")
            calc = hashlib.sha256(chain_input).hexdigest()
            if calc != str(r["hash"]):
                raise SQLiteOpsError(f"Audit hash mismatch in {tid} at seq {idx}")
            prev_hash = str(r["hash"])
            total_events += 1
        if prev_hash != expected_head:
            raise SQLiteOpsError(f"Audit head mismatch for {tid}: tail={prev_hash} vs head={expected_head}")
    return {"tenants_verified": len(tenants), "audit_events_verified": total_events}


def verify_backup(db_path: Path, *, expected_sha256: str | None = None) -> dict[str, Any]:
    """Verify SQLite structural integrity, foreign keys, audit chains, and optional file digest."""
    if not db_path.is_file():
        raise SQLiteOpsError(f"SQLite file not found: {db_path}")
    actual_sha = file_sha256(db_path)
    if expected_sha256 is not None and not hmac.compare_digest(actual_sha, expected_sha256.lower()):
        raise SQLiteOpsError("Backup SHA-256 checksum mismatch")
    conn = _open_sqlite(db_path)
    try:
        ic_rows = [str(r[0]) for r in conn.execute("PRAGMA integrity_check").fetchall()]
        if ic_rows != ["ok"]:
            raise SQLiteOpsError(f"PRAGMA integrity_check failed: {ic_rows}")
        fk_rows = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_rows:
            raise SQLiteOpsError(f"PRAGMA foreign_key_check failed: {len(fk_rows)} violation(s)")
        audit_summary = verify_all_audit_chains(conn)
        return {
            "path": str(db_path),
            "sha256": actual_sha,
            "size_bytes": db_path.stat().st_size,
            "integrity_check": "ok",
            "fk_errors": 0,
            **audit_summary,
        }
    except sqlite3.DatabaseError as exc:
        raise SQLiteOpsError(f"SQLite verification error: {exc}") from exc
    finally:
        conn.close()


def online_backup(
    src_db: Path,
    dst_db: Path,
    *,
    overwrite: bool = False,
    checkpoint_src: bool = True,
) -> dict[str, Any]:
    """Perform an online SQLite .backup() to a staged file, verify it, and move atomically."""
    if not src_db.is_file():
        raise SQLiteOpsError(f"Source database not found: {src_db}")
    if dst_db.exists() and not overwrite:
        raise SQLiteOpsError(f"Destination already exists (pass overwrite=True): {dst_db}")
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    stage = dst_db.with_name(f".{dst_db.name}.{secrets.token_hex(6)}.tmp")
    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = _open_sqlite(src_db)
        if checkpoint_src:
            src_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        dst_conn = _open_sqlite(stage)
        src_conn.backup(dst_conn, pages=64)
        dst_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None

        bak_meta = verify_backup(stage)
        os.replace(stage, dst_db)
        bak_meta["path"] = str(dst_db)
        return bak_meta
    except BaseException:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()
        if stage.exists():
            stage.unlink()
        raise


def verified_restore(
    backup_db: Path,
    target_db: Path,
    *,
    expected_sha256: str | None = None,
    create_pre_restore_snapshot: bool = True,
) -> dict[str, Any]:
    """Verify backup integrity BEFORE touching target, restore safely via .backup(), and re-verify."""
    pre_check = verify_backup(backup_db, expected_sha256=expected_sha256)
    target_db.parent.mkdir(parents=True, exist_ok=True)

    snapshot_path: str | None = None
    if create_pre_restore_snapshot and target_db.is_file():
        snap = target_db.with_name(f"{target_db.stem}.pre_restore_{secrets.token_hex(4)}{target_db.suffix}")
        try:
            online_backup(target_db, snap, overwrite=True, checkpoint_src=False)
            snapshot_path = str(snap)
        except SQLiteOpsError:
            snapshot_path = None

    stage = target_db.with_name(f".{target_db.name}.{secrets.token_hex(6)}.restore_tmp")
    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = _open_sqlite(backup_db, readonly=True)
        dst_conn = _open_sqlite(stage)
        src_conn.backup(dst_conn, pages=64)
        dst_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None

        verify_backup(stage, expected_sha256=None)
        for suffix in ("-wal", "-shm"):
            side = Path(str(target_db) + suffix)
            if side.exists():
                side.unlink()
        os.replace(stage, target_db)
        post = verify_backup(target_db)
        return {
            "restored_to": str(target_db),
            "source_sha256": pre_check["sha256"],
            "pre_restore_snapshot": snapshot_path,
            **post,
        }
    except BaseException:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()
        if stage.exists():
            stage.unlink()
        raise


def _validate_migration_list(migrations: Sequence[Migration]) -> None:
    prev = 0
    for m in migrations:
        if m.version <= prev:
            raise MigrationError(f"Migration versions must strictly increase: {m.version} after {prev}")
        if not m.name or not m.sql.strip():
            raise MigrationError(f"Empty migration name/sql at version {m.version}")
        prev = m.version


def check_migration_integrity(
    conn: sqlite3.Connection,
    migrations: Sequence[Migration] = DEFAULT_MIGRATIONS,
) -> list[dict[str, Any]]:
    """Verify all previously applied migrations exist in code with identical SHA-256 checksums."""
    _validate_migration_list(migrations)
    has_tbl = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    ).fetchone()
    if has_tbl is None:
        return []
    rows = conn.execute("SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version ASC").fetchall()
    by_ver = {m.version: m for m in migrations}
    out: list[dict[str, Any]] = []
    for r in rows:
        ver = int(r["version"])
        expected = by_ver.get(ver)
        if expected is None:
            raise MigrationError(f"Applied migration version {ver} missing from migration set")
        if str(r["name"]) != expected.name:
            raise MigrationError(f"Applied migration v{ver} name mismatch: {r['name']} vs {expected.name}")
        if not hmac.compare_digest(str(r["checksum"]), expected.checksum):
            raise MigrationError(f"Applied migration v{ver} checksum modified cleanly refused")
        out.append({"version": ver, "name": str(r["name"]), "checksum": str(r["checksum"]), "applied_at": str(r["applied_at"])})
    return out


def _split_sql_statements(sql: str) -> list[str]:
    stmts: list[str] = []
    buf = ""
    for line in sql.splitlines(keepends=True):
        buf += line
        if buf.strip() and sqlite3.complete_statement(buf):
            stmts.append(buf.strip().rstrip(";"))
            buf = ""
    if buf.strip():
        stmts.append(buf.strip().rstrip(";"))
    return [s for s in stmts if s]


def apply_migrations(
    conn: sqlite3.Connection,
    migrations: Sequence[Migration] = DEFAULT_MIGRATIONS,
) -> dict[str, Any]:
    """Apply pending forward-only checksummed SQL migrations inside transactions."""
    applied = check_migration_integrity(conn, migrations)
    applied_vers = {item["version"] for item in applied}
    max_applied = max(applied_vers) if applied_vers else 0

    for m in migrations:
        if m.version not in applied_vers and m.version <= max_applied:
            raise MigrationError(f"Forward-only violation: cannot backfill migration v{m.version} <= max applied v{max_applied}")

    newly_applied: list[int] = []
    for m in migrations:
        if m.version in applied_vers:
            continue
        ts = _utc_now_iso()
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _split_sql_statements(SCHEMA_MIGRATIONS_DDL):
                conn.execute(stmt)
            for stmt in _split_sql_statements(m.sql):
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, checksum, applied_at) VALUES (?, ?, ?, ?)",
                (m.version, m.name, m.checksum, ts),
            )
            conn.execute("COMMIT")
            newly_applied.append(m.version)
            max_applied = m.version
        except Exception as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise MigrationError(f"Migration v{m.version} ({m.name}) failed: {exc}") from exc

    return {
        "previously_applied": [m["version"] for m in applied],
        "newly_applied": newly_applied,
        "head_version": max_applied,
    }


def migrate_db(db_path: Path, migrations: Sequence[Migration] = DEFAULT_MIGRATIONS) -> dict[str, Any]:
    """Run forward-only checksummed migrations on a SQLite file path."""
    if not db_path.is_file():
        raise SQLiteOpsError(f"Database not found: {db_path}")
    conn = _open_sqlite(db_path)
    try:
        return apply_migrations(conn, migrations)
    finally:
        conn.close()


# -------------------- per-tenant encrypted blobs & crypto-shredding --------------------
def _derive_keys(dek: bytes, nonce: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(dek, b"TAXDESK-ENC|" + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(dek, b"TAXDESK-MAC|" + nonce, hashlib.sha256).digest()
    return enc_key, mac_key


def _ctr_xor(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    blocks = (len(data) + 31) // 32
    for idx in range(blocks):
        pad = hashlib.sha256(enc_key + nonce + idx.to_bytes(4, "big")).digest()
        start = idx * 32
        end = min(start + 32, len(data))
        for j in range(end - start):
            out[start + j] = data[start + j] ^ pad[j]
    return bytes(out)


def _etm_tag(mac_key: bytes, aad: bytes, nonce: bytes, ciphertext: bytes) -> bytes:
    msg = b"ETM-SHA256|" + len(aad).to_bytes(4, "big") + aad + nonce + ciphertext
    return hmac.new(mac_key, msg, hashlib.sha256).digest()


def _ensure_crypto_tables(conn: sqlite3.Connection) -> None:
    has_blobs = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='encrypted_blobs'"
    ).fetchone()
    has_keys = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenant_keys'"
    ).fetchone()
    if has_blobs is None or has_keys is None:
        apply_migrations(conn, DEFAULT_MIGRATIONS)


def _get_or_create_tenant_dek(conn: sqlite3.Connection, tenant_id: str) -> bytes:
    row = conn.execute("SELECT key_b64, state FROM tenant_keys WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if row is not None:
        if str(row["state"]) != "ACTIVE":
            raise CryptoShreddedError(f"Tenant key already shredded for {tenant_id}")
        return base64.b64decode(str(row["key_b64"]).encode("ascii"))
    dek = secrets.token_bytes(32)
    b64 = base64.b64encode(dek).decode("ascii")
    conn.execute(
        "INSERT INTO tenant_keys (tenant_id, key_b64, state, created_at, shredded_at) VALUES (?, ?, 'ACTIVE', ?, NULL)",
        (tenant_id, b64, _utc_now_iso()),
    )
    return dek


def put_encrypted_blob(conn: sqlite3.Connection, *, tenant_id: str, blob_id: str, plaintext: bytes) -> dict[str, Any]:
    """Encrypt and authenticate a binary payload under tenant_id's per-tenant DEK."""
    _ensure_crypto_tables(conn)
    aad_str = f"{tenant_id}|{blob_id}"
    aad = aad_str.encode("utf-8")
    nonce = secrets.token_bytes(16)
    conn.execute("BEGIN IMMEDIATE")
    try:
        dek = _get_or_create_tenant_dek(conn, tenant_id)
        enc_key, mac_key = _derive_keys(dek, nonce)
        ct = _ctr_xor(enc_key, nonce, plaintext)
        tag = _etm_tag(mac_key, aad, nonce, ct)
        ts = _utc_now_iso()
        conn.execute(
            """INSERT OR REPLACE INTO encrypted_blobs
               (tenant_id, blob_id, aad, nonce_b64, ciphertext_b64, tag_b64, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                tenant_id,
                blob_id,
                aad_str,
                base64.b64encode(nonce).decode("ascii"),
                base64.b64encode(ct).decode("ascii"),
                base64.b64encode(tag).decode("ascii"),
                ts,
            ),
        )
        conn.execute("COMMIT")
        return {"tenant_id": tenant_id, "blob_id": blob_id, "size_ciphertext": len(ct), "created_at": ts}
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def get_encrypted_blob(conn: sqlite3.Connection, *, tenant_id: str, blob_id: str) -> bytes:
    """Authenticate AAD/tag and decrypt a per-tenant blob, failing cleanly if shredded or tampered."""
    row = conn.execute(
        "SELECT aad, nonce_b64, ciphertext_b64, tag_b64 FROM encrypted_blobs WHERE tenant_id = ? AND blob_id = ?",
        (tenant_id, blob_id),
    ).fetchone()
    if row is None:
        raise SQLiteOpsError(f"Encrypted blob not found: {tenant_id}/{blob_id}")
    krow = conn.execute("SELECT key_b64, state FROM tenant_keys WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if krow is None or str(krow["state"]) != "ACTIVE":
        raise CryptoShreddedError(f"Tenant DEK destroyed/shredded for {tenant_id}")
    dek = base64.b64decode(str(krow["key_b64"]).encode("ascii"))
    if len(dek) != 32:
        raise CryptoShreddedError(f"Invalid or wiped tenant DEK for {tenant_id}")

    expected_aad = f"{tenant_id}|{blob_id}"
    if str(row["aad"]) != expected_aad:
        raise SQLiteOpsError("Blob AAD tenant binding mismatch")

    nonce = base64.b64decode(str(row["nonce_b64"]).encode("ascii"))
    ct = base64.b64decode(str(row["ciphertext_b64"]).encode("ascii"))
    tag = base64.b64decode(str(row["tag_b64"]).encode("ascii"))
    enc_key, mac_key = _derive_keys(dek, nonce)
    calc_tag = _etm_tag(mac_key, expected_aad.encode("utf-8"), nonce, ct)
    if not hmac.compare_digest(calc_tag, tag):
        raise SQLiteOpsError("Encrypted blob MAC authentication failed (tampered)")
    return _ctr_xor(enc_key, nonce, ct)


def shred_tenant_keys(
    db_path: Path,
    *,
    tenant_id: str,
    vacuum: bool = True,
    erase_tenant_profile: bool = True,
) -> dict[str, Any]:
    """Cryptographically shred a tenant DEK, flush WAL & VACUUM so raw disk bytes carry zero key/plaintext."""
    if not db_path.is_file():
        raise SQLiteOpsError(f"Database not found: {db_path}")
    conn = _open_sqlite(db_path)
    ts = _utc_now_iso()
    try:
        _ensure_crypto_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            krow = conn.execute("SELECT key_b64, state FROM tenant_keys WHERE tenant_id = ?", (tenant_id,)).fetchone()
            had_active_key = krow is not None and str(krow["state"]) == "ACTIVE"
            shred_sentinel = "SHREDDED_" + ("0" * 35)
            if krow is None:
                conn.execute(
                    "INSERT INTO tenant_keys (tenant_id, key_b64, state, created_at, shredded_at) VALUES (?, ?, 'SHREDDED', ?, ?)",
                    (tenant_id, shred_sentinel, ts, ts),
                )
            else:
                conn.execute(
                    "UPDATE tenant_keys SET key_b64 = ?, state = 'SHREDDED', shredded_at = ? WHERE tenant_id = ?",
                    (shred_sentinel, ts, tenant_id),
                )
            if erase_tenant_profile:
                t_exists = conn.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
                if t_exists is not None:
                    conn.execute(
                        "UPDATE tenants SET status = 'ERASED', display_name = NULL, updated_at = ? WHERE id = ?",
                        (ts, tenant_id),
                    )
                    conn.execute(
                        "UPDATE data_requests SET state = 'DONE', done_at = ? WHERE tenant_id = ? AND kind = 'ERASURE' AND state IN ('REQUESTED','COOLING_OFF','RUNNING')",
                        (ts, tenant_id),
                    )
            blob_cnt = int(conn.execute("SELECT COUNT(*) FROM encrypted_blobs WHERE tenant_id = ?", (tenant_id,)).fetchone()[0])
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise

        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        if vacuum:
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {
            "tenant_id": tenant_id,
            "had_active_key": had_active_key,
            "blobs_unrecoverable": blob_cnt,
            "shredded_at": ts,
            "vacuumed": vacuum,
        }
    finally:
        conn.close()


def prune_expired_auth_rows(db_path: Path, *, now_ms: int | None = None) -> dict[str, int]:
    """Delete expired idempotency keys and expired/revoked sessions safely inside BEGIN IMMEDIATE."""
    if not db_path.is_file():
        raise SQLiteOpsError(f"Database not found: {db_path}")
    import time as _time
    ts_ms = int(_time.time() * 1000) if now_ms is None else int(now_ms)
    conn = _open_sqlite(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            idem_del = 0
            sess_del = 0
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='idempotency_keys'").fetchone():
                idem_del = max(0, int(conn.execute("DELETE FROM idempotency_keys WHERE expires_ms <= ?", (ts_ms,)).rowcount or 0))
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'").fetchone():
                sess_del = max(0, int(conn.execute("DELETE FROM sessions WHERE revoked_ms IS NOT NULL OR absolute_expires_ms <= ?", (ts_ms,)).rowcount or 0))
            conn.execute("COMMIT")
            return {"idempotency_deleted": idem_del, "sessions_deleted": sess_del, "now_ms": ts_ms}
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
