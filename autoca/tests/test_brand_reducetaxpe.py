"""Brand consistency, PWA/TWA, SEO, Service Worker & icon generator tests for ReduceTaxPe."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import struct
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestReduceTaxPeBrandAndPwa(unittest.TestCase):
    def test_zero_lowtax_and_consistent_reducetaxpe_brand(self) -> None:
        targets = [
            REPO_ROOT / "autoca" / "web" / "index.html",
            REPO_ROOT / "autoca" / "web" / "manifest.webmanifest",
            REPO_ROOT / "autoca" / "web" / "robots.txt",
            REPO_ROOT / "autoca" / "web" / "sitemap.xml",
            REPO_ROOT / "autoca" / "web" / "sw.js",
            REPO_ROOT / "autoca" / "web" / "src" / "i18n.js",
            REPO_ROOT / "autoca" / "web" / "src" / "render.js",
            REPO_ROOT / "autoca" / "web" / "styles" / "app.css",
            REPO_ROOT / "web" / "site" / "index.html",
            REPO_ROOT / "autoca" / "backend" / "intelligence.py",
            REPO_ROOT / "services" / "notifications" / "mailer.py",
        ]
        for path in targets:
            txt = path.read_text(encoding="utf-8")
            self.assertNotIn("LowTax", txt, f"Old brand 'LowTax' found in {path}")
            self.assertIn("ReduceTaxPe", txt, f"Missing 'ReduceTaxPe' in {path}")

        srv = (REPO_ROOT / "autoca" / "backend" / "server.py").read_text(encoding="utf-8")
        self.assertIn(">R</text>", srv)
        self.assertNotIn(">A</text>", srv)

    def test_pwa_manifest_seo_and_sw_never_caches_api(self) -> None:
        man = json.loads((REPO_ROOT / "autoca" / "web" / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(man["short_name"], "ReduceTaxPe")
        self.assertEqual(man["display"], "standalone")
        self.assertEqual(man["id"], "/")
        self.assertTrue(man["icons"])

        sw = (REPO_ROOT / "autoca" / "web" / "sw.js").read_text(encoding="utf-8")
        self.assertIn('"/api/"', sw)
        self.assertIn('req.method !== "GET"', sw)
        self.assertIn('"/metrics"', sw)

        robots = (REPO_ROOT / "autoca" / "web" / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Disallow: /api/", robots)
        self.assertIn("Disallow: /vault", robots)
        self.assertIn("Disallow: /firm", robots)

        html = (REPO_ROOT / "autoca" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex, nofollow"', html)
        self.assertIn('property="og:site_name" content="ReduceTaxPe"', html)

        assetlinks = json.loads((REPO_ROOT / "autoca" / "web" / ".well-known" / "assetlinks.json.template").read_text(encoding="utf-8"))
        self.assertEqual(assetlinks[0]["target"]["namespace"], "android_app")

        app_js = (REPO_ROOT / "autoca" / "web" / "src" / "app.js").read_text(encoding="utf-8")
        self.assertIn('serviceWorker.register("/sw.js"', app_js)

        nginx_cfg = (REPO_ROOT / "autoca" / "deploy" / "nginx.conf.example").read_text(encoding="utf-8")
        self.assertIn("client_max_body_size 8m;", nginx_cfg)
        self.assertIn("/.well-known/assetlinks.json", nginx_cfg)
        self.assertIn("Service-Worker-Allowed", nginx_cfg)

    def test_stdlib_png_icon_generator_dimensions(self) -> None:
        spec = importlib.util.spec_from_file_location("gen_icons", REPO_ROOT / "autoca" / "deploy" / "generate_pwa_icons.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for sz, mask in ((192, False), (512, False), (512, True)):
            png = mod.render_icon_png(sz, maskable=mask)
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            w, h = struct.unpack(">II", png[16:24])
            self.assertEqual((w, h), (sz, sz))

    def test_live_http_pwa_seo_mimes_and_template_blocked(self) -> None:
        import http.client
        import sys
        import threading
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        from autoca.backend.server import create_server

        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            def _get(p: str) -> tuple[int, str]:
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
                c.request("GET", p)
                r = c.getresponse()
                r.read()
                ct = r.getheader("Content-Type") or ""
                c.close()
                return r.status, ct

            st_sw, ct_sw = _get("/sw.js")
            self.assertEqual(st_sw, 200)
            self.assertIn("javascript", ct_sw)
            st_man, ct_man = _get("/manifest.webmanifest")
            self.assertEqual(st_man, 200)
            self.assertIn("manifest+json", ct_man)
            st_rob, _ = _get("/robots.txt")
            self.assertEqual(st_rob, 200)
            st_sm, _ = _get("/sitemap.xml")
            self.assertEqual(st_sm, 200)
            st_fav, ct_fav = _get("/favicon.ico")
            self.assertEqual(st_fav, 200)
            self.assertIn("svg+xml", ct_fav)
            # Unconfigured .template files must never be exposed publicly
            st_tpl, _ = _get("/.well-known/assetlinks.json.template")
            self.assertEqual(st_tpl, 404)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.store.close()
            srv.registry.close()


if __name__ == "__main__":
    unittest.main()
