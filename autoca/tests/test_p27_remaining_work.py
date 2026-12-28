"""Phase 27 regression tests: TCS FA2025/2026, quarterly TDS summary, persistent Loss Ledger, PWA manifest, and CI workflow."""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import secrets
import threading
import unittest

from autoca.backend.gst_engine import build_quarterly_tds_summary, compute_tcs_compliance
from autoca.backend.server import create_server

ROOT = Path(__file__).resolve().parents[2]


class TestPhase27RemainingWork(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
        cls.srv.rate_limiter.max_requests = 5000
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def _req(self, method: str, path: str, body: dict | None = None, token: str = "") -> tuple[int, dict | str, dict[str, str]]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        elif path in ("/api/v2/auth/register", "/api/v2/auth/login"):
            hdrs["X-Auth-Mode"] = "bearer"
        conn.request(method, path, body=data, headers=hdrs)
        r = conn.getresponse()
        raw = r.read()
        rh = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        txt = raw.decode("utf-8", errors="replace")
        try:
            return r.status, json.loads(txt), rh
        except Exception:
            return r.status, txt, rh

    def test_tcs_fa2025_and_ty2627_transitions(self) -> None:
        # 206C(1G) LRS other: nil <=10L, 20% above 10L
        self.assertEqual(compute_tcs_compliance("206C_1G_LRS_OTHER", Decimal("1000000.00"))["tcs_payable"], "0.00")
        self.assertEqual(compute_tcs_compliance("206C_1G_LRS_OTHER", Decimal("1500000.00"))["tcs_payable"], "100000.00")
        # 206C(1G) LRS edu loan: 0%
        self.assertEqual(compute_tcs_compliance("206C_1G_LRS_EDU_LOAN", Decimal("5000000.00"))["tcs_payable"], "0.00")
        # 206C(1G) LRS edu self: 5% FY25-26 vs 2% TY26-27 above 10L
        self.assertEqual(compute_tcs_compliance("206C_1G_LRS_EDU_SELF", Decimal("1500000.00"), period="FY2025-26")["tcs_payable"], "25000.00")
        self.assertEqual(compute_tcs_compliance("206C_1G_LRS_EDU_SELF", Decimal("1500000.00"), period="TY2026-27")["tcs_payable"], "10000.00")
        # 206C(1G) Overseas tour: FY25-26 tiered (10L*5% + 5L*20% = 150000), TY26-27 flat 2% (30000)
        self.assertEqual(compute_tcs_compliance("206C_1G_TOUR", Decimal("1500000.00"), period="FY2025-26")["tcs_payable"], "150000.00")
        self.assertEqual(compute_tcs_compliance("206C_1G_TOUR", Decimal("1500000.00"), period="TY2026-27")["tcs_payable"], "30000.00")
        # 206C(1F) motor vehicle >10L = 1% on full value
        self.assertEqual(compute_tcs_compliance("206C_1F_VEHICLE", Decimal("1000000.00"))["tcs_payable"], "0.00")
        self.assertEqual(compute_tcs_compliance("206C_1F_VEHICLE", Decimal("1500000.00"))["tcs_payable"], "15000.00")
        # 206C(1) scrap 1%
        self.assertEqual(compute_tcs_compliance("206C_1_SCRAP", Decimal("200000.00"))["tcs_payable"], "2000.00")
        # 206C(1H) abolished eff. 2025-04-01
        ab = compute_tcs_compliance("206C_1H_GOODS", Decimal("10000000.00"))
        self.assertFalse(ab["applicable"])
        self.assertTrue(ab["abolished"])
        # No-PAN 206CC cap at 20%
        self.assertEqual(compute_tcs_compliance("206C_1F_VEHICLE", Decimal("1500000.00"), pan_available=False)["effective_rate_pct"], "5.00")
        with self.assertRaises(ValueError):
            compute_tcs_compliance("206C_1_SCRAP", Decimal("-1.00"))

    def test_quarterly_tds_draft_summary(self) -> None:
        s = build_quarterly_tds_summary("26Q", "Q2", "FY2025-26", [
            {"section": "194J_PROF", "gross_amount": "100000.00", "tax_deducted": "10000.00"},
            {"section": "194J_PROF", "gross_amount": "60000.00", "tax_deducted": "6000.00"},
            {"section": "194C_OTH", "gross_amount": "200000.00", "tax_deducted": "4000.00"},
        ])
        self.assertEqual(s["entry_count"], 3)
        self.assertEqual(s["total_tax_deducted_or_collected"], "20000.00")
        self.assertFalse(s["claims"]["traces_filed"])
        self.assertFalse(s["claims"]["fvu_validated"])
        with self.assertRaises(ValueError):
            build_quarterly_tds_summary("26Q", "Q1", "FY2025-26", [{"section": "194J", "gross_amount": "100.00", "tax_deducted": "200.00"}])

    def test_persistent_loss_ledger_crud_isolation_and_staff_rbac(self) -> None:
        pw1 = "Own" + secrets.token_urlsafe(10)
        pw2 = "Own" + secrets.token_urlsafe(10)
        pws = "Stf" + secrets.token_urlsafe(10)
        c1, _f1, h1 = self._req("POST", "/api/v2/auth/register", {"email": "loss.f1@example.invalid", "password": pw1, "display_name": "L1", "account_kind": "FIRM"})
        c2, _f2, h2 = self._req("POST", "/api/v2/auth/register", {"email": "loss.f2@example.invalid", "password": pw2, "display_name": "L2", "account_kind": "FIRM"})
        self.assertEqual((c1, c2), (201, 201))
        t1, t2 = h1["x-session-token"], h2["x-session-token"]
        _, stf, _ = self._req("POST", "/api/v2/firm/staff", {"email": "loss.stf@example.invalid", "display_name": "LS", "password": pws}, t1)
        self.assertIn("staff", stf)
        _, _sl, hsl = self._req("POST", "/api/v2/auth/login", {"email": "loss.stf@example.invalid", "password": pws})
        ts = hsl["x-session-token"]

        ca, added, _ = self._req("POST", "/api/v2/losses", {"origin_fy": "FY2024-25", "loss_type": "LTCL", "amount": "75000.00", "filed_within_due_date": True}, t1)
        self.assertEqual(ca, 201)
        lid = added["entry"]["lot_id"]
        self.assertEqual(added["entry"]["expiry_fy"], "FY2032-33")
        # Negative loss amount rejected (422)
        cb, _, _ = self._req("POST", "/api/v2/losses", {"origin_fy": "FY2024-25", "loss_type": "LTCL", "amount": "-100.00"}, t1)
        self.assertEqual(cb, 422)
        # Cross-tenant cannot see or delete
        _, f2_list, _ = self._req("GET", "/api/v2/losses", token=t2)
        self.assertEqual(f2_list["items"], [])
        self.assertEqual(self._req("DELETE", f"/api/v2/losses/{lid}", token=t2)[0], 404)
        # STAFF cannot permanently delete loss lots (403)
        self.assertEqual(self._req("DELETE", f"/api/v2/losses/{lid}", token=ts)[0], 403)
        # Owner deletes cleanly (204)
        self.assertEqual(self._req("DELETE", f"/api/v2/losses/{lid}", token=t1)[0], 204)

    def test_pwa_manifest_icon_and_ci_workflow(self) -> None:
        cm, manifest, rh = self._req("GET", "/manifest.webmanifest")
        self.assertEqual(cm, 200)
        self.assertIn("manifest+json", rh.get("content-type", ""))
        self.assertEqual(manifest["display"], "standalone")
        ci, icon, rh2 = self._req("GET", "/icon.svg")
        self.assertEqual(ci, 200)
        self.assertIn("svg", rh2.get("content-type", ""))
        self.assertIn("<svg", str(icon))
        ci_yml = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", ci_yml)
        self.assertIn("docs/security/tests/run_all.py", ci_yml)


if __name__ == "__main__":
    unittest.main()
