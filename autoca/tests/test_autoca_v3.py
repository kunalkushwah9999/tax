"""Comprehensive AutoCA v3 tests: importers, FIFO, TY26-27 multi-act, planners, auth, isolation, audit tamper & DPDP."""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
AUTOCA_DIR = TESTS_DIR.parent
REPO_ROOT = AUTOCA_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.importers import (  # noqa: E402
    DEMO_BROKER_CSV,
    DEMO_FIFO_TRADEBOOK_CSV,
    parse_ais_statement,
    parse_bank_interest_csv,
    parse_broker_pnl_csv,
    parse_form16_payload,
)
from autoca.backend.planners import build_advance_tax_schedule, generate_document_checklist, optimize_ctc_structure  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AuthError, AutoCAStoreV3  # noqa: E402


class AutoCAImportersAndMultiActTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=1)
        cls.reg.warm()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.reg.close()

    def test_broker_realized_pnl_csv_and_formula_neutralization(self) -> None:
        res = parse_broker_pnl_csv(DEMO_BROKER_CSV)
        self.assertEqual(res["mode"], "REALIZED_PNL")
        self.assertEqual(res["grandfathered_112a_lots"], 1)
        self.assertEqual(res["capital_gains"]["ltcg_112a"], "70000.00")
        self.assertEqual(res["capital_gains"]["stcg_111a"], "30000.00")
        self.assertEqual(res["capital_gains"]["vda_proceeds"], "320000.00")
        self.assertEqual(res["capital_gains"]["vda_cost"], "200000.00")
        self.assertEqual(res["business"]["fno_net_profit"], "-12000.00")
        self.assertEqual(res["business"]["fno_turnover"], "12000.00")
        self.assertEqual(res["business"]["speculative_net_profit"], "8500.00")

        # 1. Holding period 450 days on equity MUST be LTCG_112A (not STCG_111A)
        mid_hold = "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid\nWIPRO,EQUITY,2024-06-01,2025-08-25,10,1000.00,1500.00,true\n"
        mh_res = parse_broker_pnl_csv(mid_hold)
        self.assertEqual(mh_res["capital_gains"]["ltcg_112a"], "500.00")
        self.assertEqual(mh_res["capital_gains"]["stcg_111a"], "0.00")

        # CSV formula injection neutralized
        inj = "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid\n=CMD(),EQUITY,2025-01-01,2025-06-01,1,100.00,200.00,true\n"
        out = parse_broker_pnl_csv(inj)
        self.assertTrue(out["sample_lots"][0]["symbol"].startswith("'="))

    def test_fifo_tradebook_grandfathering_and_unmatched_sell(self) -> None:
        res = parse_broker_pnl_csv(DEMO_FIFO_TRADEBOOK_CSV)
        self.assertEqual(res["mode"], "FIFO_TRADEBOOK")
        self.assertEqual(res["lots_matched"], 2)
        self.assertEqual(res["grandfathered_112a_lots"], 1)
        self.assertEqual(res["capital_gains"]["ltcg_112a"], "90000.00")
        self.assertEqual(res["capital_gains"]["stcg_111a"], "4000.00")

        # Unmatched SELL warns safely instead of fabricating zero cost
        short = "trade_date,symbol,side,quantity,price,asset_type\n2025-11-01,XYZ,SELL,10,500.00,EQUITY\n"
        out = parse_broker_pnl_csv(short)
        self.assertEqual(len(out["warnings"]), 1)

    def test_form16_ais_and_bank_importers(self) -> None:
        f16 = parse_form16_payload('{"gross_salary":"1800000.00","basic_plus_da":"900000.00","80C":"150000.00","tds":"160000.00"}')
        self.assertEqual(f16["employer"]["gross_salary"], "1800000.00")
        self.assertEqual(f16["deductions"]["80C"], "150000.00")
        self.assertEqual(f16["credits"]["tds"], "160000.00")

        ais_json = json.dumps({
            "entries": [
                {"code": "TDS-192", "amount": "1500000.00", "tds": "120000.00"},
                {"code": "TDS-194A", "amount": "35000.00", "tds": "3500.00"},
                {"code": "SFT-018", "amount": "200000.00", "tds": "2000.00"},
            ]
        })
        ais = parse_ais_statement(ais_json)
        self.assertEqual(ais["salary"], "1500000.00")
        self.assertEqual(ais["interest_deposits"], "35000.00")
        self.assertEqual(ais["vda_proceeds"], "200000.00")
        self.assertEqual(ais["tds"], "125500.00")

        bank_csv = "date,description,credit,debit\n2025-06-30,SAVINGS INT CREDIT,4500.00,0.00\n2025-09-30,FD INTEREST,22000.00,0.00\n2025-09-30,TDS 194A FD,0.00,2200.00\n"
        bank = parse_bank_interest_csv(bank_csv)
        self.assertEqual(bank["interest_savings"], "4500.00")
        self.assertEqual(bank["interest_deposits"], "22000.00")
        self.assertEqual(bank["tds_detected"], "2200.00")

    def test_multi_act_ty2627_ita2025_and_age_boundary(self) -> None:
        r_fy = self.reg.get("FY2025-26").compute({"taxpayer": {"dob": "1967-04-01"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]})
        r_ty = self.reg.get("TY2026-27").compute({"taxpayer": {"dob": "1967-04-01"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]})
        self.assertEqual(r_fy["act"], "ITA_1961")
        self.assertEqual(r_fy["age_category"], "BELOW_60")
        self.assertEqual(r_ty["act"], "ITA_2025")
        self.assertEqual(r_ty["period"], "TY2026-27")
        self.assertEqual(r_ty["age_category"], "SENIOR")

    def test_advance_tax_ctc_and_dynamic_checklist(self) -> None:
        free_p = PRESETS["freelancer_44ada_55l"]["payload"]
        eng_f = self.reg.get("FY2025-26").compute(free_p)
        adv_f = build_advance_tax_schedule(free_p, eng_f)
        self.assertTrue(adv_f["applicable"])
        self.assertEqual(len(adv_f["installments"]), 1)  # 44ADA single Mar 15 installment!

        sal_p = PRESETS["investor_equity_crypto"]["payload"]
        eng_s = self.reg.get("FY2025-26").compute(sal_p)
        adv_s = build_advance_tax_schedule(sal_p, eng_s)
        self.assertEqual(len(adv_s["installments"]), 4)
        chk = generate_document_checklist(sal_p, eng_s)
        docs = " ".join(x["doc"] for x in chk)
        self.assertIn("Crypto Exchange", docs)
        self.assertIn("Broker Tax P&L", docs)

        ctc = optimize_ctc_structure(Decimal("2500000.00"), True, Decimal("480000.00"), self.reg.get("FY2025-26"))
        self.assertTrue(ctc["ok"])
        self.assertGreater(Decimal(ctc["annual_tax_saved"]), Decimal("0.00"))

        # Senior citizen without business income -> exempt from advance tax u/s 207(2)
        sen_p = {"taxpayer": {"dob": "1960-01-01", "residency": "ROR"}, "regime": "NEW", "other_sources": {"interest_deposits": "2000000.00"}}
        sen_eng = self.reg.get("FY2025-26").compute(sen_p)
        sen_adv = build_advance_tax_schedule(sen_p, sen_eng)
        self.assertFalse(sen_adv["applicable"])
        self.assertIn("207(2)", sen_adv["reason"])


class AutoCASecurityMultiTenantAndAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "test_v3.db")
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=cls.db_path, pool_size=1, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        rh = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, rh, data

    def test_auth_lockout_csrf_isolation_audit_tamper_and_dpdp(self) -> None:
        # 1. Anonymous blocked from /api/v2/clients
        st, _, _ = self._req("GET", "/api/v2/clients")
        self.assertEqual(st, 401)

        # 2. Register Firm A & User B (opt-in bearer header per WP C17 / P6)
        st, hdr_a, data_a = self._req("POST", "/api/v2/auth/register", {
            "email": "firma@example.invalid", "password": "Test_Firm_Synth!123",
            "display_name": "Firm A Owner", "account_kind": "FIRM",
        }, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 201)
        body_a = json.loads(data_a)
        self.assertNotIn("access_token", body_a)
        self.assertNotIn("tenant_id", body_a["user"])
        tok_a = hdr_a["x-session-token"]
        ck_a = hdr_a.get("set-cookie", "").split(";", 1)[0]

        st, hdr_b, data_b = self._req("POST", "/api/v2/auth/register", {
            "email": "userb@example.invalid", "password": "Test_UserB_Synth!456",
            "display_name": "User B", "account_kind": "INDIVIDUAL",
        }, {"X-Auth-Mode": "bearer"})
        self.assertEqual(st, 201)
        tok_b = hdr_b["x-session-token"]

        # 3. Cookie mutation WITHOUT CSRF header rejected (403)
        st, _, _ = self._req("POST", "/api/v2/clients", {"display_name": "NoCsrf"}, {"Cookie": ck_a})
        self.assertEqual(st, 403)

        # 4. Firm A creates client + saves return
        ba = {"Authorization": f"Bearer {tok_a}"}
        bb = {"Authorization": f"Bearer {tok_b}"}
        st, _, c_data = self._req("POST", "/api/v2/clients", {"display_name": "Aarav Test", "pan": "ABCDE1234F", "category": "INVESTOR"}, ba)
        self.assertEqual(st, 201)
        cli_a = json.loads(c_data)["client"]
        self.assertIn("***", cli_a["pan_masked"])

        st, _, r_data = self._req("POST", "/api/v2/returns", {
            "label": "Firm A Private Return", "client_id": cli_a["id"],
            "return_data": PRESETS["salaried_tech_18l"]["payload"],
        }, ba)
        self.assertEqual(st, 201)
        ret_a_id = json.loads(r_data)["saved"]["id"]

        # 5. Cross-tenant isolation: User B CANNOT read/export/delete Firm A's return or client,
        #    and Firm A CANNOT attach a return to User B's client_id!
        self.assertEqual(self._req("GET", f"/api/v2/returns/{ret_a_id}", headers=bb)[0], 404)
        self.assertEqual(self._req("DELETE", f"/api/v2/returns/{ret_a_id}", headers=bb)[0], 404)
        self.assertEqual(self._req("DELETE", f"/api/v2/clients/{cli_a['id']}", headers=bb)[0], 404)
        _, _, cli_b_raw = self._req("POST", "/api/v2/clients", {"display_name": "B Client", "category": "SALARIED"}, bb)
        cli_b_id = json.loads(cli_b_raw)["client"]["id"]
        st_x, _, _ = self._req("POST", "/api/v2/returns", {"label": "CrossAttach", "client_id": cli_b_id, "return_data": PRESETS["salaried_tech_18l"]["payload"]}, ba)
        self.assertEqual(st_x, 404)

        # 6. Draft ITR schedule export carries honest non-official label & forced-false claims
        st, _, itr_raw = self._req("GET", f"/api/v2/returns/{ret_a_id}/export?format=itr_draft", headers=ba)
        self.assertEqual(st, 200)
        itr_doc = json.loads(itr_raw)
        self.assertEqual(itr_doc["schema_status"], "DRAFT_NOT_OFFICIAL_ITD_SCHEMA")
        self.assertFalse(itr_doc["claims"]["filing_ready"])

        # 7. Audit hash chain verifies clean -> tamper test detects break!
        st, _, aud_raw = self._req("GET", "/api/v2/audit/verify", headers=ba)
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(aud_raw)["audit"]["ok"])

        tamper_conn = sqlite3.connect(self.db_path)
        tid_a = tamper_conn.execute("SELECT tenant_id FROM users WHERE email_lc = ?", ("firma@example.invalid",)).fetchone()[0]
        tamper_conn.execute("UPDATE audit_events SET detail = 'TAMPERED' WHERE tenant_id = ? AND seq = 1", (tid_a,))
        tamper_conn.commit()
        tamper_conn.close()
        st, _, aud_bad = self._req("GET", "/api/v2/audit/verify", headers=ba)
        self.assertFalse(json.loads(aud_bad)["audit"]["ok"])

        # 8. Lockout after 5 failed logins (429)
        for _ in range(5):
            st_f, _, _ = self._req("POST", "/api/v2/auth/login", {"email": "userb@example.invalid", "password": "Test_Wrong_Pass!9"})
            self.assertEqual(st_f, 401)
        st_lock, _, _ = self._req("POST", "/api/v2/auth/login", {"email": "userb@example.invalid", "password": "Test_UserB_Synth!456"})
        self.assertEqual(st_lock, 429)

        # 9. DPDP Export + Erase permanently removes Firm A
        st_exp, _, exp_raw = self._req("GET", "/api/v2/me/export", headers=ba)
        self.assertEqual(st_exp, 200)
        self.assertEqual(len(json.loads(exp_raw)["clients"]), 1)
        self.assertEqual(self._req("DELETE", "/api/v2/me/erase", headers=ba)[0], 200)
        self.assertEqual(self._req("GET", "/api/v2/clients", headers=ba)[0], 401)

    def test_v3_web_files_csp_and_no_external_urls(self) -> None:
        web = AUTOCA_DIR / "web"
        for p in list((web / "src").glob("*.js")) + [web / "styles" / "app.css", web / "index.html"]:
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn(".innerHTML", txt, msg=p.name)
            self.assertNotIn("eval(", txt, msg=p.name)
            self.assertIsNone(re.search(r"https?://", txt.replace("http://www.w3.org/2000/svg", "")), msg=p.name)
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(" style=", html.lower())
        self.assertNotIn("<style", html.lower())


if __name__ == "__main__":
    unittest.main()
