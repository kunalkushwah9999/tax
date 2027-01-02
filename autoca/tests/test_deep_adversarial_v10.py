"""Deep step-by-step adversarial verification suite (AutoCA v10) covering 12 complex real-world tax, GST, FIFO, concurrency & HTTP edge cases."""
from __future__ import annotations

import concurrent.futures
from decimal import Decimal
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

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.gst_engine import (  # noqa: E402
    DEMO_SUPPLIER_GSTIN,
    apply_rule_88a_itc_setoff,
    prepare_gstr1,
)
from autoca.backend.importers import parse_ais_statement, parse_broker_pnl_csv  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402


class DeepAdversarialV10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=2)
        cls.reg.warm()
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=1000)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def _compute(self, req: dict, period: str = "FY2025-26") -> dict:
        out = self.reg.get(period).compute(req)
        self.assertTrue(out["ok"], out)
        return out

    # 1. Senior (60+) & Super-Senior (80+) OLD vs NEW + 80TTB / 80D
    def test_01_senior_and_super_senior_80ttb_80d_old_vs_new(self) -> None:
        out_sr = self._compute({
            "taxpayer": {"dob": "1960-01-01", "residency": "ROR"},
            "regime": "BOTH",
            "other_sources": {"interest_savings": "15000.00", "interest_deposits": "60000.00"},
            "deductions": {"80D": "60000.00", "80D_parents": "60000.00", "parents_senior": True},
        })
        ro = out_sr["by_regime"]["OLD"]
        rn = out_sr["by_regime"]["NEW"]
        self.assertEqual(out_sr["age_category"], "SENIOR")
        self.assertEqual(ro["deductions_breakdown"]["80TTA_TTB"], "50000.00")
        self.assertEqual(ro["deductions_breakdown"]["80D"], "100000.00")
        self.assertEqual(rn["chapter_via_deductions"], "0.00")

        out_ss = self._compute({
            "taxpayer": {"dob": "1940-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "550000.00"}],  # net 5L == super-senior basic exemption
        })
        self.assertEqual(out_ss["age_category"], "SUPER_SENIOR")
        self.assertEqual(out_ss["by_regime"]["OLD"]["total_tax"], "0.00")

    # 2. FA 2025 s.87A special-rate exclusion + marginal relief
    def test_02_87a_special_rate_exclusion_and_marginal_relief(self) -> None:
        out_sr = self._compute({
            "regime": "NEW",
            "employers": [{"gross_salary": "1100000.00"}],  # taxable 10.25L
            "capital_gains": {"stcg_111a": "200000.00"},
        })
        rn = out_sr["by_regime"]["NEW"]
        # Total income = 10.25L + 2L = 12.25L (> 12L): no full 87A rebate.
        # Under reference_impl (s.87A proviso, NEEDS_VERIFICATION vs official ITD calculator when special-rate income exists):
        # slab_tax=42,500, excess=25,000 -> marginal_relief_87a=17,500; normal payable=25,000 + STCG 111A 40,000 = 65,000; cess 2,600 -> 67,600.
        self.assertEqual(rn["total_income_rounded"], "1225000.00")
        self.assertEqual(rn["rebate_87a"], "0.00")
        self.assertEqual(rn["marginal_relief_87a"], "17500.00")
        self.assertEqual(rn["special_rate_tax"], "40000.00")
        self.assertEqual(rn["total_tax"], "67600.00")

        # When TOTAL income <= 12L (10L normal + 2L STCG 111A = 12L exact):
        # Normal slab tax (40,000) rebated completely; STCG 111A 20% = 40,000 + 4% cess = 41,600 (NOT rebated!)
        out_sr_12l = self._compute({
            "regime": "NEW",
            "employers": [{"gross_salary": "1075000.00"}],  # taxable 10L
            "capital_gains": {"stcg_111a": "200000.00"},
        })
        rn12 = out_sr_12l["by_regime"]["NEW"]
        self.assertEqual(rn12["total_income_rounded"], "1200000.00")
        self.assertEqual(rn12["rebate_87a"], "40000.00")
        self.assertEqual(rn12["special_rate_tax"], "40000.00")
        self.assertEqual(rn12["total_tax"], "41600.00")

        out_mr = self._compute({
            "regime": "NEW",
            "employers": [{"gross_salary": "1275000.00"}],
            "other_sources": {"interest_deposits": "1000.00"},  # taxable 12,01,000 -> marginal relief caps tax+surcharge pre-cess at 1,000
        })
        rm = out_mr["by_regime"]["NEW"]
        self.assertEqual(Decimal(rm["tax_after_rebate"]), Decimal("1000.00"))
        self.assertEqual(Decimal(rm["total_tax"]), Decimal("1040.00"))

    # 3. NRI MUST NOT get unused basic exemption shift against 112A!
    def test_03_nri_vs_resident_112a_basic_exemption_shift(self) -> None:
        res_out = self._compute({
            "taxpayer": {"dob": "1992-05-01", "residency": "ROR"},
            "regime": "NEW",
            "capital_gains": {"ltcg_112a": "450000.00"},
        })
        nri_out = self._compute({
            "taxpayer": {"dob": "1992-05-01", "residency": "NON_RESIDENT"},
            "regime": "NEW",
            "capital_gains": {"ltcg_112a": "450000.00"},
        })
        self.assertEqual(res_out["by_regime"]["NEW"]["total_tax"], "0.00")
        # NRI: (4,50,000 - 1,25,000) * 12.5% = 40,625 + 4% cess = 42,250.00
        self.assertEqual(nri_out["by_regime"]["NEW"]["total_tax"], "42250.00")

    # 4. Surcharge 15% cap on equity CG + 50L marginal relief cliff
    def test_04_surcharge_15pct_cap_and_50l_marginal_relief(self) -> None:
        out_cap = self._compute({
            "regime": "NEW",
            "employers": [{"gross_salary": "6000000.00"}],
            "capital_gains": {"ltcg_112a": "25000000.00"},
        })
        rc = out_cap["by_regime"]["NEW"]
        self.assertGreater(Decimal(rc["surcharge"]), Decimal("0.00"))
        # Total tax on Rs 2.5Cr 112A + Rs 60L salary MUST be far below uncapped 25% surcharge on CG!
        uncapped_cg_sc = Decimal("24875000") * Decimal("0.125") * Decimal("0.25")
        capped_cg_sc = Decimal("24875000") * Decimal("0.125") * Decimal("0.15")
        self.assertLess(Decimal(rc["surcharge"]), uncapped_cg_sc)
        self.assertGreater(Decimal(rc["surcharge"]), capped_cg_sc * Decimal("0.9"))

        base_50 = self._compute({"regime": "NEW", "employers": [{"gross_salary": "5075000.00"}]})["by_regime"]["NEW"]
        over_50 = self._compute({"regime": "NEW", "employers": [{"gross_salary": "5076000.00"}]})["by_regime"]["NEW"]
        pre_diff = (Decimal(over_50["tax_after_rebate"]) + Decimal(over_50["surcharge"])) - (Decimal(base_50["tax_after_rebate"]) + Decimal(base_50["surcharge"]))
        self.assertLessEqual(pre_diff, Decimal("1000.00"))

    # 5. 44ADA cash > 5% loses ₹75L presumptive limit -> triggers 44AB audit!
    def test_05_44ada_cash_pct_triggers_44ab_audit(self) -> None:
        ok_ada = self._compute({
            "regime": "NEW",
            "business": {"ada_gross_receipts": "7000000.00", "ada_cash_receipts": "300000.00"},  # 4.2% <= 5%
        })["by_regime"]["NEW"]
        bad_ada = self._compute({
            "regime": "NEW",
            "business": {"ada_gross_receipts": "7000000.00", "ada_cash_receipts": "1000000.00"},  # 14.3% > 5%
        })["by_regime"]["NEW"]
        self.assertFalse(ok_ada["audit_44ab_required"])
        self.assertTrue(bad_ada["audit_44ab_required"])

    # 6. HP loss ₹2L cap (OLD) vs ₹0 (NEW) + VDA loss ring-fence
    def test_06_hp_loss_cap_and_vda_ringfence(self) -> None:
        hp = self._compute({
            "regime": "BOTH",
            "employers": [{"gross_salary": "1500000.00"}],
            "house_properties": [{"type": "SELF_OCCUPIED", "ownership_pct": 100, "annual_rent": "0.00", "municipal_taxes": "0.00", "interest_paid": "350000.00"}],
        })
        self.assertEqual(hp["by_regime"]["OLD"]["hp_taxable"], "-200000.00")
        self.assertEqual(hp["by_regime"]["NEW"]["hp_taxable"], "0.00")
        self.assertEqual(hp["by_regime"]["NEW"]["hp_cf_out"], "0.00")  # SOP 24(b) disallowed in NEW!

        vda = self._compute({
            "regime": "NEW",
            "capital_gains": {"vda_proceeds": "100000.00", "vda_cost": "0.00", "stcg_111a": "-50000.00"},
        })["by_regime"]["NEW"]
        self.assertEqual(vda["cg_vda_115bbh"], "100000.00")
        self.assertEqual(vda["special_rate_tax"], "30000.00")

    # 7. Pre-23-Jul-2024 Property CII=376 comparator selects INDEXED_20
    def test_07_pre_2024_property_cii376_comparator(self) -> None:
        out = self._compute({
            "taxpayer": {"dob": "1985-04-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "2000000.00"}],
            "capital_gains": {
                "pre_2024_properties": [{"sale_price": "12000000.00", "cost_actual": "5000000.00", "purchase_fy_start": 2010, "exemption_54_54ec": "0.00"}],
            },
        })["by_regime"]["NEW"]
        self.assertEqual(out["cg_prop_best_mode"], "INDEXED_20_PERCENT")
        self.assertGreater(Decimal(out["cg_prop_savings"]), Decimal("700000.00"))

    # 8. GST Rule 88A optimal allocation + B2CL exact ₹1,00,000 boundary
    def test_08_gst_rule88a_optimal_and_b2cl_boundary(self) -> None:
        so = apply_rule_88a_itc_setoff(
            Decimal("0"), Decimal("10000"), Decimal("10000"),
            Decimal("10000"), Decimal("10000"), Decimal("0"),
        )
        # Optimal IGST->SGST + CGST->CGST MUST yield Rs 0.00 cash outflow!
        self.assertEqual(so["cash_payable"]["total"], "0.00")

        g1 = prepare_gstr1(DEMO_SUPPLIER_GSTIN, [
            {"invoice_no": "EQ-1L", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": "100000.00", "gst_rate_pct": "0"},
            {"invoice_no": "GT-1L", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": "100000.01", "gst_rate_pct": "0"},
        ])
        self.assertEqual(g1["tables"]["b2cl_count"], 1)
        self.assertEqual(g1["tables"]["b2cl"][0]["invoice_no"], "GT-1L")

    # 9. Hostile FIFO: case-insensitive symbol, missing trade_date MUST NOT falsely grandfather!
    def test_09_fifo_symbol_case_and_missing_date_no_false_grandfather(self) -> None:
        tb = (
            "symbol,asset_type,trade_type,trade_date,quantity,price,stt_paid,fmv_2018_total\n"
            "infy,EQUITY,BUY,2017-01-10,10,100.00,true,5000.00\n"
            "INFY,EQUITY,SELL,2025-10-10,10,800.00,true,0.00\n"
        )
        r = parse_broker_pnl_csv(tb)
        self.assertEqual(r["lots_matched"], 1)
        self.assertEqual(r["grandfathered_112a_lots"], 1)

        tb_nodate = (
            "symbol,asset_type,trade_type,trade_date,quantity,price,stt_paid,fmv_2018_total\n"
            "TCS,EQUITY,BUY,,10,100.00,true,5000.00\n"
            "TCS,EQUITY,SELL,2025-10-10,10,800.00,true,0.00\n"
        )
        rn = parse_broker_pnl_csv(tb_nodate)
        self.assertEqual(rn["grandfathered_112a_lots"], 0)

    # 10. AIS JSON double-count check (top-level totals + entries)
    def test_10_ais_json_no_double_count_when_both_top_and_entries(self) -> None:
        ais = parse_ais_statement(json.dumps({
            "salary": "1800000.00",
            "entries": [{"code": "TDS-192", "amount": "1800000.00", "tds": "145000.00"}],
        }))
        # Catch bug if both top-level salary AND TDS-192 entry were blindly summed to 36L!
        self.assertEqual(ais["salary"], "1800000.00")
        self.assertEqual(ais["tds"], "145000.00")

    # 11. 8-thread multi-tenant concurrency + DEAD_LETTER job failure isolation
    def test_11_multitenant_8thread_concurrency_and_dead_letter(self) -> None:
        st = AutoCAStoreV3(":memory:", pbkdf2_iterations=1000)

        def _tenant_flow(idx: int) -> bool:
            u = st.register(f"t{idx}@example.invalid", f"Test_Conc_Synth!{idx}9", f"Firm {idx}", "FIRM")
            tid, uid = u["user"]["tenant_id"], u["user"]["id"]
            c = st.create_client(tid, uid, f"Cli {idx}", "ABCDE1234F", "SALARIED")
            st.update_client_status(tid, uid, c["id"], "DRAFT_COMPUTED", expected_version=1)
            st.create_task(tid, uid, f"Task {idx}", client_id=c["id"])
            return st.verify_audit_chain(tid)["ok"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(_tenant_flow, range(8)))
        self.assertTrue(all(results))

        # Job hitting DEAD_LETTER after max_attempts=2
        st.jobs.register("ALWAYS_FAIL", lambda _t, _p: (_ for _ in ()).throw(RuntimeError("boom")))
        j = st.jobs.enqueue("ten_local_demo", "ALWAYS_FAIL", {}, max_attempts=2)
        st.jobs.process_one()
        with st._lock:
            st._conn.execute("UPDATE jobs SET next_run_ms = 0 WHERE id = ?", (j["id"],))
        st.jobs.process_one()
        self.assertEqual(st.jobs.get("ten_local_demo", j["id"])["status"], "DEAD_LETTER")
        st.close()

    # 12. Hostile HTTP framing & path traversal fuzzing
    def test_12_hostile_http_framing_and_traversal(self) -> None:
        for bad_host in ("evil.example", "127.0.0.1.evil.example", "localhost.attacker.test"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.putrequest("GET", "/health", skip_host=True)
            conn.putheader("Host", bad_host)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 421, bad_host)
            conn.close()

        for bad_path in ("/%2e%2e/backend/server.py", "/..\\backend\\server.py", "/api/v2/compute"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("GET", bad_path)
            st = conn.getresponse().status
            conn.close()
            self.assertIn(st, (400, 404), bad_path)

        # Deeply nested JSON -> 422 (NOT 500!)
        deep = '{"a":' * 1200 + '1' + '}' * 1200
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/v2/compute", body=deep.encode("utf-8"), headers={"Content-Type": "application/json", "Content-Length": str(len(deep))})
        self.assertEqual(conn.getresponse().status, 422)
        conn.close()

        # DELETE with unexpected body -> 400
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("DELETE", "/api/v2/returns/ac_nope", body=b"{}", headers={"Content-Type": "application/json", "Content-Length": "2"})
        self.assertEqual(conn.getresponse().status, 400)
        conn.close()

    def test_unicode_digits_rejected_in_eri_and_kms(self) -> None:
        from autoca.backend.eri_adapter import validate_itr_preflight
        from autoca.backend.kms_envelope import KmsError, LocalEnvKekProvider

        bundle = {"engine_result": {"comparison": {"cheaper_regime": "NEW"}, "by_regime": {"NEW": {"total_income_rounded": "1000000.00", "total_tax": "50000.00"}}}}
        res_bad = validate_itr_preflight({}, bundle, {"pan": "AAAAA0000A", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "\u0967\u0968\u0969\u096a\u096b\u096c"}, allow_synthetic_pan=True)
        self.assertIn("INVALID_BANK_ACCOUNT", [b["code"] for b in res_bad["blockers"]])

        res_ok = validate_itr_preflight({}, bundle, {"pan": "AAAAA0000A", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"}, allow_synthetic_pan=True)
        self.assertNotIn("INVALID_BANK_ACCOUNT", [b["code"] for b in res_ok["blockers"]])

        kms = LocalEnvKekProvider({1: b"\x11" * 32})
        with self.assertRaises(KmsError):
            kms.unwrap_dek("KMS1:\u0967:abc", "t1")

    def test_host_port_duplicate_csv_cr_and_formula_guard(self) -> None:
        import secrets
        import socket

        # 1. Malformed Host headers with loopback prefix must return 421
        from autoca.backend.server import _host_allowed

        self.assertFalse(_host_allowed("127.0.0.1:\u0967\u0966"))
        for bad_host in (
            "127.0.0.1:evil",
            "127.0.0.1:80@evil.invalid",
            "[::1]evil",
            "127.0.0.1:99999",
            "127.0.0.1:0",
        ):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.putrequest("GET", "/health", skip_host=True)
            conn.putheader("Host", bad_host)
            conn.endheaders()
            st = conn.getresponse().status
            conn.close()
            self.assertEqual(st, 421, msg=f"Host {bad_host!r} returned {st}")

        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(
                "GET /health HTTP/1.1\r\nHost: 127.0.0.1:\u0967\u0966\r\nConnection: close\r\n\r\n".encode("utf-8")
            )
            raw_uni = sock.recv(1024)
        self.assertTrue(raw_uni.startswith(b"HTTP/1.1 400 ") or raw_uni.startswith(b"HTTP/1.1 421 "), msg=raw_uni[:120])

        # 2. Duplicate Host header must return 400
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(
                f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nHost: evil.invalid\r\nConnection: close\r\n\r\n".encode("ascii")
            )
            raw = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                raw += chunk
        self.assertTrue(raw.startswith(b"HTTP/1.1 400 "), msg=raw[:120])

        # 3. Bodyless Content-Length: 00 or +0 must return 400
        for bad_cl in ("00", "+0"):
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
                sock.sendall(
                    f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nContent-Length: {bad_cl}\r\nConnection: close\r\n\r\n".encode("ascii")
                )
                raw = sock.recv(1024)
            self.assertTrue(raw.startswith(b"HTTP/1.1 400 "), msg=f"CL {bad_cl!r}: {raw[:120]}")

        # 4. CR newline & NUL byte CSV imports return 422 (NOT 500 INTERNAL)
        for bad_csv in ("symbol,qty\nINFY,\r=1+1\n", "symbol,qty\nINFY,\x001\n"):
            body = json.dumps({"csv_text": bad_csv}).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/import/broker-csv", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            resp = conn.getresponse()
            self.assertEqual(resp.status, 422, msg=f"CSV {bad_csv!r} returned {resp.status}: {resp.read()[:120]}")
            conn.close()

        # 5. Single-client formula-prefix guard in store_v3.create_client
        st_db = AutoCAStoreV3(":memory:", pbkdf2_iterations=100)
        try:
            reg = st_db.register("p9@example.invalid", "P9#" + secrets.token_hex(6), "Owner", account_kind="CA_FIRM", workspace_name="P9 Firm")
            tid = reg["user"]["tenant_id"]
            uid = reg["user"]["id"]
            for bad_dn in ("=SUM(1+1)", "+1+1", "-1+1", "@cmd", "\t=1+1"):
                with self.assertRaises(ValueError, msg=bad_dn):
                    st_db.create_client(tid, uid, bad_dn, None, "SALARIED")
            ok_c = st_db.create_client(tid, uid, "A-Z Traders", None, "SALARIED", notes="Clean note")
            self.assertEqual(ok_c["display_name"], "A-Z Traders")
            with self.assertRaises(ValueError):
                st_db.create_client(tid, uid, "Safe Name", None, "SALARIED", notes="=HYPERLINK('http://x')")
        finally:
            st_db.close()

    def test_phase12_pdf_b64_gst_decimal_and_restore_cleanup(self) -> None:
        from pathlib import Path
        import tempfile
        from unittest import mock
        from autoca.backend import ops_v4

        # 1. Corrupted base64 PDF smuggling chars must return 422 VALIDATION_FAILED (not silent decode!)
        for bad_b64 in ("JVBERi0xLjQK!@#$", 123):
            body = json.dumps({"doc_kind": "FORM16", "pdf_base64": bad_b64}).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/import/document-pdf", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
            conn.close()
            self.assertEqual(resp.status, 422, msg=f"b64 {bad_b64!r}: {resp.status} {data}")
            self.assertIn("VALIDATION_FAILED", data)

        # 2. Invalid/non-finite GST monetary strings must fail closed with 422 (NEVER silent 0.00!)
        for bad_amt in ("NaN", "Infinity", "abc"):
            body = json.dumps({
                "supplier_gstin": DEMO_SUPPLIER_GSTIN,
                "outward_invoices": [{"invoice_no": "INV-1", "taxable_value": bad_amt, "gst_rate_pct": "18"}],
            }).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/gst/prepare-and-reconcile", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
            conn.close()
            self.assertEqual(resp.status, 422, msg=f"GST {bad_amt!r}: {resp.status} {data}")

        # 3. Failed staged restore verification must unlink temp .restore file
        with tempfile.TemporaryDirectory(prefix="td_p12_res_") as td:
            bak = Path(td) / "bak.db"
            tgt = Path(td) / "tgt.db"
            st = AutoCAStoreV3(str(bak), pbkdf2_iterations=100)
            st.close()
            calls = [0]
            real_verify = ops_v4.verify_sqlite_and_audit

            def _fail_second(p: Path):
                calls[0] += 1
                if calls[0] == 2:
                    raise RuntimeError("injected stage verify failure")
                return real_verify(p)

            with mock.patch.object(ops_v4, "verify_sqlite_and_audit", side_effect=_fail_second):
                with self.assertRaises(RuntimeError):
                    ops_v4.verified_restore(bak, tgt)
            leftovers = [p.name for p in Path(td).iterdir() if ".restore" in p.name]
            self.assertEqual(leftovers, [], msg=f"Leaked restore temp files: {leftovers}")
            self.assertFalse(tgt.exists())

    def test_phase13_nan_csv_eri_form10e_bypass_and_itru_negative(self) -> None:
        from autoca.backend.eri_adapter import validate_itr_preflight
        from autoca.backend.planners import estimate_itru_140b

        # 1. NaN / Infinity / garbage in broker CSV must raise ValueError (422), NEVER emit 'NaN'
        for bad_csv in (
            "symbol,buy_value,sell_value\nINFY,100,NaN\n",
            "symbol,buy_value,sell_value\nINFY,100,Infinity\n",
            "symbol,buy_value,sell_value\nINFY,100,sNaN\n",
        ):
            with self.assertRaises(ValueError, msg=bad_csv):
                parse_broker_pnl_csv(bad_csv)
            body = json.dumps({"csv_text": bad_csv}).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/import/broker-csv", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            self.assertEqual(conn.getresponse().status, 422)
            conn.close()

        # 2. ERI pre-flight must NEVER silently zero corrupted/comma credits & bypass Form 10E / Form 67
        bundle = {"engine_result": {"comparison": {"cheaper_regime": "NEW"}, "by_regime": {"NEW": {"total_income_rounded": "1000000.00", "total_tax": "50000.00"}}}}
        meta = {"pan": "AAAAA0000A", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"}
        for bad_cr in ({"relief_89_1": "10,000.00"}, {"relief_89_1": "NaN"}, {"ftc_form67": "abc"}):
            res = validate_itr_preflight({"credits": bad_cr}, bundle, meta, allow_synthetic_pan=True)
            self.assertIn("INVALID_CREDIT_VALUE", [b["code"] for b in res["blockers"]], msg=f"{bad_cr}: {res['blockers']}")

        ok_10e = validate_itr_preflight({"credits": {"relief_89_1": "10000.00"}}, bundle, {**meta, "form_10e_filed": True}, allow_synthetic_pan=True)
        self.assertNotIn("INVALID_CREDIT_VALUE", [b["code"] for b in ok_10e["blockers"]])
        self.assertNotIn("FORM_10E_MISSING", [b["code"] for b in ok_10e["blockers"]])

        # 3. ITR-U rejects negative tax/interest (cannot reduce liability u/s 139(8A)) & non-finite Decimal
        self.assertFalse(estimate_itru_140b(Decimal("-5000"), Decimal("0"), 6)["eligible"])
        self.assertFalse(estimate_itru_140b(Decimal("0"), Decimal("-100"), 6)["eligible"])
        with self.assertRaises(ValueError):
            estimate_itru_140b(Decimal("NaN"), Decimal("0"), 6)

    def test_phase14_kms_and_etm_strict_base64(self) -> None:
        import os
        from unittest import mock
        from autoca.backend.kms_envelope import KmsError, LocalEnvKekProvider
        from autoca.backend.store_v3 import _etm_decrypt, _etm_encrypt

        kms = LocalEnvKekProvider({1: b"\x22" * 32})
        wrapped = kms.wrap_dek(b"\x33" * 32, "ten_ok")
        self.assertEqual(kms.unwrap_dek(wrapped, "ten_ok"), b"\x33" * 32)
        for bad_wrap in ("KMS1:1:!!!", "KMS1:1:\u0967\u0968", wrapped + "!!!"):
            with self.assertRaises(KmsError, msg=bad_wrap):
                kms.unwrap_dek(bad_wrap, "ten_ok")

        with mock.patch.dict(os.environ, {"AUTOCA_MASTER_KEK_B64": "AAAA", "AUTOCA_MASTER_KEK_VERSION": "\u0967"}):
            with self.assertRaises(KmsError):
                LocalEnvKekProvider.from_env()

        enc = _etm_encrypt(b"\x44" * 32, b'{"ok":true}', b"aad")
        self.assertEqual(_etm_decrypt(b"\x44" * 32, enc, b"aad"), b'{"ok":true}')
        with self.assertRaises(ValueError):
            _etm_decrypt(b"\x44" * 32, enc + "!!!", b"aad")
        with self.assertRaises(ValueError):
            _etm_decrypt(b"\x44" * 32, "ETM1:\u0967\u0968", b"aad")

    def test_phase16_notice_escalation_pdftotext_cap_and_worker_reset(self) -> None:
        from unittest import mock
        from autoca.backend import doc_parser
        from autoca.backend.engine_pool import EngineError, _CppWorker
        from autoca.backend.intelligence import build_notice_reply_draft, triage_notice

        # 1. Indian-grouped ₹5,00,000 u/s 156 MUST trigger MANDATORY_CA & CA_HANDOFF_BRIEF!
        tr = triage_notice({"notice_type": "156", "demand_amount": "5,00,000.00"})
        self.assertTrue(tr["ca_required"])
        self.assertEqual(tr["severity"], "MANDATORY_CA")
        self.assertEqual(tr["demand_amount"], "500000.00")
        dr = build_notice_reply_draft({"notice_type": "156", "demand_amount": "5,00,000.00"})
        self.assertEqual(dr["mode"], "CA_HANDOFF_BRIEF")

        # 2. Invalid/non-finite/negative/bool demand_amount must raise ValueError (422 over HTTP)
        for bad_amt in ("NaN", "Infinity", "abc", "-100.00", True):
            with self.assertRaises(ValueError, msg=repr(bad_amt)):
                triage_notice({"notice_type": "156", "demand_amount": bad_amt})
            body = json.dumps({"notice_type": "156", "demand_amount": bad_amt}).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/notice/triage", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            self.assertEqual(conn.getresponse().status, 422, msg=repr(bad_amt))
            conn.close()

        # 3. Real capped subprocess stdout killer trips PDF_DECOMPRESSION_BOMB without hanging
        _, _, _, bombed, timed_out = doc_parser._run_pdftotext_capped(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x' * 200000)"],
            b"%PDF-1.4\n",
            max_out_bytes=65536,
            timeout_s=5.0,  # not money
        )
        self.assertTrue(bombed)
        self.assertFalse(timed_out)
        with mock.patch.object(doc_parser.shutil, "which", return_value="/usr/bin/pdftotext"), \
             mock.patch.object(doc_parser, "_run_pdftotext_capped", return_value=(-1, b"", b"", True, False)):
            ext = doc_parser.extract_text_from_pdf_bytes(b"%PDF-1.4\n%%EOF")
        self.assertFalse(ext["ok"])
        self.assertEqual(ext["code"], "PDF_DECOMPRESSION_BOMB")

        # 4. Corrupt JSON from C++ worker closes worker cleanly before raising EngineError
        import io
        w = _CppWorker(Path("/nonexistent"), Path("/nonexistent"))
        w._proc = mock.Mock()
        w._proc.poll.return_value = None
        w._proc.stdin = io.BytesIO()
        w._proc.stdout = io.BytesIO(b"{not-json\n")
        with mock.patch.object(w, "close", wraps=w.close) as spy_close:
            with self.assertRaises(EngineError):
                w.exchange(b'{"op":"PING"}')
            self.assertTrue(spy_close.called)

    def test_phase17_reconcile_ais_comma_and_nan(self) -> None:
        from autoca.backend.intelligence import reconcile_ais

        # 1. Indian-grouped ₹12,00,000.00 AIS salary vs ₹5,00,000.00 declared MUST flag MISMATCH_HIGH_RISK!
        rep = reconcile_ais({"employers": [{"gross_salary": "500000.00"}]}, {"salary": "12,00,000.00"})
        self.assertEqual(rep["overall_status"], "MISMATCH_HIGH_RISK")
        self.assertEqual(rep["high_risk_count"], 1)
        sal_row = rep["rows"][0]
        self.assertEqual(sal_row["ais_26as"], "1200000.00")
        self.assertEqual(sal_row["difference"], "-700000.00")
        self.assertEqual(sal_row["status"], "UNDER_REPORTED")

        # 2. Invalid / non-finite / negative / bool AIS values fail closed (ValueError -> 422 HTTP)
        for bad_val in ("NaN", "Infinity", "abc", "-100.00", True):
            with self.assertRaises(ValueError, msg=repr(bad_val)):
                reconcile_ais({"employers": [{"gross_salary": "500000.00"}]}, {"salary": bad_val})
            body = json.dumps({"return_data": {"employers": [{"gross_salary": "500000.00"}]}, "ais": {"salary": bad_val}}).encode("utf-8")
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", "/api/v2/ais/reconcile", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
            self.assertEqual(conn.getresponse().status, 422, msg=repr(bad_val))
            conn.close()

        # 3. Declared capital-loss (negative STCG/LTCG) remains supported without crashing
        rep_loss = reconcile_ais({"capital_gains": {"stcg_111a": "-25000.00"}}, {"stcg_111a": "0.00"})
        self.assertIn(rep_loss["overall_status"], ("CLEAN", "MISMATCH_HIGH_RISK"))

    def test_phase18_form16_metro_ais_entries_and_export_none(self) -> None:
        from autoca.backend.export_html import render_a4_report
        from autoca.backend.importers import parse_ais_statement, parse_form16_payload

        # 1. Form 16 JSON metro_city="false" MUST evaluate to False (never True inflating HRA 40% -> 50%!)
        self.assertFalse(parse_form16_payload('{"metro_city": "false"}')["employer"]["metro_city"])
        self.assertFalse(parse_form16_payload('{"metro_city": false}')["employer"]["metro_city"])
        self.assertTrue(parse_form16_payload('{"metro_city": true}')["employer"]["metro_city"])
        self.assertTrue(parse_form16_payload('{"metro_city": "yes"}')["employer"]["metro_city"])
        with self.assertRaises(ValueError):
            parse_form16_payload('{"metro_city": "maybe"}')

        # 2. AIS JSON non-list entries raises ValueError (422 HTTP, never 500 TypeError)
        with self.assertRaises(ValueError):
            parse_ais_statement('{"entries": 123}')
        body = json.dumps({"raw_text": '{"entries": 123}'}).encode("utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/v2/import/ais", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
        self.assertEqual(conn.getresponse().status, 422)
        conn.close()

        # 3. render_a4_report handles explicit None values cleanly without InvalidOperation
        html = render_a4_report({"engine_result": {"by_regime": {"NEW": {"gross_total_income": None}, "OLD": {}}}})
        self.assertIn("DRAFT", html)

    def test_blocker2_draft_itr_schema_validation_and_unsupported_block(self) -> None:
        from autoca.backend.eri_adapter import MockEriSandbox, validate_draft_itr_schedule_schema, validate_itr_preflight
        from autoca.backend.planners import build_draft_itr_schedule_json

        # Unsupported period / form explicitly blocked at preflight
        bad_bundle = {
            "engine_result": {
                "period": "FY2099-00",
                "itr_form": "ITR-5",
                "comparison": {"cheaper_regime": "NEW"},
                "by_regime": {"NEW": {"total_income_rounded": "1000000.00", "total_tax": "50000.00"}},
            }
        }
        pf_bad = validate_itr_preflight(
            {},
            bad_bundle,
            {"pan": "AAAAA0000A", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"},
            allow_synthetic_pan=True,
        )
        codes = [b["code"] for b in pf_bad["blockers"]]
        self.assertIn("UNSUPPORTED_PERIOD_SCHEMA", codes)
        self.assertIn("UNSUPPORTED_ITR_FORM", codes)

        # Build a genuine draft schedule JSON via live engine compute + builder
        eng_res = self.srv.registry.get("FY2025-26").compute(
            {"regime": "BOTH", "employers": [{"gross_salary": "1200000.00"}]}
        )
        bundle = {"engine_result": eng_res, "ca_escalation": {"tier": "AUTO", "ca_required": False}}
        draft = build_draft_itr_schedule_json({"filing": {"filing_date": "2026-07-15", "due_date": "2026-07-31"}}, bundle)
        ok_res = validate_draft_itr_schedule_schema(draft)
        self.assertTrue(ok_res["valid"], msg=ok_res)
        self.assertFalse(ok_res["claims"]["official_cbdt_schema"])
        self.assertFalse(ok_res["claims"]["filing_ready"])

        # Negative schema mutations MUST fail closed
        cases = []
        m_missing = json.loads(json.dumps(draft)); del m_missing["PartB_TTI"]; cases.append(("MISSING_SECTION", m_missing))
        m_extra = json.loads(json.dumps(draft)); m_extra["SurpriseField"] = 1; cases.append(("EXTRA_KEY", m_extra))
        m_claim = json.loads(json.dumps(draft)); m_claim["claims"]["approved"] = True; cases.append(("CLAIM_FLIP", m_claim))
        m_stat = json.loads(json.dumps(draft)); m_stat["schema_status"] = "OFFICIAL_CBDT"; cases.append(("BAD_STATUS", m_stat))
        m_nan = json.loads(json.dumps(draft)); m_nan["Schedule_S"]["gross_salary"] = "NaN"; cases.append(("NAN_MONEY", m_nan))
        m_round = json.loads(json.dumps(draft)); m_round["PartB_TTI"]["total_tax_288B"] = "12345.00"; cases.append(("ROUND_288B", m_round))
        m_form = json.loads(json.dumps(draft)); m_form["meta"]["recommended_form"] = "ITR-6"; cases.append(("BAD_FORM", m_form))
        m_per = json.loads(json.dumps(draft)); m_per["meta"]["period"] = "FY2024-25"; cases.append(("BAD_PERIOD", m_per))

        sandbox = MockEriSandbox()
        for label, bad_doc in cases:
            v = validate_draft_itr_schedule_schema(bad_doc)
            self.assertFalse(v["valid"], msg=f"{label} unexpectedly passed: {v}")
            sub = sandbox.submit_draft(bad_doc, {"preflight_ok_for_sandbox": True})
            self.assertFalse(sub["accepted"], msg=label)
            self.assertEqual(sub["status"], "SCHEMA_VALIDATION_FAILED", msg=label)

        # Valid draft + passing preflight succeeds in OFFLINE sandbox only (official_filing=False)
        sub_ok = sandbox.submit_draft(draft, {"preflight_ok_for_sandbox": True})
        self.assertTrue(sub_ok["accepted"])
        self.assertFalse(sub_ok["official_filing"])


if __name__ == "__main__":
    unittest.main()
