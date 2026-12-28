"""Smoke & headless Chromium DOM check for CA triage-batch + all 5 Phase 29 API tool UIs."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402

CHROME = shutil.which("chromium") or shutil.which("google-chrome")


@unittest.skipIf(CHROME is None, "chromium/google-chrome unavailable")
class TestTriageBatchAndPhase29Ui(unittest.TestCase):
    def test_all_six_tool_panels_rendered_without_pii(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", secure_cookies=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            res = subprocess.run(
                [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--virtual-time-budget=2500", "--window-size=1280,900", "--dump-dom", f"http://127.0.0.1:{port}/"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            dom = res.stdout
            for el_id in (
                "triage-batch-panel",
                "triage-batch-input",
                "btn-load-triage-demo",
                "btn-run-triage-batch",
                "btn-clear-triage-batch",
                "triage-batch-result",
                "btn-run-corp-act",
                "btn-run-rsu-ttbr",
                "btn-run-gstr9",
                "btn-run-einvoice",
                "btn-run-fvu",
                "dukaan-gst-card",
                "deep-check-btn",
            ):
                self.assertIn(el_id, dom, f"Missing UI element: {el_id}")
            for leaked in ("ABCDE1234F", "founder@example.invalid"):
                self.assertNotIn(leaked, dom)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.store.close()
            srv.registry.close()


if __name__ == "__main__":
    unittest.main()
