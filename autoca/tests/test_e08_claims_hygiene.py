"""WP E08 claims hygiene and A18-G2 cross-tenant invalid-status 404 regression tests."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import secrets
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import VALID_CLIENT_STATUSES  # noqa: E402

BANNED_TITLE_PATTERNS = (
    "final production release certification",
    "zero open bugs",
    "0 open bugs",
    "production certified",
    "fully verified for filing",
)


class TestE08ClaimsAndA18G2(unittest.TestCase):
    def test_no_ready_for_filing_in_client_statuses_or_ui(self) -> None:
        self.assertNotIn("READY_FOR_FILING", VALID_CLIENT_STATUSES)
        self.assertNotIn("AUTO_SOLVED", VALID_CLIENT_STATUSES)
        self.assertIn("DRAFT_READY_FOR_REVIEW", VALID_CLIENT_STATUSES)
        html = (ROOT / "autoca" / "web" / "index.html").read_text(encoding="utf-8")
        r3 = (ROOT / "autoca" / "web" / "src" / "render_v3.js").read_text(encoding="utf-8")
        self.assertNotIn("READY_FOR_FILING", html)
        self.assertNotIn("READY_FOR_FILING", r3)
        self.assertNotIn("0.001%", html)

    def test_docs_release_headings_honest_and_links_resolve(self) -> None:
        rel_dir = ROOT / "docs" / "release"
        readme = (rel_dir / "README.md").read_text(encoding="utf-8")
        self.assertIn("DRAFT_UNAPPROVED", readme)
        self.assertIn("0/30", readme)
        self.assertIn("0/12", readme)
        self.assertIn("NOT_REPRESENTATIVE", readme)
        for target in re.findall(r"\]\(([^)#]+\.md)\)", readme):
            self.assertTrue((rel_dir / target).is_file(), f"Broken link in docs/release/README.md: {target}")
        for md in sorted(rel_dir.glob("*.md")):
            first_line = md.read_text(encoding="utf-8").splitlines()[0].lower()
            for pat in BANNED_TITLE_PATTERNS:
                self.assertNotIn(pat, first_line, f"{md.name} has banned heading: {first_line}")

    def test_a18_g2_cross_tenant_patch_invalid_status_returns_404_not_422(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=10_000)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            def req(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                raw = json.dumps(body).encode("utf-8") if body is not None else None
                hdrs = dict(headers or {})
                if body is not None:
                    hdrs["Content-Type"] = "application/json"
                    hdrs["Content-Length"] = str(len(raw))
                conn.request(method, path, body=raw, headers=hdrs)
                r = conn.getresponse()
                txt = r.read().decode("utf-8")
                rh = {k.lower(): v for k, v in r.getheaders()}
                conn.close()
                return r.status, rh, (json.loads(txt) if txt.strip() else {})

            pw1, pw2 = "T1#" + secrets.token_urlsafe(8), "T2#" + secrets.token_urlsafe(8)
            _, h1, _ = req("POST", "/api/v2/auth/register", {"email": "g2a@example.invalid", "password": pw1, "display_name": "A", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
            _, h2, _ = req("POST", "/api/v2/auth/register", {"email": "g2b@example.invalid", "password": pw2, "display_name": "B", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
            ba = {"Authorization": f"Bearer {h1['x-session-token']}"}
            bb = {"Authorization": f"Bearer {h2['x-session-token']}"}
            _, _, cli = req("POST", "/api/v2/clients", {"display_name": "C1", "category": "SALARIED"}, ba)
            cid = cli["client"]["id"]
            # Tenant B sending INVALID status against Tenant A's client must receive 404 (no existence oracle)
            st_b, _, _ = req("PATCH", f"/api/v2/clients/{cid}", {"status": "BOGUS_STATUS"}, bb)
            self.assertEqual(st_b, 404)
            # Tenant A sending INVALID status against its own client receives 422
            st_a, _, _ = req("PATCH", f"/api/v2/clients/{cid}", {"status": "BOGUS_STATUS"}, ba)
            self.assertEqual(st_a, 422)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.registry.close()
            srv.store.close()


if __name__ == "__main__":
    unittest.main()
