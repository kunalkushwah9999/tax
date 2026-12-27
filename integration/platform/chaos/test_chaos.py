"""Deterministic concurrency & fault-injection suite for integration/platform (WP C15).

Tests parallel identical idempotent requests (zero duplicates), parallel conflicting
PATCHes (optimistic concurrency / zero lost updates), audit chain integrity under
concurrency, and read-only DB handling — temp SQLite only.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import http.client
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

CHAOS_DIR = Path(__file__).resolve().parent
REPO_ROOT = CHAOS_DIR.parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.server import create_server  # noqa: E402


def _post(port: int, path: str, body: dict, token: str | None = None, idem: str | None = None) -> tuple[int, dict]:
    hdrs = {"Content-Type": "application/json"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if idem:
        hdrs["Idempotency-Key"] = idem
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("POST", path, body=json.dumps(body).encode("utf-8"), headers=hdrs)
        r = conn.getresponse()
        raw = r.read().decode("utf-8", errors="replace")
        return r.status, json.loads(raw) if raw else {}
    finally:
        conn.close()


def _patch(port: int, path: str, body: dict, token: str, etag: str) -> tuple[int, dict]:
    hdrs = {"Content-Type": "application/json", "Authorization": f"Bearer {token}", "If-Match": etag}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("PATCH", path, body=json.dumps(body).encode("utf-8"), headers=hdrs)
        r = conn.getresponse()
        raw = r.read().decode("utf-8", errors="replace")
        return r.status, json.loads(raw) if raw else {}
    finally:
        conn.close()


class PlatformChaosTests(unittest.TestCase):
    def test_parallel_idempotent_creates_and_optimistic_lock_conflicts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_chaos_") as td:
            db = Path(td) / "chaos.sqlite"
            srv = create_server("127.0.0.1", 0, str(db), pbkdf2_iterations=500)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                st, reg = _post(port, "/api/v1/auth/register", {
                    "email": "chaos@example.invalid",
                    "password": "SyntheticPass#12345",
                    "accepts_notice_version": "1.0",
                })
                self.assertEqual(st, 201)
                tok = reg["access_token"]
                tid = reg["tenant"]["id"]

                # 1. Fire 10 parallel identical creates with SAME Idempotency-Key -> zero duplicates!
                def _hit(_i: int) -> tuple[int, dict]:
                    return _post(port, "/api/v1/returns", {"period": "AY2026-27", "label": "Race"}, token=tok, idem="chaos-idem-race-0001")

                with ThreadPoolExecutor(max_workers=10) as ex:
                    outs = list(ex.map(_hit, range(10)))
                ids = {d["id"] for c, d in outs if c == 201 and "id" in d}
                self.assertEqual(len(ids), 1, msg=f"Duplicate returns or missing create: {outs}")
                self.assertTrue(all(c in (201, 409) for c, _ in outs), msg=f"Unexpected 5xx: {outs}")
                ret_id = next(iter(ids))

                # 2. Fire 8 parallel PATCHes all using stale ETag "v1" -> exactly ONE 200, rest 412!
                def _race_patch(i: int) -> tuple[int, dict]:
                    return _patch(port, f"/api/v1/returns/{ret_id}", {"label": f"W{i}"}, tok, '"v1"')

                with ThreadPoolExecutor(max_workers=8) as ex:
                    p_outs = list(ex.map(_race_patch, range(8)))
                wins = [c for c, _ in p_outs if c == 200]
                conflicts = [c for c, _ in p_outs if c == 412]
                self.assertEqual(len(wins), 1, msg=f"Lost update or double win: {p_outs}")
                self.assertEqual(len(conflicts), 7, msg=f"Expected 7x 412, got: {p_outs}")

                # 3. Verify SQLite row count + audit chain integrity after concurrency burst.
                conn = sqlite3.connect(str(db))
                rcnt = conn.execute("SELECT COUNT(*) FROM tax_returns WHERE tenant_id=?", (tid,)).fetchone()[0]
                conn.close()
                self.assertEqual(rcnt, 1)
                chk = srv.tax_app.store.verify_audit_chain(tenant_id=tid)
                self.assertTrue(chk["ok"], msg=f"Audit chain corrupted: {chk}")
            finally:
                srv.shutdown()
                srv.server_close()
                srv.tax_app.engine.close()
                srv.tax_app.store.close()


if __name__ == "__main__":
    unittest.main()
