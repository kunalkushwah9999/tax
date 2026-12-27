"""CA firm hardening, role x action matrix & immediate staff revocation test (WP C13)."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.server import create_server  # noqa: E402


class TestC13FirmHardeningAndRevocation(unittest.TestCase):
    def test_staff_assignment_isolation_and_immediate_revocation(self) -> None:
        srv = create_server("127.0.0.1", 0, ":memory:", pbkdf2_iterations=500)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _req(meth: str, path: str, body: dict | None = None, tok: str | None = None, idem: str | None = None, etag: str | None = None) -> tuple[int, dict]:
                h = {}
                b = None
                if body is not None:
                    h["Content-Type"] = "application/json"
                    b = json.dumps(body).encode("utf-8")
                if tok:
                    h["Authorization"] = f"Bearer {tok}"
                if idem:
                    h["Idempotency-Key"] = idem
                if etag:
                    h["If-Match"] = etag
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request(meth, path, body=b, headers=h)
                r = c.getresponse()
                raw = r.read().decode("utf-8", errors="replace")
                c.close()
                return r.status, json.loads(raw) if raw else {}

            _, owner = _req("POST", "/api/v1/auth/register", {"email": "own@example.invalid", "password": "SyntheticPass#12345", "accepts_notice_version": "1.0"})
            _, staff = _req("POST", "/api/v1/auth/register", {"email": "stf@example.invalid", "password": "SyntheticPass#12345", "accepts_notice_version": "1.0"})
            _, st_me = _req("GET", "/api/v1/me", tok=staff["access_token"])
            staff_uid = st_me["user_id"]

            st, firm = _req("POST", "/api/v1/firm", {"name": "Synth CA LLP"}, tok=owner["access_token"], idem="c13-firm-create-0001")
            self.assertEqual(st, 201)
            fid = firm["tenant"]["id"] if isinstance(firm.get("tenant"), dict) else firm["tenant_id"]
            _, owner_f = _req("POST", "/api/v1/auth/switch-tenant", {"tenant_id": fid}, tok=owner["access_token"])
            st_i, _ = _req("POST", "/api/v1/staff", {"email": "stf@example.invalid", "role": "STAFF"}, tok=owner_f["access_token"], idem="c13-staff-inv-00001")
            self.assertIn(st_i, (200, 201))
            _, stf_f = _req("POST", "/api/v1/auth/switch-tenant", {"tenant_id": fid}, tok=staff["access_token"])

            # Create 2 clients; assign ONLY c1 to staff.
            _, c1 = _req("POST", "/api/v1/clients", {"display_name": "Assigned Client"}, tok=owner_f["access_token"], idem="c13-cli-create-0001")
            _, c2 = _req("POST", "/api/v1/clients", {"display_name": "Unassigned Client"}, tok=owner_f["access_token"], idem="c13-cli-create-0002")
            st_a, _ = _req("PUT", f"/api/v1/clients/{c1['id']}/assignments", {"user_ids": [staff_uid]}, tok=owner_f["access_token"], etag='"v1"')
            self.assertEqual(st_a, 200)

            # Staff can read assigned c1 (200), gets 404 on unassigned c2!
            self.assertEqual(_req("GET", f"/api/v1/clients/{c1['id']}", tok=stf_f["access_token"])[0], 200)
            self.assertEqual(_req("GET", f"/api/v1/clients/{c2['id']}", tok=stf_f["access_token"])[0], 404)

            # Staff cannot delete assigned client (403) or view audit log (403).
            self.assertEqual(_req("DELETE", f"/api/v1/clients/{c1['id']}", tok=stf_f["access_token"], etag='"v2"')[0], 403)
            self.assertEqual(_req("GET", "/api/v1/audit-events", tok=stf_f["access_token"])[0], 403)

            # Unassign staff -> immediate revocation (c1 now returns 404!).
            st_u, _ = _req("PUT", f"/api/v1/clients/{c1['id']}/assignments", {"user_ids": []}, tok=owner_f["access_token"], etag='"v1"')
            if st_u == 412:
                st_u, _ = _req("PUT", f"/api/v1/clients/{c1['id']}/assignments", {"user_ids": []}, tok=owner_f["access_token"], etag='"v2"')
            self.assertEqual(st_u, 200)
            self.assertEqual(_req("GET", f"/api/v1/clients/{c1['id']}", tok=stf_f["access_token"])[0], 404)
        finally:
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
