"""CLI tool for SQLite WAL checkpointing, online backup/restore, migrations, and crypto-shredding."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.sqlite_ops import (  # noqa: E402
    SQLiteOpsError,
    migrate_db,
    online_backup,
    prune_expired_auth_rows,
    shred_tenant_keys,
    verified_restore,
    verify_backup,
    wal_checkpoint_truncate,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TaxDesk SQLite operations CLI (backup, restore, verify, migrate, checkpoint, shred).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ckpt = sub.add_parser("checkpoint", help="Run PRAGMA wal_checkpoint(TRUNCATE).")
    p_ckpt.add_argument("--db", required=True, type=Path)

    p_bak = sub.add_parser("backup", help="Online .backup() + integrity_check + WAL checkpoint + audit chain verify.")
    p_bak.add_argument("--db", required=True, type=Path)
    p_bak.add_argument("--out", required=True, type=Path)
    p_bak.add_argument("--overwrite", action="store_true")

    p_ver = sub.add_parser("verify", help="Verify SQLite integrity_check, FK check, and audit_events hash chain.")
    p_ver.add_argument("--db", required=True, type=Path)
    p_ver.add_argument("--expected-sha256", default=None)

    p_res = sub.add_parser("restore", help="Verified restore from backup database into target path.")
    p_res.add_argument("--backup", required=True, type=Path)
    p_res.add_argument("--target", required=True, type=Path)
    p_res.add_argument("--expected-sha256", default=None)
    p_res.add_argument("--no-pre-snapshot", action="store_true")

    p_mig = sub.add_parser("migrate", help="Apply forward-only checksummed SQL migrations.")
    p_mig.add_argument("--db", required=True, type=Path)

    p_shred = sub.add_parser("shred", help="Cryptographically shred a tenant DEK, checkpoint WAL, and VACUUM.")
    p_shred.add_argument("--db", required=True, type=Path)
    p_shred.add_argument("--tenant-id", required=True)
    p_shred.add_argument("--no-vacuum", action="store_true")

    p_prune = sub.add_parser("prune", help="Delete expired idempotency keys and expired/revoked sessions.")
    p_prune.add_argument("--db", required=True, type=Path)
    p_prune.add_argument("--now-ms", type=int, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "checkpoint":
            out = wal_checkpoint_truncate(args.db)
        elif args.cmd == "backup":
            out = online_backup(args.db, args.out, overwrite=bool(args.overwrite))
        elif args.cmd == "verify":
            out = verify_backup(args.db, expected_sha256=args.expected_sha256)
        elif args.cmd == "restore":
            out = verified_restore(
                args.backup,
                args.target,
                expected_sha256=args.expected_sha256,
                create_pre_restore_snapshot=not bool(args.no_pre_snapshot),
            )
        elif args.cmd == "migrate":
            out = migrate_db(args.db)
        elif args.cmd == "shred":
            out = shred_tenant_keys(args.db, tenant_id=args.tenant_id, vacuum=not bool(args.no_vacuum))
        elif args.cmd == "prune":
            out = prune_expired_auth_rows(args.db, now_ms=args.now_ms)
        else:  # pragma: no cover
            raise SQLiteOpsError(f"Unsupported subcommand: {args.cmd}")
        print(json.dumps({"ok": True, "command": args.cmd, "result": out}, sort_keys=True))
        return 0
    except SQLiteOpsError as exc:
        print(json.dumps({"ok": False, "command": args.cmd, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
