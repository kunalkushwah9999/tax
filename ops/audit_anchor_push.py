"""Portable Python audit hash-chain anchor collector (WP C05).

Reads tenant audit_head from SQLite read-only, verifies the chain locally,
and appends only {ts_utc, tenant_id, audit_seq, audit_head, chain_valid}
to an append-only JSONL file (never copies personal data or event details).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

OPS_DIR = Path(__file__).resolve().parent
REPO_ROOT = OPS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from integration.platform.sqlite_ops import SQLiteOpsError, verify_all_audit_chains  # noqa: E402


def collect_anchors(db_path: Path, anchor_log: Path) -> dict:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        try:
            verify_all_audit_chains(conn)
            all_ok = True
            err_msg = None
        except SQLiteOpsError as exc:
            all_ok = False
            err_msg = str(exc)
        tenants = conn.execute("SELECT id, audit_seq, audit_head FROM tenants ORDER BY id").fetchall()
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        anchor_log.parent.mkdir(parents=True, exist_ok=True)
        entries = []
        with anchor_log.open("a", encoding="utf-8") as fh:
            for t in tenants:
                rec = {
                    "ts_utc": ts,
                    "tenant_id": str(t["id"]),
                    "audit_seq": int(t["audit_seq"]),
                    "audit_head": str(t["audit_head"]),
                    "chain_valid": all_ok,
                }
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
                entries.append(rec)
        return {"ok": all_ok, "error": err_msg, "tenants": len(entries), "anchor_log": str(anchor_log), "entries": entries}
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Append off-box audit hash-chain anchors (WP C05).")
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    out = collect_anchors(args.db, args.out)
    print(json.dumps(out, sort_keys=True))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
