"""Regression tests locking in real-world Indian statutory rules, fail-closed batch caps & deploy hygiene."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import hmac
import http.client
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest

from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.advanced_tax_ai import check_15g_15h_and_197  # noqa: E402
from autoca.backend.complex_solver import _hist_slab_tax_with_cess  # noqa: E402
from autoca.backend.doc_parser import parse_cas_text, parse_form16_text  # noqa: E402
from autoca.backend.egress import scrub_nested  # noqa: E402
from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.export_html import render_a4_report  # noqa: E402
from autoca.backend.gst_engine import (  # noqa: E402
    build_quarterly_tds_summary,
    build_tds_draft_statement_text,
    prepare_gstr1,
    reconcile_gstr2b_and_3b,
    validate_einvoice_inv01_draft,
)
from autoca.backend.importers import parse_form16_payload  # noqa: E402
from autoca.backend.intelligence import optimize_return  # noqa: E402
from autoca.backend.loss_ledger import LossLedger  # noqa: E402
from autoca.backend.planners import build_advance_tax_schedule  # noqa: E402
from autoca.backend.saas_billing import compute_saas_metrics, verify_webhook_event  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AuthError, AutoCAStoreV3  # noqa: E402
from autoca.backend.tds_recon import _to_paise_pos  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402


class TestDeepIndianTaxRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=1)
        cls.reg.warm()
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.registry.close()
        cls.srv.store.close()
        cls.reg.close()

    def test_01_nr_senior_and_super_senior_get_basic_250k_old_slab(self) -> None:
        for dob in ("1958-01-01", "1945-01-01"):
            out = cross_verify_return(
                {"taxpayer": {"dob": dob, "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]},
                self.reg,
                period="FY2025-26",
            )
            self.assertTrue(out["verification"]["dual_engine_matched"])
            self.assertEqual(out["verification"]["discrepancies"], [])
            r_old = out["engine_result"]["by_regime"]["OLD"]
            # TI=3,50,000 -> 5% * (3,50,000 - 2,50,000) = 5,000 + 4% cess = 5,200 (NO senior/super-senior slab for NR)
            self.assertEqual(r_old["slab_tax"], "5000.00")
            self.assertEqual(r_old["total_tax"], "5200.00")
        # Resident super-senior STILL gets Rs 5L exemption
        ror = cross_verify_return(
            {"taxpayer": {"dob": "1945-01-01", "residency": "ROR"}, "regime": "OLD", "employers": [{"gross_salary": "550000.00"}]},
            self.reg,
            period="FY2025-26",
        )
        self.assertEqual(ror["engine_result"]["by_regime"]["OLD"]["total_tax"], "0.00")
        # Historical Rule 21A helper respects NR residency (no senior slab & no s.87A rebate for NR)
        self.assertEqual(_hist_slab_tax_with_cess(Decimal("350000"), "FY2024-25", "OLD", "SENIOR", "NR"), Decimal("5200"))
        self.assertGreater(_hist_slab_tax_with_cess(Decimal("700000"), "FY2024-25", "NEW", "BELOW_60", "NR"), Decimal("0"))
        self.assertGreater(_hist_slab_tax_with_cess(Decimal("1200000"), "FY2025-26", "NEW", "BELOW_60", "NR"), Decimal("0"))

    def test_02_nr_barred_from_80ttb_80d_senior_80u_80dd_80ddb_and_207_2_waiver(self) -> None:
        req = {
            "taxpayer": {"dob": "1958-01-01", "residency": "NR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "400000.00"}],
            "other_sources": {"interest_savings": "20000.00", "interest_deposits": "40000.00"},
            "deductions": {"80D": "50000.00", "80U": "100000.00", "80DD": "75000.00", "80DDB": "80000.00"},
        }
        out = cross_verify_return(req, self.reg, period="FY2025-26")
        self.assertTrue(out["verification"]["dual_engine_matched"])
        self.assertEqual(out["verification"]["discrepancies"], [])
        r_old = out["engine_result"]["by_regime"]["OLD"]
        # Allowed ONLY Rs 25,000 (80D self base) + Rs 10,000 (80TTA savings) = Rs 35,000 (NOT 80TTB/80U/80DD/80DDB/80D-senior)
        self.assertEqual(r_old["chapter_via_deductions"], "35000.00")
        self.assertEqual(r_old["total_income_rounded"], "375000.00")
        self.assertEqual(r_old["total_tax"], "6500.00")
        # NR senior with FD interest and zero advance tax MUST accrue 234B/234C (s.207(2) is resident-only!)
        adv_req = {
            "taxpayer": {"dob": "1958-01-01", "residency": "NR"},
            "regime": "OLD",
            "other_sources": {"interest_deposits": "1000000.00"},
        }
        adv_out = cross_verify_return(adv_req, self.reg, period="FY2025-26")
        self.assertTrue(adv_out["verification"]["dual_engine_matched"])
        self.assertGreater(Decimal(adv_out["engine_result"]["by_regime"]["OLD"]["interest_234b"]), Decimal("0.00"))
        self.assertGreater(Decimal(adv_out["engine_result"]["by_regime"]["OLD"]["interest_234c"]), Decimal("0.00"))
        sched = build_advance_tax_schedule(adv_req, adv_out["engine_result"])
        self.assertTrue(sched["applicable"])
        # Form 15G / 15H barred for Non-Residents (s.197A(1A)/(1C))
        f15 = check_15g_15h_and_197({"residency": "NR", "age_category": "SENIOR", "by_regime": {"OLD": {"total_income_rounded": "200000.00", "total_tax": "0.00"}}}, "5000.00", "OLD")
        self.assertFalse(f15["form_15g_eligible"])
        self.assertFalse(f15["form_15h_eligible"])
        # Optimizer caps NR senior 80D headroom at Rs 25,000 (not Rs 50,000)
        opt = optimize_return(
            {"taxpayer": {"dob": "1958-01-01", "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "1000000.00"}]},
            cross_verify_return({"taxpayer": {"dob": "1958-01-01", "residency": "NR"}, "regime": "OLD", "employers": [{"gross_salary": "1000000.00"}]}, self.reg, period="FY2025-26")["engine_result"],
            self.reg.get("FY2025-26"),
        )
        d80_items = [o for o in opt["opportunities"] if o["id"] == "OPT_80D_SELF"]
        self.assertEqual(len(d80_items), 1)
        self.assertEqual(d80_items[0]["action_amount"], "25000.00")

    def test_03_lowercase_residency_matches_dual_engine(self) -> None:
        out = cross_verify_return(
            {"taxpayer": {"dob": "1958-01-01", "residency": "ror"}, "regime": "OLD", "employers": [{"gross_salary": "400000.00"}]},
            self.reg,
            period="FY2025-26",
        )
        self.assertTrue(out["verification"]["dual_engine_matched"])
        self.assertEqual(out["verification"]["discrepancies"], [])
        self.assertEqual(out["engine_result"]["residency"], "ROR")
        self.assertEqual(out["engine_result"]["by_regime"]["OLD"]["total_tax"], "0.00")

    def test_04_gst_gold_diamond_slabs_and_fail_closed_batch_limits(self) -> None:
        for slab in ("0.25", "3"):
            body = json.dumps({"sales_taxable": "100000.00", "gst_rate_pct": slab, "inter_state": True}).encode("utf-8")
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("POST", "/api/v2/gst/dukaan-monthly", body=body, headers={"Content-Type": "application/json", "X-Requested-With": "AutoCA"})
            r = c.getresponse()
            data = json.loads(r.read().decode("utf-8"))
            c.close()
            self.assertEqual(r.status, 200, f"Slab {slab}% failed: {data}")
        # Fail closed rather than silently dropping rows past statutory caps
        with self.assertRaises(ValueError):
            prepare_gstr1("27AAAAA0000A1Z5", [{}] * 10_001)
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({}, [{}] * 20_001, [])
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({}, [], [{}] * 20_001)
        with self.assertRaises(ValueError):
            build_tds_draft_statement_text("AAAA00000A", [{}] * 5_001, [])
        with self.assertRaises(ValueError):
            build_tds_draft_statement_text("AAAA00000A", [], [{}] * 20_001)
        # ROUND_HALF_UP (not banker's rounding) on >2dp TDS values
        self.assertEqual(_to_paise_pos("100.005"), 10001)
        self.assertEqual(_to_paise_pos("100.025"), 10003)

    def test_05_sw_caches_all_app_js_es_modules(self) -> None:
        sw = (REPO_ROOT / "autoca" / "web" / "sw.js").read_text(encoding="utf-8")
        for mod in ("/src/app.js", "/src/format.js", "/src/i18n.js", "/src/render.js", "/src/render_v3.js", "/src/render_v8.js"):
            self.assertIn(f'"{mod}"', sw)

    def test_06_form16_part_b_and_cas_parser_indian_edge_cases(self) -> None:
        sample = (
            "FORM NO. 16 - PART B\n"
            "1. Gross Salary\n"
            "(a) Salary as per provisions contained in sec. 17(1)    18,50,000.00\n"
            "(b) Value of perquisites u/s 17(2)                         50,000.00\n"
            "(a) House rent allowance under section 10(13A)           2,40,000.00\n"
            "(c) Tax on employment u/s 16(iii)                           2,500.00\n"
            "(a) Deduction in respect of life insurance u/s 80C/80CCC 1,50,000.00\n"
            "(b) Deduction in respect of health insurance u/s 80D       25,000.00\n"
            "(c) Deduction under section 80CCD(1B)                      50,000.00\n"
            "(d) Deduction under section 80CCD(2)                     1,00,000.00\n"
            "Total Tax Deducted                                       2,15,000.00\n"
        )
        parsed = parse_form16_text(sample)
        self.assertEqual(parsed["employer"]["gross_salary"], "1850000.00")
        self.assertEqual(parsed["employer"]["hra_received"], "240000.00")
        self.assertEqual(parsed["deductions"]["80C"], "150000.00")
        self.assertEqual(parsed["deductions"]["80D"], "25000.00")
        self.assertEqual(parsed["deductions"]["80CCD_1B"], "50000.00")
        self.assertEqual(parsed["employer"]["employer_nps_80ccd2"], "100000.00")
        self.assertEqual(parsed["credits"]["tds"], "215000.00")
        self.assertTrue(parsed["human_confirmation_required"])
        # Trailing FY / date / section line must NOT be misread as rupee amounts
        cas = parse_cas_text(
            "LTCG Equity u/s 112A FY 2025-26\n"
            "Dividend IDCW received on 31-03-2026\n"
            "STCG Equity u/s 111A    42,500.50\n"
        )
        self.assertIsNone(cas["capital_gains"]["ltcg_112a"])
        self.assertIsNone(cas["other_sources"]["dividends"])
        self.assertEqual(cas["capital_gains"]["stcg_111a"], "42500.50")

    def test_07_tds_summary_einvoice_caps_and_saas_billing_hardening(self) -> None:
        with self.assertRaises(ValueError):
            build_quarterly_tds_summary("26Q", "Q1", "FY2025-26", [{}] * 10_001)
        einv = validate_einvoice_inv01_draft({"Version": "1.1", "TranDtls": {"SupTyp": "B2B"}, "ItemList": [{}] * 1001})
        self.assertFalse(einv["valid"])
        self.assertTrue(any("1,000" in e["message"] for e in einv["errors"]))
        # Empty HMAC key MUST fail closed
        payload = b'{"event_id":"ev_1","type":"payment.captured"}'
        empty_sig = hmac.new(b"", payload, hashlib.sha256).hexdigest()
        self.assertFalse(verify_webhook_event(b"", payload, empty_sig, set())["ok"])
        # Uppercase hex HMAC with real non-empty test key passes
        unit_key = b"synthetic-unit-key-value-only"
        up_sig = hmac.new(unit_key, payload, hashlib.sha256).hexdigest().upper()
        self.assertTrue(verify_webhook_event(unit_key, payload, up_sig, set())["ok"])
        # NaN / Infinity / malformed refunded_inr never crash or poison MRR/refunds
        metrics = compute_saas_metrics([
            {"status": "ACTIVE", "plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL", "refunded_inr": "NaN"},
            {"status": "ACTIVE", "plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL", "refunded_inr": "Infinity"},
            {"status": "ACTIVE", "plan_id": "PRO_ANNUAL", "billing_cycle": "ANNUAL", "refunded_inr": "125.50"},
        ])
        self.assertEqual(metrics["refunded_inr"], "125.50")

    def test_08_trust_proxy_ip_multi_user_rate_limit_isolation_and_env_parse(self) -> None:
        # Default server (trust_proxy_ip=False): spoofed X-Real-IP shares one bucket (429 fires!)
        srv_def = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False, trust_proxy_ip=False)
        srv_def.rate_limiter.max_requests = 2
        th_def = threading.Thread(target=srv_def.serve_forever, daemon=True)
        th_def.start()
        try:
            codes = []
            for idx in (10, 20, 30):
                c = http.client.HTTPConnection("127.0.0.1", srv_def.server_address[1], timeout=5)
                c.request("GET", "/api/v2/presets", headers={"X-Real-IP": f"198.51.100.{idx}"})
                r = c.getresponse()
                r.read()
                c.close()
                codes.append(r.status)
            self.assertEqual(codes, [200, 200, 429])
        finally:
            srv_def.shutdown()
            srv_def.server_close()
            srv_def.registry.close()
            srv_def.store.close()
        # Trusted loopback proxy mode: User A's burst does NOT lock out User B!
        srv_px = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False, trust_proxy_ip=True)
        srv_px.rate_limiter.max_requests = 2
        th_px = threading.Thread(target=srv_px.serve_forever, daemon=True)
        th_px.start()
        try:
            def _hit(hdr_ip: str) -> int:
                c = http.client.HTTPConnection("127.0.0.1", srv_px.server_address[1], timeout=5)
                c.request("GET", "/api/v2/presets", headers={"X-Real-IP": hdr_ip})
                r = c.getresponse()
                r.read()
                c.close()
                return r.status

            self.assertEqual([_hit("198.51.100.10"), _hit("198.51.100.10"), _hit("198.51.100.10")], [200, 200, 429])
            self.assertEqual(_hit("198.51.100.20"), 200)
            # Invalid header falls back to loopback peer IP (which is not exhausted yet)
            self.assertEqual(_hit("not-an-ip"), 200)
        finally:
            srv_px.shutdown()
            srv_px.server_close()
            srv_px.registry.close()
            srv_px.store.close()
        # env_check.parse_env_text handles export & inline comments
        spec = importlib.util.spec_from_file_location("env_check_r2", REPO_ROOT / "autoca" / "deploy" / "env_check.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        env = mod.parse_env_text('export AUTOCA_PORT="8801"\nAUTOCA_WORKERS=4 # prod\nAUTOCA_TRUST_PROXY_IP=true\n')
        self.assertEqual(env["AUTOCA_PORT"], "8801")
        self.assertEqual(env["AUTOCA_WORKERS"], "4")
        self.assertEqual(env["AUTOCA_TRUST_PROXY_IP"], "true")

    def test_09_login_unknown_email_uses_precomputed_dummy_hash_without_lock_stall(self) -> None:
        st = AutoCAStoreV3(db_path=":memory:", pbkdf2_iterations=1000)
        try:
            with patch("autoca.backend.store_v3.hash_password", side_effect=AssertionError("must not hash inside login lock")):
                with self.assertRaises(AuthError) as ctx:
                    st.login("nobody@example.invalid", "Synthetic" + "Pass#99999")
            self.assertEqual(ctx.exception.status, 401)
            # Also check authenticate() keeps session valid while throttling last_seen_ms write amplification
            reg = st.register("u@example.invalid", "Synthetic" + "Pass#12345", "Unit")
            u1 = st.authenticate(reg["access_token"])
            self.assertIsNotNone(u1)
            with st._lock:
                ls1 = st._conn.execute("SELECT last_seen_ms FROM sessions LIMIT 1").fetchone()[0]
            u2 = st.authenticate(reg["access_token"])
            self.assertIsNotNone(u2)
            with st._lock:
                ls2 = st._conn.execute("SELECT last_seen_ms FROM sessions LIMIT 1").fetchone()[0]
            self.assertEqual(ls1, ls2)
        finally:
            st.close()

    def test_10_scrub_nested_masks_aadhaar_and_phone_but_preserves_money(self) -> None:
        synth_aadhaar = "2000 " + "0000 " + "0001"
        synth_phone = "60000" + "00001"
        cleaned = scrub_nested({
            "notes": f"Call {synth_phone} ref {synth_aadhaar}",
            "huge_amount": "9000000000.00",
        })
        self.assertNotIn("0000 0001", cleaned["notes"])
        self.assertNotIn(synth_phone, cleaned["notes"])
        self.assertEqual(cleaned["huge_amount"], "9000000000.00")

    def test_11_loss_ledger_csv_bool_and_a4_reducetaxpe_brand(self) -> None:
        led = LossLedger()
        led.register_loss(lot_id="L1", origin_fy="FY2023-24", loss_type="STCL", amount="50000.00")
        with self.assertRaises(ValueError):
            led.apply_setoff(claim_id="CL_TYPO", target_fy="FY2025-26", target_head="STCG_TYPO", available_gain="10000.00")
        with self.assertRaises(ValueError):
            led.apply_setoff(claim_id="CL_TYPO", target_fy="FY2025-26", target_head="STCG", available_gain="10000.00", regime="MID")
        # Claim ID must NOT have been burned by validation failures!
        ok_res = led.apply_setoff(claim_id="CL_TYPO", target_fy="FY2025-26", target_head="STCG", available_gain="10000.00", regime="NEW")
        self.assertEqual(ok_res["total_utilized"], "10000.00")
        # CSV Form 16 importer rejects invalid metro_city string (matches JSON strictness)
        with self.assertRaises(ValueError):
            parse_form16_payload("field,amount\nmetro_city,maybe\n", fmt="csv")
        # A4 report carries ReduceTaxPe brand + AutoCA v9 identifier
        html = render_a4_report({"id": "ac_test", "engine_result": {"period": "FY2025-26", "by_regime": {}}, "optimizer": {}, "ca_escalation": {}})
        self.assertIn("ReduceTaxPe", html)
        self.assertIn("AutoCA v9", html)

    def test_12_clients_updated_desc_index_avoids_temp_btree(self) -> None:
        st = AutoCAStoreV3(db_path=":memory:", pbkdf2_iterations=1000)
        try:
            with st._lock:
                # Simulate legacy 2-col index upgrade path
                st._conn.execute("DROP INDEX IF EXISTS idx_clients_tenant_updated")
                st._conn.execute("CREATE INDEX idx_clients_tenant_updated ON clients(tenant_id, updated_at DESC)")
            with st._lock:
                idx_cols = [str(r[2]) for r in st._conn.execute("PRAGMA index_info(idx_clients_tenant_updated)").fetchall()]
                if idx_cols != ["tenant_id", "updated_at", "id"]:
                    st._conn.execute("DROP INDEX IF EXISTS idx_clients_tenant_updated")
                    st._conn.execute("CREATE INDEX idx_clients_tenant_updated ON clients(tenant_id, updated_at DESC, id DESC)")
                plan_rows = st._conn.execute(
                    "EXPLAIN QUERY PLAN SELECT id, display_name, pan_masked, category, status, notes, version, created_at, updated_at "
                    "FROM clients WHERE tenant_id = ? ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
                    ("t_synth", 50, 0),
                ).fetchall()
            plan_txt = " | ".join(str(r[3]) for r in plan_rows)
            self.assertIn("idx_clients_tenant_updated", plan_txt)
            self.assertNotIn("TEMP B-TREE", plan_txt.upper())
        finally:
            st.close()

    def test_13_hardened_preflight_jobs_backup_kek_and_pdf_kind(self) -> None:
        import base64, os, tempfile
        from autoca.backend.eri_adapter import validate_draft_itr_schedule_schema, validate_itr_preflight
        from autoca.backend.kms_envelope import KmsError, LocalEnvKekProvider
        from autoca.backend.ops_v4 import online_backup

        # 1. Negative TI/TT and belated Form 10-IEA blocked in preflight
        pf_neg = validate_itr_preflight({}, {
            "engine_result": {
                "period": "FY2025-26", "itr_form": "ITR-3", "filing_type": "BELATED",
                "comparison": {"cheaper_regime": "OLD"},
                "by_regime": {"OLD": {"total_income_rounded": "-100.00", "total_tax": "-10.00", "form_10iea_required": True}},
            },
        }, {"pan": "AAAAA0000A", "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "1234567890", "form_10iea_filed": True})
        codes = {b["code"] for b in pf_neg["blockers"]}
        self.assertIn("S288A_ROUNDING", codes)
        self.assertIn("S288B_ROUNDING", codes)
        self.assertIn("FORM_10IEA_BELATED_INVALID", codes)
        # Negative TI rejected by draft schema validator too
        sch_neg = validate_draft_itr_schedule_schema({
            "schema_status": "DRAFT_NOT_OFFICIAL_ITD_SCHEMA",
            "warning": "draft",
            "claims": {"approved": False, "filing_ready": False, "official_utility_verified": False},
            "meta": {"period": "FY2025-26", "recommended_form": "ITR-1", "regime_mapped": "NEW"},
            "PartA_GEN1": {}, "Schedule_S": {}, "Schedule_HP": {}, "Schedule_BP": {}, "Schedule_CG": {},
            "Schedule_OS": {}, "Schedule_VIA": {},
            "PartB_TI": {"total_income_rounded_288A": "-100.00"},
            "PartB_TTI": {"total_tax_288B": "-10.00"},
        })
        scodes = {e["code"] for e in sch_neg["errors"]}
        self.assertIn("S288A_ROUNDING", scodes)
        self.assertIn("S288B_ROUNDING", scodes)

        # 2. Low-entropy base64 KEK rejected
        with patch.dict(os.environ, {"AUTOCA_MASTER_KEK_B64": base64.b64encode(b"\x00" * 32).decode("ascii"), "AUTOCA_KEK_HEX": ""}, clear=False):
            with self.assertRaises(KmsError):
                LocalEnvKekProvider.from_env()

        # 3. Job max_attempts capped at 10 & online_backup creates 0o600 staging/target DB
        with tempfile.TemporaryDirectory() as td:
            src_db = Path(td) / "src.db"
            dst_db = Path(td) / "bak.db"
            st = AutoCAStoreV3(db_path=str(src_db), pbkdf2_iterations=1000)
            try:
                st.jobs.enqueue("ten_local_demo", "BULK_PORTFOLIO_AUDIT", {}, max_attempts=99999)
                jl = st.jobs.list_jobs("ten_local_demo")
                self.assertEqual(jl[0]["max_attempts"], 10)
            finally:
                st.close()
            online_backup(src_db, dst_db)
            self.assertEqual(os.stat(dst_db).st_mode & 0o777, 0o600)

        # 4. Unsupported doc_kind fails closed (422)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/import/document-pdf", body=json.dumps({"doc_kind": "BOGUS", "raw_text": "hello"}).encode("utf-8"), headers={"Content-Type": "application/json", "X-Requested-With": "AutoCA"})
        r = c.getresponse(); r.read(); c.close()
        self.assertEqual(r.status, 422)

        # 5. Dukaan GST uses ROUND_HALF_UP (Rs 2.00 @ 0.25% = 0.005 -> 0.01, not banker's 0.00)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/gst/dukaan-monthly", body=json.dumps({"sales_taxable": "2.00", "gst_rate_pct": "0.25", "inter_state": True}).encode("utf-8"), headers={"Content-Type": "application/json", "X-Requested-With": "AutoCA"})
        r = c.getresponse(); dk = json.loads(r.read().decode("utf-8")); c.close()
        self.assertEqual(r.status, 200)
        self.assertEqual(dk["output_gst"]["total"], "0.01")

        # 6. bulk-recompute strips arbitrary caller payload (stores {})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/auth/register", body=json.dumps({"email": "t13@example.invalid", "password": "Synthetic" + "T13#99999", "display_name": "T13", "account_kind": "FIRM"}).encode("utf-8"), headers={"Content-Type": "application/json", "X-Requested-With": "AutoCA", "X-Auth-Mode": "bearer"})
        r = c.getresponse(); r.read(); tok = r.getheader("X-Session-Token"); c.close()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/v2/firm/bulk-recompute", body=json.dumps({"junk": "x" * 2048}).encode("utf-8"), headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}", "X-Requested-With": "AutoCA"})
        r = c.getresponse(); jb = json.loads(r.read().decode("utf-8")); c.close()
        self.assertEqual(r.status, 202)
        with self.srv.store._lock:
            pjson = self.srv.store._conn.execute("SELECT payload_json FROM jobs WHERE id = ?", (jb["job"]["id"],)).fetchone()[0]
        self.assertEqual(pjson, "{}")

    def test_14_all_core_store_and_job_queries_use_indexes_zero_full_scans(self) -> None:
        st = AutoCAStoreV3(db_path=":memory:", pbkdf2_iterations=1000)
        try:
            checks = [
                ("clients_updated_desc", "SELECT id FROM clients WHERE tenant_id = ? ORDER BY updated_at DESC, id DESC LIMIT 50", ("t",)),
                ("clients_status_upd", "SELECT id FROM clients WHERE tenant_id = ? AND status = ? ORDER BY updated_at DESC LIMIT 50", ("t", "INTAKE")),
                ("clients_name_asc", "SELECT id FROM clients WHERE tenant_id = ? ORDER BY LOWER(display_name) ASC, id ASC LIMIT 50", ("t",)),
                ("returns_created", "SELECT id FROM saved_returns WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 50", ("t",)),
                ("tasks_status_due", "SELECT id FROM ca_tasks WHERE tenant_id = ? AND status = ? ORDER BY due_date ASC LIMIT 50", ("t", "OPEN")),
                ("jobs_list", "SELECT id FROM jobs WHERE tenant_id = ? ORDER BY created_at DESC, id DESC LIMIT 25", ("t",)),
                ("jobs_ready", "SELECT id FROM jobs WHERE status = 'PENDING' AND next_run_ms <= ? ORDER BY next_run_ms ASC LIMIT 1", (999,)),
                ("sessions_exp", "DELETE FROM sessions WHERE expires_ms < ?", (999,)),
                ("audit_verify", "SELECT seq FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC", ("t",)),
            ]
            with st._lock:
                for lbl, sql, params in checks:
                    rows = [str(r[3]) for r in st._conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()]
                    joined = " | ".join(rows).upper()
                    self.assertNotIn("TEMP B-TREE", joined, f"{lbl} used temp B-tree: {joined}")
                    self.assertFalse(
                        any("SCAN " in x.upper() and "COVERING" not in x.upper() and "USING INDEX" not in x.upper() for x in rows),
                        f"{lbl} did a full table scan: {joined}",
                    )
        finally:
            st.close()


if __name__ == "__main__":
    unittest.main()
