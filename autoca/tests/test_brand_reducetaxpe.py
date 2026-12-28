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


if __name__ == "__main__":
    unittest.main()
