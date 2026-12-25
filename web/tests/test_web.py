"""Static rule, fixture, HTTP-serving, and optional Node logic tests for web/."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = WEB_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

def load_checker(web_root: Path):
    checker_path = Path(web_root) / "tools" / "check_web.py"
    spec = importlib.util.spec_from_file_location(f"taxdesk_web_checker_{id(web_root)}", checker_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


def validate_web_static(web_root: Path = WEB_DIR) -> list[str]:
    """Run static checks plus injected rule fixtures so checker weakening is caught."""
    root = Path(web_root)
    checker = load_checker(root)
    issues = list(checker.run_checks(root))
    issues.extend(checker.run_rule_fixture_checks(root))
    return sorted(set(issues))


class WebStaticRuleTests(unittest.TestCase):
    """Verify web/ static CSP, hygiene, accessibility, money, i18n and privacy rules."""

    def test_web_static_checks_clean(self) -> None:
        issues = validate_web_static(WEB_DIR)
        self.assertEqual(issues, [], msg=f"web static issues: {issues}")


class WebHttpServingTests(unittest.TestCase):
    """Verify same-origin HTTP asset serving and traversal defence for web/."""

    def test_same_origin_http_serving_csp_and_traversal_defense(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        pool = EngineWorkerPool(REPO_ROOT, size=1)
        app = TaxDeskApp(st, pool, web_dir=WEB_DIR)
        try:
            for path, ctype_pfx in (
                ("/", "text/html"),
                ("/styles/main.css", "text/css"),
                ("/src/main.js", "text/javascript"),
                ("/src/importer.js", "text/javascript"),
                ("/src/format.js", "text/javascript"),
                ("/messages/en.json", "application/json"),
                ("/messages/hi.json", "application/json"),
                ("/favicon.ico", "image/svg+xml"),
            ):
                r = app.handle("GET", path, {}, b"")
                self.assertEqual(r.status, 200, msg=path)
                self.assertTrue(r.headers["Content-Type"].startswith(ctype_pfx), msg=path)
                self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
                self.assertIsNone(r.headers.get("Access-Control-Allow-Origin"))
                if path != "/favicon.ico":
                    self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])

            r_trav = app.handle("GET", "/../integration/platform/server.py", {}, b"")
            self.assertEqual(r_trav.status, 404)
            r_post = app.handle("POST", "/index.html", {}, b"")
            self.assertEqual(r_post.status, 405)
        finally:
            pool.close()
            st.close()


class WebNodeLogicTests(unittest.TestCase):
    """Run browser-module logic tests under Node when Node is available."""

    @unittest.skipIf(shutil.which("node") is None, "node not available for web logic tests")
    def test_node_logic_tests(self) -> None:
        test_files = sorted((WEB_DIR / "tests").glob("*.test.mjs"))
        if not test_files:
            self.skipTest("no web/tests/*.test.mjs files found")
        rel_files = [str(path.relative_to(WEB_DIR)) for path in test_files]
        proc = subprocess.run(
            ["node", "--test", *rel_files],
            cwd=WEB_DIR,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, msg=f"node --test failed\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
