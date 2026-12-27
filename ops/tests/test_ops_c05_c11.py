"""Tests for C05 (audit anchor + restore drill) and C11 (atomic deploy + rollback + systemd/nginx check)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

OPS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = OPS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.store import TaxDeskStore  # noqa: E402
from ops.audit_anchor_push import collect_anchors  # noqa: E402
from ops.backup_restore_drill import run_drill  # noqa: E402
from ops.deploy import DeployError, deploy_release, verify_seal  # noqa: E402


class OpsC05C11Tests(unittest.TestCase):
    def _make_seeded_db(self, db_path: Path) -> str:
        store = TaxDeskStore(str(db_path), pbkdf2_iterations=500)
        try:
            reg = store.register(
                email="drill@example.invalid",
                password="SyntheticPass#12345",
                display_name="Drill User",
                accepts_notice_version="1.0",
                request_id="req_drill_0001",
                ip="127.0.0.1",
            )
            return reg["tenant"]["id"]
        finally:
            store.close()

    def test_audit_anchor_ok_and_detects_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "a.sqlite"
            log = Path(td) / "anchors.jsonl"
            tid = self._make_seeded_db(db)
            rep = collect_anchors(db, log)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["tenants"], 1)
            line = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
            self.assertNotIn("drill@example.invalid", json.dumps(line))
            self.assertTrue(line["chain_valid"])

            # Tamper audit row and confirm anchor collector catches it.
            conn = sqlite3.connect(str(db))
            conn.execute("UPDATE audit_events SET action='TAMPERED' WHERE tenant_id=? AND seq=1", (tid,))
            conn.commit()
            conn.close()
            rep2 = collect_anchors(db, log)
            self.assertFalse(rep2["ok"])

    def test_backup_restore_drill_passes_and_labels_not_representative(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "src.sqlite"
            bdir = Path(td) / "bak"
            rpt = Path(td) / "drill.json"
            self._make_seeded_db(db)
            rep = run_drill(db, bdir, rpt)
            self.assertEqual(rep["status"], "PASS")
            self.assertEqual(rep["benchmark_label"], "NOT_REPRESENTATIVE")
            self.assertTrue(rep["integrity_ok"])
            self.assertTrue(rep["audit_chain_ok"])
            self.assertTrue(rpt.exists())

            # Negative path: fk_errors > 0 must mark drill FAIL.
            from unittest import mock

            with mock.patch("ops.backup_restore_drill.verify_backup", return_value={"integrity_check": "ok", "fk_errors": 1, "tenants_verified": 1, "audit_events_verified": 1}):
                bad_rep = run_drill(db, bdir, None)
            self.assertEqual(bad_rep["status"], "FAIL")

    def test_deploy_dry_run_switch_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "opt_taxdesk"
            d = deploy_release(REPO_ROOT, target, "r1", dry_run=True)
            self.assertEqual(d["status"], "DRY_RUN_OK")
            self.assertFalse((target / "current").exists())

            r1 = deploy_release(REPO_ROOT, target, "r1", dry_run=False)
            self.assertEqual(r1["status"], "DEPLOYED_OK")
            self.assertEqual((target / "current").resolve().name, "r1")

            r2 = deploy_release(REPO_ROOT, target, "r2", dry_run=False, simulate_smoke_fail=True)
            self.assertEqual(r2["status"], "ROLLED_BACK")
            self.assertTrue(r2["rolled_back"])
            self.assertEqual((target / "current").resolve().name, "r1")

            with self.assertRaises(DeployError):
                verify_seal(REPO_ROOT, expected="0" * 40)

    def test_systemd_verify_if_installed(self) -> None:
        sa = shutil.which("systemd-analyze")
        if not sa:
            self.skipTest("systemd-analyze not installed")
        for fn in ("taxdesk-api.service", "taxdesk-engine.service"):
            res = subprocess.run([sa, "verify", str(OPS_DIR / "systemd" / fn)], capture_output=True, text=True)
            # Filter warnings about missing /opt/taxdesk or user taxdesk on dev box.
            fatal = [ln for ln in (res.stderr + res.stdout).splitlines() if "Unknown" in ln or "Failed to parse" in ln or "Invalid" in ln]
            self.assertEqual(fatal, [], msg=f"{fn}: {fatal}")


if __name__ == "__main__":
    unittest.main()
