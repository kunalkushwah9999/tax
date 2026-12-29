"""AutoCA v4 SQLite WAL online backup, integrity/audit-chain verify & atomic restore CLI."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
from typing import Any

ZERO_HEX64 = "0" * 64


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            blk = f.read(65536)
            if not blk:
                break
            h.update(blk)
    return h.hexdigest()


def verify_sqlite_and_audit(db_path: Path) -> dict[str, Any]:
    if not db_path.is_file():
        raise RuntimeError(f"DB file missing: {db_path}")
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        ic = [str(r[0]) for r in conn.execute("PRAGMA integrity_check").fetchall()]
        if ic != ["ok"]:
            raise RuntimeError(f"integrity_check failed: {ic}")
        fks = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fks:
            raise RuntimeError(f"foreign_key_check failed: {len(fks)} error(s)")
        tenants = conn.execute("SELECT id, audit_seq, audit_head FROM tenants ORDER BY id").fetchall()
        total_ev = 0
        for t in tenants:
            tid = str(t["id"])
            rows = conn.execute("SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC", (tid,)).fetchall()
            if len(rows) != int(t["audit_seq"]):
                raise RuntimeError(f"audit count mismatch for {tid}")
            prev = ZERO_HEX64
            for i, r in enumerate(rows, start=1):
                if int(r["seq"]) != i or str(r["prev_hash"]) != prev:
                    raise RuntimeError(f"audit chain break in {tid} at {i}")
                raw = f"{r['tenant_id']}|{r['seq']}|{r['ts']}|{r['actor_user_id'] or ''}|{r['action']}|{r['resource_id'] or ''}|{r['detail']}|{prev}".encode("utf-8")
                if hashlib.sha256(raw).hexdigest() != str(r["hash"]):
                    raise RuntimeError(f"audit hash mismatch in {tid} at {i}")
                prev = str(r["hash"])
                total_ev += 1
            if prev != str(t["audit_head"]):
                raise RuntimeError(f"audit head mismatch for {tid}")
        return {
            "ok": True,
            "path": str(db_path),
            "sha256": _file_sha256(db_path),
            "size_bytes": db_path.stat().st_size,
            "tenants_verified": len(tenants),
            "audit_events_verified": total_ev,
        }
    finally:
        conn.close()


def online_backup(src_db: Path, dst_db: Path, *, overwrite: bool = False) -> dict[str, Any]:
    if not src_db.is_file():
        raise RuntimeError(f"Source DB missing: {src_db}")
    if dst_db.exists() and not overwrite:
        raise RuntimeError(f"Destination exists: {dst_db}")
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    stage = dst_db.with_name(f".{dst_db.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(str(stage), os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o600)
    os.close(fd)
    sconn = sqlite3.connect(str(src_db), isolation_level=None)
    dconn = sqlite3.connect(str(stage), isolation_level=None)
    try:
        sconn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        sconn.backup(dconn, pages=64)
        dconn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        dconn.close()
        sconn.close()
    try:
        meta = verify_sqlite_and_audit(stage)
        os.replace(stage, dst_db)
        meta["path"] = str(dst_db)
        return meta
    except BaseException:
        if stage.exists():
            stage.unlink()
        raise


def verified_restore(backup_db: Path, target_db: Path, *, expected_sha256: str | None = None) -> dict[str, Any]:
    meta = verify_sqlite_and_audit(backup_db)
    if expected_sha256 and not hmac.compare_digest(meta["sha256"], expected_sha256.lower()):
        raise RuntimeError("Backup SHA-256 mismatch")
    for suf in ("-wal", "-shm"):
        sidecar = Path(f"{target_db}{suf}")
        if sidecar.exists() and sidecar.stat().st_size > 0:
            raise RuntimeError(f"Refusing restore while active WAL/SHM sidecar exists: {sidecar}")
    target_db.parent.mkdir(parents=True, exist_ok=True)
    stage = target_db.with_name(f".{target_db.name}.{secrets.token_hex(4)}.restore")
    fd = os.open(str(stage), os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o600)
    os.close(fd)
    sconn = sqlite3.connect(str(backup_db), isolation_level=None)
    dconn = sqlite3.connect(str(stage), isolation_level=None)
    try:
        sconn.backup(dconn, pages=64)
    finally:
        dconn.close()
        sconn.close()
    try:
        rmeta = verify_sqlite_and_audit(stage)
        os.replace(stage, target_db)
        rmeta["path"] = str(target_db)
        return rmeta
    except BaseException:
        if stage.exists():
            stage.unlink()
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AutoCA SQLite backup/verify/restore tool")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_bak = sub.add_parser("backup")
    p_bak.add_argument("src")
    p_bak.add_argument("dst")
    p_bak.add_argument("--overwrite", action="store_true")
    p_ver = sub.add_parser("verify")
    p_ver.add_argument("path")
    p_res = sub.add_parser("restore")
    p_res.add_argument("backup")
    p_res.add_argument("target")
    p_res.add_argument("--sha256", default=None)
    args = ap.parse_args(argv)
    if args.cmd == "backup":
        print(json.dumps(online_backup(Path(args.src), Path(args.dst), overwrite=args.overwrite), indent=2))
    elif args.cmd == "verify":
        print(json.dumps(verify_sqlite_and_audit(Path(args.path)), indent=2))
    elif args.cmd == "restore":
        print(json.dumps(verified_restore(Path(args.backup), Path(args.target), expected_sha256=args.sha256), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
