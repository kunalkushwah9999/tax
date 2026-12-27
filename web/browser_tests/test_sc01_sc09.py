"""WP D02 real headless Chromium browser test for web/ shell (SC01..SC09 smoke)."""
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

from integration.platform.server import create_server  # noqa: E402

CHROME = shutil.which("chromium") or shutil.which("google-chrome")


@unittest.skipIf(CHROME is None, "chromium/google-chrome unavailable")
class TestWebBrowserScenarios(unittest.TestCase):
    def test_web_shell_renders_clean_zero_pii_and_draft_banner(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=500)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            res = subprocess.run(
                [
                    CHROME,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--virtual-time-budget=2500",
                    "--window-size=360,800",
                    "--dump-dom",
                    f"http://127.0.0.1:{port}/",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            dom = res.stdout
            self.assertIn("DRAFT", dom.upper())
            for sentinel in ("ABCDE1234F", "AAAAA0000A", "founder@example.invalid"):
                self.assertNotIn(sentinel, dom, f"Sentinel leaked into web/ DOM: {sentinel}")
            # Verify no third-party script src exists.
            self.assertNotIn("https://", dom.split("</head>")[0].lower())
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
