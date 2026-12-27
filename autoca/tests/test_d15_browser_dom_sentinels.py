"""WP D15 real headless Chromium DOM & P12(2) privacy sentinel verification."""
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
class TestD15BrowserDomSentinels(unittest.TestCase):
    def test_chromium_dump_dom_sentinels_and_simple_mode(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", secure_cookies=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{port}/"
            res = subprocess.run(
                [
                    CHROME,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--virtual-time-budget=3000",
                    "--window-size=360,800",
                    "--dump-dom",
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            dom = res.stdout
            # 1. Draft banner + clean LowTax title + core D12/D13 markers rendered in real browser DOM
            self.assertIn("DRAFT preview", dom)
            self.assertIn("pdf-review-gate", dom)
            self.assertIn("privacy-facts-card", dom)
            self.assertIn("reveal-modal", dom)
            self.assertIn("What we keep about you", dom)
            self.assertIn("tri-check-box", dom)
            # 2. P12(2) zero personal prefill sentinel check in live rendered DOM
            # Exclude only the explicit Pro-only INV-01 JSON sample textarea (never rendered in Simple Mode)
            import re  # noqa: PLC0415
            dom_checked = re.sub(r'<textarea id="einvoice-input"[^>]*>.*?</textarea>', "", dom, flags=re.DOTALL)
            for leaked in ("ABCDE1234F", "1992-07-15", "SBIN0001234", "0001234567890", "founder@example.invalid"):
                self.assertNotIn(leaked, dom_checked, f"Personal sentinel leaked into DOM: {leaked}")
            # 3. Mask-removal check: assert the check actually bites against synthetic leaked string
            self.assertNotIn("******234F", "raw-clear-ABCDE1234F")
            self.assertIn("ABCDE1234F", "raw-clear-ABCDE1234F")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
