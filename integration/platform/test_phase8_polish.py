"""Phase 8 tests (DR-011): single-client formula-prefix guard and backup.py prune CLI."""
from __future__ import annotations

import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


class Phase8PolishTests(unittest.TestCase):
    """Verify formula-injection guards on create/update client APIs and backup.py prune CLI."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def test_create_and_update_client_reject_formula_prefix(self) -> None:
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool, web_dir=None)
        try:
            r = app.handle(
                "POST",
                "/api/v1/auth/register",
                {"Content-Type": "application/json; charset=utf-8"},
                json.dumps({"email": "p8c@example.invalid", "password": "P8c#" + secrets.token_hex(6), "accepts_notice_version": "2026-12-v1"}).encode("utf-8"),
            )
            tok = json.loads(r.body.decode("utf-8"))["access_token"]
            f = app.handle(
                "POST",
                "/api/v1/firm",
                {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=utf-8", "Idempotency-Key": "idem_p8_firm_00001"},
                json.dumps({"name": "P8 LLP"}).encode("utf-8"),
            )
            fid = json.loads(f.body.decode("utf-8"))["tenant_id"]
            sw = app.handle(
                "POST",
                "/api/v1/auth/switch-tenant",
                {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=utf-8"},
                json.dumps({"tenant_id": fid}).encode("utf-8"),
            )
            ftok = json.loads(sw.body.decode("utf-8"))["access_token"]

            for idx, bad_dn in enumerate(("=SUM(1+1)", "+1+1", "-1+1", "@cmd", "\t=1+1")):
                rc = app.handle(
                    "POST",
                    "/api/v1/clients",
                    {"Authorization": f"Bearer {ftok}", "Content-Type": "application/json; charset=utf-8", "Idempotency-Key": f"idem_p8_bf_{idx:06d}"},
                    json.dumps({"display_name": bad_dn}).encode("utf-8"),
                )
                self.assertEqual(rc.status, 422, msg=f"create_client allowed {bad_dn!r}: {rc.status}")

            ok_c = app.handle(
                "POST",
                "/api/v1/clients",
                {"Authorization": f"Bearer {ftok}", "Content-Type": "application/json; charset=utf-8", "Idempotency-Key": "idem_p8_ok_000001"},
                json.dumps({"display_name": "A-Z Traders", "external_ref": "REF-1"}).encode("utf-8"),
            )
            self.assertEqual(ok_c.status, 201)
            cid = json.loads(ok_c.body.decode("utf-8"))["id"]

            bad_p = app.handle(
                "PATCH",
                f"/api/v1/clients/{cid}",
                {"Authorization": f"Bearer {ftok}", "If-Match": '"v1"', "Content-Type": "application/json; charset=utf-8"},
                json.dumps({"external_ref": "=1+1"}).encode("utf-8"),
            )
            self.assertEqual(bad_p.status, 422)
        finally:
            st.close()

    def test_backup_cli_prune_subcommand(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_p8_prune_") as td:
            db = Path(td) / "p8.db"
            clk = [1767225600000]
            st = TaxDeskStore(str(db), pbkdf2_iterations=100, clock_fn=lambda: clk[0])
            try:
                r1 = st.register(email="pr1@example.invalid", password="Pr1#" + secrets.token_hex(6), display_name="P1", accepts_notice_version="v1", request_id="req_p8_1", ip="127.0.0.1")
                ctx1 = st.authenticate(r1["access_token"])
                st.logout(ctx=ctx1, request_id="req_p8_lo", ip="127.0.0.1")
                st.idempotency_begin(tenant_id=r1["tenant"]["id"], user_id=ctx1["user_id"], route_template="/t", idem_key="idem_p8_pr_0000001", fingerprint="a" * 64)
            finally:
                st.close()

            future_ms = clk[0] + 25 * 3600 * 1000
            cp = subprocess.run(
                [sys.executable, "-I", "-B", str(PLATFORM_DIR / "backup.py"), "prune", "--db", str(db), "--now-ms", str(future_ms)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp.returncode, 0, msg=cp.stderr + cp.stdout)
            out = json.loads(cp.stdout)
            self.assertTrue(out["ok"])
            self.assertGreaterEqual(out["result"]["sessions_deleted"], 1)
            self.assertEqual(out["result"]["idempotency_deleted"], 1)


if __name__ == "__main__":
    unittest.main()
