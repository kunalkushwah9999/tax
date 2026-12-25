"""Comprehensive unit, statutory, differential parity, fuzz, security & HTTP tests for AutoCA v2."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import http.client
import json
from pathlib import Path
import random
import re
import socket
import sys
import threading
import unittest

AUTOCA_TESTS_DIR = Path(__file__).resolve().parent
AUTOCA_DIR = AUTOCA_TESTS_DIR.parent
REPO_ROOT = AUTOCA_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEnginePool, from_return_input_v1  # noqa: E402
from autoca.backend.intelligence import optimize_return, reconcile_ais, route_ca_escalation, triage_notice  # noqa: E402
from autoca.backend.presets import PRESETS  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from integration.engine.orchestrator import Orchestrator  # noqa: E402

ZERO = Decimal("0.00")


def _d(x: str | int | Decimal) -> Decimal:
    return Decimal(str(x))


def _r288(x: Decimal) -> Decimal:
    if x <= ZERO:
        return ZERO
    rs = int(x)
    rem = rs % 10
    return Decimal(rs + (10 - rem) if rem >= 5 else rs - rem).quantize(Decimal("0.01"))


def _oracle_slab(ti: Decimal, regime: str, age_cat: str) -> Decimal:
    if regime == "NEW":
        slabs = [(400000, "0"), (800000, "0.05"), (1200000, "0.10"), (1600000, "0.15"), (2000000, "0.20"), (2400000, "0.25"), (None, "0.30")]
    elif age_cat == "SUPER_SENIOR":
        slabs = [(500000, "0"), (1000000, "0.20"), (None, "0.30")]
    elif age_cat == "SENIOR":
        slabs = [(300000, "0"), (500000, "0.05"), (1000000, "0.20"), (None, "0.30")]
    else:
        slabs = [(250000, "0"), (500000, "0.05"), (1000000, "0.20"), (None, "0.30")]
    prev = ZERO
    tax = ZERO
    for up, rate in slabs:
        if ti <= prev:
            break
        top = ti if up is None else min(ti, Decimal(up))
        slice_ = top - prev
        tax += (slice_ * Decimal(rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if up is None:
            break
        prev = Decimal(up)
    if regime == "NEW":
        if ti <= Decimal("1200000"):
            tax = ZERO
        elif tax > (ti - Decimal("1200000")):
            tax = ti - Decimal("1200000")
    else:
        if ti <= Decimal("500000"):
            tax = max(ZERO, tax - min(tax, Decimal("12500")))
    cess = (tax * Decimal("0.04")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return _r288(tax + cess)


def _oracle_age(dob: str) -> str:
    y, m, d = [int(x) for x in dob.split("-")]
    age = 2026 - y - (1 if (m, d) > (4, 1) else 0)
    if age >= 80:
        return "SUPER_SENIOR"
    if age >= 60:
        return "SENIOR"
    return "BELOW_60"


class AutoCAEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = CppEnginePool(size=2)
        assert cls.pool.warm() == 2
        cls.orch = Orchestrator(REPO_ROOT)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def _calc(self, payload: dict) -> dict:
        res = self.pool.compute(payload)
        self.assertTrue(res.get("ok"), msg=str(res))
        return res

    def test_differential_parity_with_assembler_golden_and_itr(self) -> None:
        """Exact paisa-for-paisa parity between C++20 engine and ASSEMBLER_FY2526 on M1 corpus."""
        golden = json.loads((REPO_ROOT / "taxdesk" / "golden_cases_v0.json").read_text(encoding="utf-8"))
        # Build RETURN_INPUT_V1 via coverage_matrix helper
        from integration.engine.coverage_matrix import map_itr_case_to_return_input
        from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case

        checked = 0
        for case in golden["cases"]:
            ri = from_golden_case(case)
            py_res = self.orch.compute(ri)
            if py_res.get("status") != "CALCULATED_UNAPPROVED":
                continue
            cpp_res = self._calc(from_return_input_v1(ri))
            for reg in ("NEW", "OLD"):
                py_reg = py_res["by_regime"].get(reg)
                if py_reg is None or py_reg["status"] != "CALCULATED_UNAPPROVED":
                    continue
                self.assertEqual(
                    cpp_res["by_regime"][reg]["total_tax"],
                    py_reg["total_tax"],
                    msg=f"Mismatch on {case.get('case_id', case.get('id'))} ({reg})",
                )
                self.assertEqual(
                    cpp_res["by_regime"][reg]["total_income_rounded"],
                    py_reg["total_income_rounded"],
                    msg=f"TI mismatch on {case.get('case_id', case.get('id'))} ({reg})",
                )
                checked += 1
        self.assertGreaterEqual(checked, 25)

        itr = json.loads((REPO_ROOT / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json").read_text(encoding="utf-8"))
        itr_checked = 0
        for case in itr["cases"]:
            ri = map_itr_case_to_return_input(case)
            py_res = self.orch.compute(ri)
            if py_res.get("status") != "CALCULATED_UNAPPROVED":
                continue
            cpp_res = self._calc(from_return_input_v1(ri))
            for reg in ("NEW", "OLD"):
                py_reg = py_res["by_regime"].get(reg)
                if py_reg is None or py_reg["status"] != "CALCULATED_UNAPPROVED":
                    continue
                self.assertEqual(
                    cpp_res["by_regime"][reg]["total_tax"],
                    py_reg["total_tax"],
                    msg=f"ITR mismatch on {case.get('case_id', case.get('id'))} ({reg})",
                )
                itr_checked += 1
        self.assertGreaterEqual(itr_checked, 4)

    def test_randomized_500_cases_vs_python_decimal_oracle(self) -> None:
        """Fuzz 500 random salaried+interest+deduction returns against independent Decimal oracle."""
        rng = random.Random(20261223)
        for _ in range(500):
            dob_y = rng.choice([1944, 1946, 1965, 1966, 1985, 1995])
            dob_m = rng.choice([1, 4, 7, 12])
            dob_d = rng.choice([1, 2, 15])
            dob = f"{dob_y:04d}-{dob_m:02d}-{dob_d:02d}"
            age_cat = _oracle_age(dob)
            gross = rng.randint(0, 4_800_000)
            sav = rng.randint(0, 60_000)
            fd = rng.randint(0, 120_000)
            c80 = rng.randint(0, 200_000)
            d80 = rng.randint(0, 60_000)
            nps1b = rng.randint(0, 70_000)
            req = {
                "taxpayer": {"dob": dob, "residency": "ROR"},
                "regime": "BOTH",
                "employers": [{"gross_salary": f"{gross}.00"}],
                "other_sources": {"interest_savings": f"{sav}.00", "interest_deposits": f"{fd}.00"},
                "deductions": {"80C": f"{c80}.00", "80D": f"{d80}.00", "80CCD_1B": f"{nps1b}.00"},
            }
            out = self._calc(req)
            # NEW
            sal_n = max(ZERO, _d(gross) - min(_d(gross), _d(75000)))
            ti_n = _r288(sal_n + _d(sav) + _d(fd))
            self.assertEqual(out["by_regime"]["NEW"]["total_tax"], f"{_oracle_slab(ti_n, 'NEW', age_cat):.2f}")
            # OLD
            sal_o = max(ZERO, _d(gross) - min(_d(gross), _d(50000)))
            gti_o = sal_o + _d(sav) + _d(fd)
            d_cap = 50000 if age_cat != "BELOW_60" else 25000
            tt_ded = min(sav + fd, 50000) if age_cat != "BELOW_60" else min(sav, 10000)
            via_o = min(gti_o, _d(min(c80, 150000) + min(d80, d_cap) + min(nps1b, 50000) + tt_ded))
            ti_o = _r288(max(ZERO, gti_o - via_o))
            self.assertEqual(out["by_regime"]["OLD"]["total_tax"], f"{_oracle_slab(ti_o, 'OLD', age_cat):.2f}")

    def test_finance_act_2025_87a_special_rate_exclusion(self) -> None:
        r = self._calc({
            "taxpayer": {"dob": "1995-01-01", "residency": "ROR"},
            "regime": "NEW",
            "employers": [{"gross_salary": "1075000.00"}],
            "capital_gains": {"stcg_111a": "100000.00"},
        })["by_regime"]["NEW"]
        self.assertEqual(r["slab_tax"], "40000.00")
        self.assertEqual(r["rebate_87a"], "40000.00")
        self.assertEqual(r["tax_111a"], "20000.00")
        self.assertEqual(r["cess"], "800.00")
        self.assertEqual(r["total_tax"], "20800.00")

    def test_surcharge_marginal_relief_and_15pct_cap_proviso(self) -> None:
        # 1. Marginal relief right above 50L: TI = 50,10,000 -> tax@50L=10,80,000 + excess 10,000 = 10,90,000 + 4% cess = 11,33,600
        r50 = self._calc({"regime": "NEW", "employers": [{"gross_salary": "5085000.00"}]})["by_regime"]["NEW"]
        self.assertEqual(r50["total_income_rounded"], "5010000.00")
        self.assertEqual(r50["total_tax"], "1133600.00")
        self.assertGreater(_d(r50["marginal_relief_surcharge"]), ZERO)

        # 2. 6 Cr salary: NEW caps surcharge at 25%, OLD charges 37%
        r6 = self._calc({"regime": "BOTH", "employers": [{"gross_salary": "60075000.00"}]})
        self.assertEqual(r6["by_regime"]["NEW"]["surcharge_bracket_bps"], 2500)
        self.assertEqual(r6["by_regime"]["OLD"]["surcharge_bracket_bps"], 3700)
        self.assertGreater(_d(r6["by_regime"]["OLD"]["surcharge"]), _d(r6["by_regime"]["NEW"]["surcharge"]))

        # 3. Proviso: 1.8 Cr normal + 1 Cr LTCG 112A => total 2.8 Cr (>2Cr!), yet surcharge stays CAPPED at 15% on BOTH!
        r_prov = self._calc({
            "regime": "NEW",
            "employers": [{"gross_salary": "18075000.00"}],
            "capital_gains": {"ltcg_112a": "10125000.00"},
        })["by_regime"]["NEW"]
        expected_base = _d(r_prov["tax_after_rebate"])
        expected_sc_15 = (expected_base * Decimal("0.15")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self.assertEqual(r_prov["surcharge"], f"{expected_sc_15:.2f}")

    def test_pre2024_property_indexation_cii_376_comparator(self) -> None:
        # Bought FY 2010-11 (CII=167) for Rs 50L, sold FY 2025-26 (CII=376) for Rs 1.2Cr
        # Indexed cost = floor(50L * 376 / 167) = 1,12,57,485.02 -> gain 7,42,514.98 @ 20% = 1,48,503
        # Unindexed gain = 70L @ 12.5% = 8,75,000 -> indexed saves ~7.26L!
        r = self._calc({
            "regime": "NEW",
            "capital_gains": {
                "pre_2024_properties": [{"sale_price": "12000000.00", "cost_actual": "5000000.00", "purchase_fy_start": 2010}]
            },
        })["by_regime"]["NEW"]
        self.assertEqual(r["cg_prop_best_mode"], "INDEXED_20_PERCENT")
        self.assertEqual(r["cg_prop_no_index_tax"], "875000.00")
        self.assertGreater(_d(r["cg_prop_savings"]), Decimal("700000.00"))

        # Bought FY 2022-23 (CII=331) for Rs 80L, sold Rs 1.8Cr -> 12.5% unindexed wins!
        r2 = self._calc({
            "regime": "NEW",
            "capital_gains": {
                "pre_2024_properties": [{"sale_price": "18000000.00", "cost_actual": "8000000.00", "purchase_fy_start": 2022}]
            },
        })["by_regime"]["NEW"]
        self.assertEqual(r2["cg_prop_best_mode"], "NO_INDEX_12_5_PERCENT")

    def test_vda_loss_blocked_and_cg_loss_preserves_125k(self) -> None:
        r = self._calc({
            "regime": "NEW",
            "capital_gains": {"stcg_111a": "-100000.00", "ltcg_112a": "225000.00", "vda_proceeds": "50000.00", "vda_cost": "120000.00"},
        })["by_regime"]["NEW"]
        self.assertEqual(r["cg_vda_115bbh"], "0.00")
        self.assertEqual(r["tax_vda_115bbh"], "0.00")
        # 112A raw = 2,25,000 -> excess over 1.25L is 1,00,000 -> STCL 1,00,000 wipes out excess, leaving 1.25L tax-free base!
        self.assertEqual(r["cg_ltcg_112a_taxable"], "0.00")
        self.assertEqual(r["cg_stcl_cf_out"], "0.00")

    def test_presumptive_44ad_44ada_fno_and_speculative(self) -> None:
        out = self._calc({
            "regime": "BOTH",
            "employers": [{"gross_salary": "1000000.00"}],
            "business": {
                "ad_digital_turnover": "10000000.00",
                "ad_cash_turnover": "0.00",
                "ada_gross_receipts": "5000000.00",
                "fno_net_profit": "-200000.00",
                "fno_turnover": "15000000.00",
                "speculative_net_profit": "-50000.00",
            },
        })
        rn = out["by_regime"]["NEW"]
        self.assertEqual(rn["biz_44ad"], "600000.00")
        self.assertEqual(rn["biz_44ada"], "2500000.00")
        self.assertEqual(rn["spec_cf_out"], "50000.00")
        self.assertEqual(out["itr_form"], "ITR-3")

        # Pure F&O loss with salary only: CANNOT reduce salary u/s 71(2A)!
        fno_only = self._calc({
            "regime": "NEW",
            "employers": [{"gross_salary": "1575000.00"}],
            "business": {"fno_net_profit": "-300000.00", "fno_turnover": "2000000.00"},
        })["by_regime"]["NEW"]
        self.assertEqual(fno_only["salary_net"], "1500000.00")
        self.assertEqual(fno_only["total_income_rounded"], "1500000.00")
        self.assertEqual(fno_only["biz_cf_out"], "300000.00")

    def test_agri_partial_integration_threshold(self) -> None:
        r_no = self._calc({"regime": "NEW", "employers": [{"gross_salary": "1575000.00"}], "other_sources": {"agricultural_income": "5000.00"}})["by_regime"]["NEW"]
        r_yes = self._calc({"regime": "NEW", "employers": [{"gross_salary": "1575000.00"}], "other_sources": {"agricultural_income": "300000.00"}})["by_regime"]["NEW"]
        self.assertFalse(r_no["agri_integrated"])
        self.assertTrue(r_yes["agri_integrated"])
        self.assertGreater(_d(r_yes["slab_tax"]), _d(r_no["slab_tax"]))

    def test_compliance_234_and_senior_waiver_and_r16_belated(self) -> None:
        # Late filer with unpaid tax -> 234A + 234B + 234C + 234F > 0 and R16 suppresses recommendation
        late = self._calc({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "BOTH",
            "filing": {"return_type": "BELATED", "filing_date": "2026-10-15", "due_date": "2026-07-31"},
            "employers": [{"gross_salary": "2000000.00"}],
            "brought_forward_losses": {"stcl": "100000.00", "filed_within_due_date": False},
        })
        self.assertTrue(late["comparison"]["recommendation_suppressed"])
        self.assertEqual(late["comparison"]["suppression_reason"], "BELATED_REGIME_CHOICE_NEEDS_CA")
        rn = late["by_regime"]["NEW"]
        self.assertGreater(_d(rn["interest_234a"]), ZERO)
        self.assertGreater(_d(rn["interest_234b"]), ZERO)
        self.assertEqual(rn["fee_234f"], "5000.00")
        self.assertTrue(rn["bfla_blocked_belated"])

        # Senior citizen without business income -> exempt from 234B/234C!
        sen = self._calc({
            "taxpayer": {"dob": "1960-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-20", "due_date": "2026-07-31"},
            "other_sources": {"interest_deposits": "1800000.00"},
        })["by_regime"]["NEW"]
        self.assertEqual(sen["interest_234b"], "0.00")
        self.assertEqual(sen["interest_234c"], "0.00")

    def test_intelligence_optimizer_ais_notice_and_escalation(self) -> None:
        sal_p = PRESETS["salaried_tech_18l"]["payload"]
        res = self._calc(sal_p)
        opt = optimize_return(sal_p, res, self.pool)
        self.assertGreater(_d(opt["total_identified_potential"]), ZERO)
        ids = {o["id"] for o in opt["opportunities"]}
        self.assertIn("OPT_80CCD2_NEW", ids)
        self.assertIn("OPT_80C", ids)
        self.assertEqual(route_ca_escalation(sal_p, res)["tier"], "AUTO_SOLVED")

        ais = reconcile_ais(sal_p, PRESETS["salaried_tech_18l"]["demo_ais"])
        self.assertEqual(ais["overall_status"], "MISMATCH_HIGH_RISK")
        self.assertGreaterEqual(ais["high_risk_count"], 2)

        self.assertFalse(triage_notice({"notice_type": "143(1)", "demand_amount": "15000.00"})["ca_required"])
        self.assertTrue(triage_notice({"notice_type": "143(1)", "demand_amount": "250000.00"})["ca_required"])
        self.assertTrue(triage_notice({"notice_type": "148", "demand_amount": "0.00"})["ca_required"])

        comp_p = PRESETS["complex_ca_escalation"]["payload"]
        esc_c = route_ca_escalation(comp_p, self._calc(comp_p))
        self.assertEqual(esc_c["tier"], "HUMAN_CA_REQUIRED")
        self.assertTrue(esc_c["ca_required"])

        # R16 belated return MUST suppress OLD deduction recommendations
        bel_p = dict(sal_p, filing={"return_type": "BELATED", "filing_date": "2026-10-15", "due_date": "2026-07-31"})
        bel_opt = optimize_return(bel_p, self._calc(bel_p), self.pool)
        bel_ids = {o["id"] for o in bel_opt["opportunities"]}
        self.assertNotIn("OPT_80C", bel_ids)
        self.assertNotIn("OPT_80CCD1B", bel_ids)

    def test_web_static_csp_hygiene(self) -> None:
        web = AUTOCA_DIR / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertIn("script-src 'self'", html)
        self.assertIn("style-src 'self'", html)
        self.assertNotIn("<style", html.lower())
        self.assertNotIn(" style=", html.lower())
        self.assertIsNone(re.search(r"\bon[a-z]+\s*=", html, re.I))
        for p in list((web / "src").glob("*.js")) + [web / "styles" / "app.css", web / "index.html"]:
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn(".innerHTML", txt, msg=p.name)
            self.assertNotIn("eval(", txt, msg=p.name)
            self.assertIsNone(re.search(r"https?://", txt.replace("http://www.w3.org/2000/svg", "")), msg=p.name)


class AutoCAHttpAndSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.pool.close()
        cls.srv.store.close()

    def _raw_send(self, raw_bytes: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(raw_bytes)
            chunks = []
            while True:
                data = s.recv(4096)
                if not data:
                    break
                chunks.append(data)
            return b"".join(chunks)

    def test_full_api_lifecycle_xss_escape_and_dpdp_delete(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/ready")
            r = conn.getresponse()
            self.assertEqual(r.status, 200)
            self.assertEqual(json.loads(r.read())["cpp_engine"], "up")

            conn.request("GET", "/")
            r = conn.getresponse()
            self.assertEqual(r.status, 200)
            self.assertIn("script-src 'self'", r.getheader("Content-Security-Policy", ""))
            r.read()

            # Save return with XSS attempt in label
            xss_label = "<script>alert(1)</script> Demo"
            body = json.dumps({"label": xss_label, "return_data": PRESETS["hni_surcharge_property"]["payload"]})
            conn.request("POST", "/api/v2/returns", body=body, headers={"Content-Type": "application/json"})
            r = conn.getresponse()
            self.assertEqual(r.status, 201)
            rid = json.loads(r.read())["saved"]["id"]

            # Export A4 HTML -> verify XSS escaped!
            conn.request("GET", f"/api/v2/returns/{rid}/export?format=html")
            r = conn.getresponse()
            self.assertEqual(r.status, 200)
            html = r.read().decode("utf-8")
            self.assertNotIn("<script>alert(1)</script>", html)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
            self.assertIn("CALCULATED_UNAPPROVED", html)

            # Delete (DPDP) -> subsequent GET 404
            conn.request("DELETE", f"/api/v2/returns/{rid}")
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 204)
            conn.request("GET", f"/api/v2/returns/{rid}")
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 404)
            conn.close()
        finally:
            conn.close()

    def test_http_and_json_edge_hardening(self) -> None:
        # Duplicate JSON key rejected
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/v2/compute", body='{"regime":"NEW","regime":"OLD"}', headers={"Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 422)
        conn.close()

        # Raw float literal rejected
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/v2/compute", body='{"employers":[{"gross_salary":123.45}]}', headers={"Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 422)
        conn.close()

        # Path traversal -> 404
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/../backend/server.py")
        self.assertEqual(conn.getresponse().status, 404)
        conn.close()

        # Transfer-Encoding + Content-Length CL.TE smuggling -> MUST be rejected explicitly with 400
        resp_te = self._raw_send(b"POST /api/v2/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nTransfer-Encoding: chunked\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        self.assertIn(b"400 ", resp_te[:32])

        # Duplicate Content-Length -> 400
        resp_cl = self._raw_send(b"POST /api/v2/compute HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 2\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
        self.assertIn(b"400 ", resp_cl[:32])

        # Header overflow -> 431
        big_hdr = b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Pad: " + (b"A" * 20000) + b"\r\n\r\n"
        resp_431 = self._raw_send(big_hdr)
        self.assertIn(b"431 ", resp_431[:32])


if __name__ == "__main__":
    unittest.main()
