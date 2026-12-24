"""AutoCA v4 verification: monotonicity invariants, Budget 2026 buyback switch, 89(1)/FTC, DEK encryption, backup/restore & /metrics."""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry  # noqa: E402
from autoca.backend.ops_v4 import online_backup, verified_restore, verify_sqlite_and_audit  # noqa: E402
from autoca.backend.planners import generate_document_checklist  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402


class AutoCAv4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = CppEngineRegistry(size_per_period=1)
        cls.reg.warm()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.reg.close()

    def test_post_tax_income_monotonic_across_all_slab_and_surcharge_cliffs(self) -> None:
        """Guarantee zero tax cliffs pre-cess (statutory 4% cess applies after marginal relief per s.87A/FA2025)."""
        thresholds_by_reg = {
            "NEW": [400_000, 800_000, 1_200_000, 1_600_000, 2_000_000, 2_400_000, 5_000_000, 10_000_000, 20_000_000, 50_000_000],
            # OLD regime has NO statutory s.87A marginal relief at Rs 5L, only surcharge cliffs >= 50L.
            "OLD": [250_000, 1_000_000, 5_000_000, 10_000_000, 20_000_000, 50_000_000],
        }
        pool = self.reg.get("FY2025-26")
        for reg_name, std_ded in (("NEW", 75_000), ("OLD", 50_000)):
            for t in thresholds_by_reg[reg_name]:
                prev_net: Decimal | None = None
                for delta in (0, 10, 100, 1_000, 10_000, 50_000):
                    gross = Decimal(t + std_ded + delta)
                    out = pool.compute({"regime": reg_name, "employers": [{"gross_salary": f"{gross:.2f}"}]})
                    r = out["by_regime"][reg_name]
                    pre_cess_tax = Decimal(r["tax_after_rebate"]) + Decimal(r["surcharge"])
                    net = gross - pre_cess_tax
                    if prev_net is not None:
                        self.assertGreaterEqual(
                            net + Decimal("1.00"),
                            prev_net,
                            msg=f"Pre-cess tax cliff in {reg_name} near {t} delta={delta}: net={net} < prev={prev_net}",
                        )
                    prev_net = net

    def test_buyback_dual_act_switch_fy2526_vs_ty2627(self) -> None:
        req = {
            "regime": "NEW",
            "employers": [{"gross_salary": "3000000.00"}],
            "capital_gains": {"buyback_proceeds": "500000.00", "buyback_cost": "300000.00", "buyback_is_ltcg": True},
        }
        r_fy = self.reg.get("FY2025-26").compute(req)["by_regime"]["NEW"]
        r_ty = self.reg.get("TY2026-27").compute(req)["by_regime"]["NEW"]
        # FY25-26: gross Rs 5L taxed as dividend (30% slab); cost Rs 3L becomes LTCL carry-forward
        self.assertEqual(r_fy["buyback_as_dividend"], "500000.00")
        self.assertEqual(r_fy["cg_ltcl_cf_out"], "300000.00")
        # TY26-27 (Budget 2026): net Rs 2L gain treated as LTCG 112A (minus Rs 1.25L exempt = Rs 75k @ 12.5%!)
        self.assertEqual(r_ty["buyback_as_dividend"], "0.00")
        self.assertEqual(r_ty["buyback_as_cg_gain"], "200000.00")
        self.assertEqual(r_ty["cg_ltcg_112a_taxable"], "75000.00")
        self.assertLess(Decimal(r_ty["total_tax"]), Decimal(r_fy["total_tax"]))

    def test_relief_89_1_ftc_form67_and_checklist(self) -> None:
        req = {
            "regime": "NEW",
            "employers": [{"gross_salary": "2500000.00"}],
            "credits": {"relief_89_1": "25000.00", "ftc_form67": "15000.00", "tcs": "10000.00"},
        }
        base = self.reg.get("FY2025-26").compute({"regime": "NEW", "employers": [{"gross_salary": "2500000.00"}]})["by_regime"]["NEW"]
        with_rel = self.reg.get("FY2025-26").compute(req)
        rn = with_rel["by_regime"]["NEW"]
        self.assertEqual(rn["relief_89_1"], "25000.00")
        self.assertEqual(rn["ftc_form67"], "15000.00")
        self.assertEqual(Decimal(base["total_tax"]) - Decimal(rn["total_tax"]), Decimal("40000.00"))
        docs = " ".join(x["doc"] for x in generate_document_checklist(req, with_rel))
        self.assertIn("Form 10E", docs)
        self.assertIn("Form 67", docs)
        self.assertIn("27D", docs)

    def test_dek_encryption_at_rest_tamper_backup_restore_and_shred(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "live.db"
            bak = Path(tmp) / "bak.db"
            rest = Path(tmp) / "restored.db"
            st = AutoCAStoreV3(str(db), pbkdf2_iterations=1000)
            u = st.register("enc@example.invalid", "StrongEncPass!12", "Enc User", "FIRM")
            tid = u["user"]["tenant_id"]
            uid = u["user"]["id"]
            eng = self.reg.get("FY2025-26").compute(PRESETS["salaried_tech_18l"]["payload"])
            meta = st.save_return(tid, uid, "Secret Return 99", {"engine_result": eng, "ca_escalation": {"tier": "AUTO_SOLVED"}, "optimizer": {"total_identified_potential": "5000.00"}})
            rid = meta["id"]

            # Raw SQLite row MUST be encrypted (ETM1:) and NOT contain plaintext salary/label!
            raw_conn = sqlite3.connect(str(db))
            raw_val = raw_conn.execute("SELECT record_json FROM saved_returns WHERE id = ?", (rid,)).fetchone()[0]
            self.assertTrue(raw_val.startswith("ETM1:"))
            self.assertNotIn("Secret Return 99", raw_val)
            self.assertNotIn("1800000.00", raw_val)
            raw_conn.close()

            # Decrypted read works
            dec = st.get_return(tid, rid)
            self.assertEqual(dec["label"], "Secret Return 99")

            # Backup + verify + restore
            bmeta = online_backup(db, bak)
            self.assertTrue(bmeta["ok"])
            self.assertTrue(verify_sqlite_and_audit(bak)["ok"])
            rmeta = verified_restore(bak, rest, expected_sha256=bmeta["sha256"])
            self.assertTrue(rmeta["ok"])

            # Tamper 1 byte inside ciphertext (preserving valid JSON via CTR flip on label!) -> MUST fail HMAC check!
            import base64
            raw_bytes = bytearray(base64.b64decode(raw_val[5:]))
            # Flip 1 bit in the JSON label area (valid ASCII char inside label string!)
            raw_bytes[65] ^= 0x01
            bad_ct = "ETM1:" + base64.b64encode(bytes(raw_bytes)).decode("ascii")
            tconn = sqlite3.connect(str(bak))
            tconn.execute("UPDATE saved_returns SET record_json = ? WHERE id = ?", (bad_ct, rid))
            tconn.commit()
            tconn.close()
            st_bak = AutoCAStoreV3(str(bak), pbkdf2_iterations=1000)
            with self.assertRaisesRegex(ValueError, "authentication tag mismatch"):
                st_bak.get_return(tid, rid)
            st_bak.close()

            # Crypto-shred via DPDP erase + confirm live DB contains zero DEK or plaintext
            er = st.erase_tenant_account(tid, uid)
            self.assertTrue(er["crypto_shredded"])
            st.close()
            chk_conn = sqlite3.connect(str(db))
            self.assertEqual(chk_conn.execute("SELECT COUNT(*) FROM tenant_keys WHERE tenant_id = ?", (tid,)).fetchone()[0], 0)
            chk_conn.close()

    def test_prometheus_metrics_endpoint_zero_pii(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=1000)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            conn.request("GET", "/metrics")
            r = conn.getresponse()
            body = r.read().decode("utf-8")
            conn.close()
            self.assertEqual(r.status, 200)
            self.assertIn("autoca_requests_total", body)
            self.assertIn("autoca_active_deks_total", body)
            self.assertNotIn("@", body)  # zero emails/PII
        finally:
            srv.shutdown()
            srv.server_close()
            srv.registry.close()
            srv.store.close()

    def test_ops_v4_cli_and_run_py_help(self) -> None:
        import subprocess
        ops_script = REPO_ROOT / "autoca" / "backend" / "ops_v4.py"
        run_script = REPO_ROOT / "autoca" / "run.py"

        hp = subprocess.run([sys.executable, "-I", "-B", str(run_script), "--help"], capture_output=True, text=True, check=True)
        self.assertIn("--port", hp.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "cli_live.db"
            bak = Path(tmp) / "cli_bak.db"
            rest = Path(tmp) / "cli_restored.db"
            st = AutoCAStoreV3(str(db), pbkdf2_iterations=1000)
            st.register("cli@example.invalid", "Test_Cli_Synth!12", "CLI User", "INDIVIDUAL")
            st.close()

            b_out = json.loads(subprocess.run([sys.executable, "-I", "-B", str(ops_script), "backup", str(db), str(bak)], capture_output=True, text=True, check=True).stdout)
            self.assertTrue(b_out["ok"])
            v_out = json.loads(subprocess.run([sys.executable, "-I", "-B", str(ops_script), "verify", str(bak)], capture_output=True, text=True, check=True).stdout)
            self.assertTrue(v_out["ok"])
            # Seeded ten_local_demo + newly registered tenant = 2
            self.assertEqual(v_out["tenants_verified"], 2)
            r_out = json.loads(subprocess.run([sys.executable, "-I", "-B", str(ops_script), "restore", str(bak), str(rest), "--sha256", b_out["sha256"]], capture_output=True, text=True, check=True).stdout)
            self.assertTrue(r_out["ok"])
            st_r = AutoCAStoreV3(str(rest), pbkdf2_iterations=1000)
            self.assertEqual(st_r.login("cli@example.invalid", "Test_Cli_Synth!12")["user"]["email"], "cli@example.invalid")
            st_r.close()


if __name__ == "__main__":
    unittest.main()
