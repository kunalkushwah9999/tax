"""Static hygiene tests for docs/privacy/ and ops/, plus live loopback loadtest smoke test."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import threading
import unittest

OPS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = OPS_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.server import create_server  # noqa: E402
from ops.loadtest.load_runner import run_loadtest  # noqa: E402


class OpsAndPrivacyTests(unittest.TestCase):
    """Validate ops/ UNTESTED_ON_TARGET markers, Nginx/systemd hardening, privacy DPDP drafts, and loadtest."""

    def test_privacy_docs_carry_draft_review_marker_and_dual_retention_params(self) -> None:
        priv = REPO_ROOT / "docs" / "privacy"
        for md in sorted(priv.glob("*.md")):
            txt = md.read_text(encoding="utf-8")
            self.assertIn("DRAFT - needs lawyer review", txt, msg=md.name)
        rp = json.loads((priv / "retention_params.json").read_text(encoding="utf-8"), parse_float=Decimal)
        cwp = rp["parameters"]["retention.client_working_papers_years"]
        self.assertEqual((cwp["value"], cwp["alternative_value"]), (8, 10))

    def test_ops_templates_hardened_and_marked_untested_on_target(self) -> None:
        for rel in (
            "README.md",
            "oracle_vm_checklist.md",
            "nginx_taxdesk.conf.template",
            "systemd/taxdesk-api.service",
            "systemd/taxdesk-engine.service",
            "backup_restore_drill.sh",
            "audit_anchor_push.sh",
            "logrotate_taxdesk.conf",
            "ROLLBACK.md",
        ):
            txt = (OPS_DIR / rel).read_text(encoding="utf-8")
            self.assertIn("UNTESTED_ON_TARGET", txt, msg=rel)

        ngx = (OPS_DIR / "nginx_taxdesk.conf.template").read_text(encoding="utf-8")
        self.assertIn("location = /ready", ngx)
        self.assertIn("deny all;", ngx)
        self.assertIn("limit_req_zone", ngx)
        self.assertNotIn("Access-Control-Allow-Origin", ngx)

        svc = (OPS_DIR / "systemd" / "taxdesk-api.service").read_text(encoding="utf-8")
        self.assertIn("User=taxdesk", svc)
        self.assertIn("NoNewPrivileges=yes", svc)
        self.assertIn("ProtectSystem=strict", svc)

    def test_loadtest_runner_smoke_on_loopback_server(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=500)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            rep = run_loadtest(f"http://127.0.0.1:{port}", concurrency=2, iterations_per_worker=1)
            self.assertEqual(rep["status"], "NOT_REPRESENTATIVE")
            self.assertEqual(rep["error_count"], 0, msg=f"Loadtest errors: {rep['errors']}")
            self.assertEqual(rep["scenarios"]["anonymous_compute"]["count"], 2)
            self.assertEqual(rep["scenarios"]["return_compute"]["count"], 2)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
