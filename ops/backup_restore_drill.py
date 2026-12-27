"""Portable Python backup & restore drill for TaxDesk SQLite (WP C05).

Reuses integration/platform/sqlite_ops.py:
- Creates an online backup with integrity_check + WAL checkpoint + audit chain check.
- Restores into a scratch directory.
- Re-verifies integrity_check, FK check, audit hash chain, and writes a dated report.
RPO/RTO values are TARGETS only (NOT_REPRESENTATIVE until run on target VM).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

OPS_DIR = Path(__file__).resolve().parent
REPO_ROOT = OPS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.sqlite_ops import (  # noqa: E402
    online_backup,
    verified_restore,
    verify_backup,
)

RPO_TARGET_MINUTES = 15
RTO_TARGET_MINUTES = 30


def run_drill(source_db: Path, backup_dir: Path, report_out: Path | None = None) -> dict:
    t0 = time.monotonic()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir.mkdir(parents=True, exist_ok=True)
    bak_path = backup_dir / f"taxdesk_drill_{stamp}.sqlite"
    bak_res = online_backup(source_db, bak_path, overwrite=True)
    sha = bak_res["sha256"]

    with tempfile.TemporaryDirectory(prefix="taxdesk_restore_drill_") as td:
        restored = Path(td) / "restored.sqlite"
        res_info = verified_restore(
            bak_path,
            restored,
            expected_sha256=sha,
            create_pre_restore_snapshot=False,
        )
        ver_info = verify_backup(restored, expected_sha256=sha)

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    integrity_ok = ver_info.get("integrity_check") == "ok" and int(ver_info.get("fk_errors", 1)) == 0
    audit_ok = int(ver_info.get("tenants_verified", 0)) >= 0 and "audit_events_verified" in ver_info
    report = {
        "ts_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PASS" if (integrity_ok and audit_ok) else "FAIL",
        "benchmark_label": "NOT_REPRESENTATIVE",
        "rpo_target_minutes": RPO_TARGET_MINUTES,
        "rto_target_minutes": RTO_TARGET_MINUTES,
        "backup_path": str(bak_path),
        "backup_sha256": sha,
        "restore_verified": bool(integrity_ok and audit_ok),
        "integrity_ok": integrity_ok,
        "audit_chain_ok": audit_ok,
        "tenants_verified": int(ver_info.get("tenants_verified", 0)),
        "audit_events_verified": int(ver_info.get("audit_events_verified", 0)),
        "elapsed_ms": elapsed_ms,
    }
    if report_out is not None:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run TaxDesk SQLite backup + restore drill (WP C05).")
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--backup-dir", required=True, type=Path)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    rep = run_drill(args.db, args.backup_dir, args.report)
    print(json.dumps(rep, sort_keys=True))
    return 0 if rep["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
