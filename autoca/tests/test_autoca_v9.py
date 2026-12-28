"""AutoCA v9 verification: leap-year calendar-month CG, strict JSON importers, Idempotency payload binding, STAFF RBAC, DPDP full export, pruning & A4 CSP."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.export_html import render_a4_report  # noqa: E402
from autoca.backend.importers import parse_ais_statement, parse_broker_pnl_csv, parse_form16_payload  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402


class AutoCAv9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()

    def _req_h(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = dict(headers or {})
        if body is not None:
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=hdrs)
        r = conn.getresponse()
        txt = r.read().decode("utf-8")
        conn.close()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, (json.loads(txt) if txt.strip() else {})

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
        st, _rh, data = self._req_h(method, path, body, headers)
        return st, data

    def test_leap_year_calendar_month_holding_and_strict_json_importers(self) -> None:
        # 2024-02-28 -> 2025-02-28 is 366 days BUT exactly 12 calendar months => MUST be STCG 111A, NOT LTCG 112A!
        csv_leap = (
            "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid\n"
            "TCS,EQUITY,2024-02-28,2025-02-28,10,10000.00,15000.00,true\n"
            "INFY,EQUITY,2024-02-28,2025-03-01,10,10000.00,18000.00,true\n"
        )
        res = parse_broker_pnl_csv(csv_leap)
        self.assertEqual(res["capital_gains"]["stcg_111a"], "5000.00")
        self.assertEqual(res["capital_gains"]["ltcg_112a"], "8000.00")

        # Strict JSON rejects floats, duplicate keys, and UTF-8 BOM in Form 16 & AIS!
        with self.assertRaises(ValueError):
            parse_form16_payload('{"gross_salary": 1800000.5}')
        with self.assertRaises(ValueError):
            parse_ais_statement('{"salary":"100.00","salary":"200.00"}')
        with self.assertRaises(ValueError):
            parse_form16_payload('\ufeff{"gross_salary":"100.00"}')

    def test_idempotency_payload_mismatch_409_and_staff_rbac_and_dpdp_full_export(self) -> None:
        st_h, h = self._req("GET", "/health")
        self.assertEqual(st_h, 200)
        self.assertEqual(h["service"], "autoca-v9")

        _, ho, _ = self._req_h("POST", "/api/v2/auth/register", {"email": "v9own@example.invalid", "password": "Test_Owner_Synth!9", "display_name": "V9 Firm", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        bo = {"Authorization": f"Bearer {ho['x-session-token']}"}

        # Idempotency-Key reused with DIFFERENT payload -> 409 IDEMPOTENCY_PAYLOAD_MISMATCH
        st1, c1 = self._req("POST", "/api/v2/clients", {"display_name": "Client Alpha", "category": "SALARIED"}, {**bo, "Idempotency-Key": "k-bind-1"})
        self.assertEqual(st1, 201)
        st2, _ = self._req("POST", "/api/v2/clients", {"display_name": "Client Alpha", "category": "SALARIED"}, {**bo, "Idempotency-Key": "k-bind-1"})
        self.assertEqual(st2, 201)
        st3, err3 = self._req("POST", "/api/v2/clients", {"display_name": "DIFFERENT PAYLOAD", "category": "HNI"}, {**bo, "Idempotency-Key": "k-bind-1"})
        self.assertEqual(st3, 409)
        self.assertEqual(err3["code"], "IDEMPOTENCY_PAYLOAD_MISMATCH")

        # Save a return so DPDP portability export includes decrypted payload!
        self._req("POST", "/api/v2/returns", {"label": "Full Export Check", "return_data": PRESETS["salaried_tech_18l"]["payload"]}, bo)

        # Invite least-privilege STAFF user inside same firm tenant
        st_inv, inv = self._req("POST", "/api/v2/firm/staff", {"display_name": "Junior Staff", "email": "v9staff@example.invalid", "password": "Test_Staff_Synth!9"}, bo)
        self.assertEqual(st_inv, 201)
        _, hsl, _ = self._req_h("POST", "/api/v2/auth/login", {"email": "v9staff@example.invalid", "password": "Test_Staff_Synth!9"}, {"X-Auth-Mode": "bearer"})
        bs = {"Authorization": f"Bearer {hsl['x-session-token']}"}

        # STAFF can view/add clients & tasks, MUST get 403 on export / erase / invite!
        self.assertEqual(self._req("GET", "/api/v2/clients", headers=bs)[0], 200)
        self.assertEqual(self._req("GET", "/api/v2/me/export", headers=bs)[0], 403)
        self.assertEqual(self._req("DELETE", "/api/v2/me/erase", headers=bs)[0], 403)
        self.assertEqual(self._req("POST", "/api/v2/firm/staff", {"email": "x@example.invalid", "password": "Test_X_Synth!999", "display_name": "X"}, bs)[0], 403)

        # Owner DPDP full portability export includes users (no password_hash!) & decrypted return_data!
        st_ex, ex = self._req("GET", "/api/v2/me/export", headers=bo)
        self.assertEqual(st_ex, 200)
        self.assertEqual(len(ex["users"]), 2)
        self.assertNotIn("password_hash", ex["users"][0])
        self.assertEqual(ex["returns"][0]["return_data"]["employers"][0]["gross_salary"], "1800000.00")

        # Expired pruning runs cleanly
        pruned = self.srv.store.prune_expired_records()
        self.assertIn("sessions_pruned", pruned)

    def test_a4_export_embeds_csp_and_old_regime_workings(self) -> None:
        html = render_a4_report({
            "id": "ac_test",
            "label": "OLD Winner",
            "engine_result": {
                "period": "FY2025-26",
                "assessment_year": "AY2026-27",
                "itr_form": "ITR-1",
                "comparison": {"cheaper_regime": "OLD"},
                "by_regime": {
                    "NEW": {"workings": [{"step": 1, "section_1961": "s.15", "section_2025": "s.15", "label": "NEW_MARKER", "amount": "100.00"}]},
                    "OLD": {"workings": [{"step": 1, "section_1961": "s.15", "section_2025": "s.15", "label": "OLD_MARKER", "amount": "200.00"}]},
                },
            },
            "ca_escalation": {"tier": "AUTO_SOLVED", "reasons": []},
            "optimizer": {"opportunities": []},
        })
        self.assertIn('http-equiv="Content-Security-Policy"', html)
        self.assertIn("OLD_MARKER", html)
        self.assertNotIn("NEW_MARKER", html)
        self.assertIn("AutoCA v9", html)


if __name__ == "__main__":
    unittest.main()
