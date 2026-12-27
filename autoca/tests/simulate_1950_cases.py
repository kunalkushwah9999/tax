"""Autonomous 1,950-case real-HTTP simulation, fuzzing, concurrency & security harness (Phase 23).

Submits 1,950 deterministic synthetic cases across all 11 Phase 14 categories against an
isolated ephemeral AutoCA HTTP server (127.0.0.1:0, :memory: SQLite), independently verifying
every output via Path B v1/v2, LossLedger, TDS reconciler, AuthZ invariants & strict HTTP status checks.

Emits structured JSON report to --out-json (never contains real PAN/Aadhaar/bank details).
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
from decimal import Decimal
import http.client
import json
from pathlib import Path
import random
import secrets
import sys
import threading
import time
import tracemalloc
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.loss_ledger import LossLedger  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.tds_recon import reconcile_tax_credits  # noqa: E402

SYNTH_PAN = "ABCPZ" + "1234F"
SYNTH_TAN_1 = "BLRA" + "12345B"
SYNTH_TAN_2 = "MUMB" + "54321C"


def _http_req(
    port: int,
    method: str,
    path: str,
    body: Any = None,
    *,
    raw_bytes: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,  # not money
) -> tuple[int, dict[str, str], str, float]:  # not money
    hdrs = dict(headers or {})
    if raw_bytes is not None:
        data = raw_bytes
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
    else:
        data = b""
    if data:
        hdrs["Content-Length"] = str(len(data))
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        txt = resp.read().decode("utf-8", errors="replace")
        rh = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, rh, txt, (time.perf_counter() - t0) * 1000.0  # not money
    finally:
        conn.close()


def _pct(vals: list[float], p: float) -> float:  # not money
    if not vals:
        return 0.0  # not money
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(len(s) * p))], 3)


def run_simulation(seed: int = 20261224, out_json: Path | None = None) -> dict[str, Any]:
    rng = random.Random(seed)
    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=4, pbkdf2_iterations=500)
    # Raise per-IP sliding window limit ONLY on the disposable in-process test harness
    # so 1,950 sequential localhost probes test engine logic rather than hitting 600r/min throttle.
    # (Rate-limiter itself is tested separately in dedicated security tests.)
    srv.rate_limiter.max_requests = 50_000
    port = srv.server_address[1]
    thr = threading.Thread(target=srv.serve_forever, daemon=True)
    thr.start()

    cat_stats: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, Any]] = []
    all_latencies: list[float] = []  # not money

    def _rec(cat: str, case_id: str, ok: bool, lat_ms: float = 0.0, detail: str = "", req_sample: Any = None, actual_sample: Any = None) -> None:  # not money
        st = cat_stats.setdefault(cat, {"total": 0, "passed": 0, "failed": 0, "lat_ms": []})
        st["total"] += 1
        if lat_ms > 0:
            st["lat_ms"].append(lat_ms)
            all_latencies.append(lat_ms)
        if ok:
            st["passed"] += 1
        else:
            st["failed"] += 1
            if len(findings) < 60:
                findings.append({
                    "category": cat,
                    "case_id": case_id,
                    "detail": detail[:400],
                    "request": str(req_sample)[:300] if req_sample is not None else "",
                    "actual": str(actual_sample)[:300] if actual_sample is not None else "",
                })

    def _check_verified_response(cat: str, cid: str, req: dict[str, Any], period: str, use_dag: bool = False) -> None:
        path = "/api/v2/dag/execute" if use_dag else "/api/v2/compute/verified"
        body = {"period": period, "return_data": req}
        st, _, txt, ms = _http_req(port, "POST", path, body)
        try:
            doc = json.loads(txt)
        except Exception:
            _rec(cat, cid, False, ms, f"HTTP {st} non-JSON response", body, txt[:200])
            return
        if st != 200:
            _rec(cat, cid, False, ms, f"Expected HTTP 200, got {st}: {doc.get('error') or doc.get('message')}", body, doc)
            return
        claims = doc.get("claims") or {}
        if claims.get("independent_ca_approved") is not False or claims.get("approved") is not False or claims.get("filing_ready") is not False:
            _rec(cat, cid, False, ms, "HONESTY_GATE_BREACH: claim flag flipped True", body, claims)
            return
        ver = doc.get("verification") or {}
        if ver.get("discrepancies"):
            _rec(cat, cid, False, ms, f"CROSS_ENGINE_DISCREPANCY: {ver['discrepancies'][:3]}", body, ver)
            return
        if doc.get("case_state") == "VERIFICATION_FAILED":
            _rec(cat, cid, False, ms, "VERIFICATION_FAILED", body, doc.get("escalation"))
            return
        if not ver.get("dual_engine_matched") and doc.get("case_state") != "CA_REVIEW_REQUIRED":
            _rec(cat, cid, False, ms, f"Unexpected unverified state={doc.get('case_state')} status={ver.get('status')}", body, ver)
            return
        # Check no NaN / Infinity leaked in text
        if "NaN" in txt or "Infinity" in txt:
            _rec(cat, cid, False, ms, "NON_FINITE_LEAK in JSON output", body, txt[:200])
            return
        _rec(cat, cid, True, ms)

    tracemalloc.start()
    wall_t0 = time.perf_counter()
    try:
        # 1. Basic valid cases (200)
        for i in range(200):
            per = rng.choice(["FY2025-26", "TY2026-27"])
            reg_m = rng.choice(["NEW", "OLD", "BOTH"])
            gross = rng.choice([0, 250000, 400000, 750000, 1200000, 1275000, 1800000, 3500000, 7500000, 15000000, 60000000])
            req = {
                "taxpayer": {
                    "dob": rng.choice(["2002-05-10", "1992-08-15", "1966-03-31", "1966-04-01", "1946-03-31"]),
                    "residency": rng.choice(["ROR", "RNOR", "NON_RESIDENT"]),
                },
                "regime": reg_m,
                "employers": [{"gross_salary": f"{gross}.00"}],
                "other_sources": {"interest_savings": f"{rng.choice([0, 5000, 15000])}.00"},
            }
            _check_verified_response("basic_valid", f"BAS-{i:03d}", req, per)

        # 2. Multi-income cases (200) via DAG
        for i in range(200):
            per = rng.choice(["FY2025-26", "TY2026-27"])
            n_emp = rng.randint(1, 3)
            emps = [
                {
                    "gross_salary": f"{rng.randint(2, 30) * 100000}.00",
                    "basic_plus_da": f"{rng.randint(1, 15) * 100000}.00",
                    "hra_received": f"{rng.choice([0, 120000, 300000])}.00",
                    "rent_paid": f"{rng.choice([0, 180000, 420000])}.00",
                    "metro_city": rng.choice([True, False]),
                    "professional_tax": f"{rng.choice([0, 1200, 2500])}.00",
                    "employer_nps_80ccd2": f"{rng.choice([0, 30000, 80000])}.00",
                    "employer_type": rng.choice(["PRIVATE", "CENTRAL_GOVT", "STATE_GOVT"]),
                }
                for _ in range(n_emp)
            ]
            hps = (
                [{"type": rng.choice(["SELF_OCCUPIED", "LET_OUT"]), "ownership_pct": rng.choice([50, 100]), "annual_rent": f"{rng.choice([0, 240000, 600000])}.00", "municipal_taxes": f"{rng.choice([0, 12000])}.00", "interest_paid": f"{rng.choice([0, 150000, 250000])}.00"}]
                for _ in range(rng.randint(0, 2))
            )
            req = {
                "taxpayer": {"dob": rng.choice(["1990-01-01", "1964-02-02"]), "residency": rng.choice(["ROR", "NON_RESIDENT"])},
                "regime": "BOTH",
                "employers": emps,
                "house_properties": list(hps),
                "business": {
                    "ad_digital_turnover": f"{rng.choice([0, 4000000, 12000000])}.00",
                    "ad_cash_turnover": f"{rng.choice([0, 200000])}.00",
                    "ada_gross_receipts": f"{rng.choice([0, 2500000])}.00",
                },
                "other_sources": {
                    "interest_savings": f"{rng.randint(0, 40) * 1000}.00",
                    "interest_deposits": f"{rng.randint(0, 120) * 1000}.00",
                    "dividends": f"{rng.choice([0, 50000, 600000])}.00",
                    "family_pension": f"{rng.choice([0, 30000, 90000])}.00",
                },
            }
            _check_verified_response("multi_income", f"MUL-{i:03d}", req, per, use_dag=True)

        # 3. Document reconciliation cases (200)
        for i in range(200):
            mode = i % 4
            if mode == 0:
                sal = rng.randint(5, 30) * 100000
                ais_sal = sal + rng.choice([0, 250000])
                body = {"return_data": {"employers": [{"gross_salary": f"{sal}.00"}]}, "ais": {"salary": f"{ais_sal}.00"}}
                st, _, txt, ms = _http_req(port, "POST", "/api/v2/ais/reconcile", body)
                doc = json.loads(txt)
                exp = "MISMATCH_HIGH_RISK" if ais_sal != sal else "CLEAN"
                ok = st == 200 and doc["ais_report"]["overall_status"] == exp
                _rec("doc_reconciliation", f"DOC-{i:03d}", ok, ms, f"AIS exp={exp}", body, doc)
            elif mode == 1:
                amt = rng.randint(1000, 200000)
                claimed = [{"deductor_tan": SYNTH_TAN_1, "pan": SYNTH_PAN, "section": "192", "period": "FY2025-26", "cert_no": f"C{i}", "amount": f"{amt}.00"}]
                if i % 8 == 1:
                    claimed.append(dict(claimed[0]))  # exact duplicate
                auth = list(claimed[:1]) if i % 16 != 5 else []
                rep = reconcile_tax_credits(taxpayer_pan=SYNTH_PAN, period="FY2025-26", claimed_records=claimed, authoritative_records=auth)
                ok = (rep["confirmed_credit_total"] == f"{amt}.00" if auth else rep["confirmed_credit_total"] == "0.00") and not rep["claims"]["unmatched_credits_auto_confirmed"]
                _rec("doc_reconciliation", f"DOC-{i:03d}", ok, 0.0, "TDS recon mismatch", claimed, rep)  # not money
            elif mode == 2:
                # Form 16 PDF text extraction with missing TDS -> MUST stay None (never zeroed!)
                gross_v = f"{rng.randint(4, 25) * 100000}.00"
                st, _, txt, ms = _http_req(port, "POST", "/api/v2/import/document-pdf", {"doc_kind": "FORM16", "raw_text": f"Gross Salary {gross_v}"})
                doc = json.loads(txt)
                ok = st == 200 and doc["imported"]["employer"]["gross_salary"] == gross_v and doc["imported"]["credits"]["tds"] is None and doc["imported"]["human_confirmation_required"] is True
                _rec("doc_reconciliation", f"DOC-{i:03d}", ok, ms, "Form 16 non-zeroing violated", gross_v, doc)
            else:
                # Bank CSV interest scan with false-positive words
                sav = rng.randint(100, 50000)
                csv_txt = f"date,description,credit,debit\n2025-07-01,MAINTENANCE INTERNAL,{sav}.00,0.00\n2025-07-02,SAVINGS BANK INTEREST,{sav}.00,0.00\n"
                st, _, txt, ms = _http_req(port, "POST", "/api/v2/import/bank-interest", {"csv_text": csv_txt})
                doc = json.loads(txt)
                ok = st == 200 and doc["imported"]["interest_savings"] == f"{sav}.00"
                _rec("doc_reconciliation", f"DOC-{i:03d}", ok, ms, "Bank interest scan mismatch", csv_txt, doc)

        # 4. Deduction & exemption cases (150)
        for i in range(150):
            req = {
                "taxpayer": {"dob": rng.choice(["1995-01-01", "1960-01-01", "1940-01-01"]), "residency": "ROR"},
                "regime": "BOTH",
                "employers": [{"gross_salary": f"{rng.choice([600000, 1200000, 2200000, 4500000])}.00", "basic_plus_da": "600000.00", "hra_received": f"{rng.choice([0, 240000])}.00", "rent_paid": f"{rng.choice([0, 360000])}.00", "metro_city": rng.choice([True, False]), "employer_nps_80ccd2": f"{rng.choice([0, 60000, 120000])}.00"}],
                "other_sources": {"interest_savings": f"{rng.choice([0, 12000, 60000])}.00", "interest_deposits": f"{rng.choice([0, 30000, 80000])}.00"},
                "deductions": {
                    "80C": f"{rng.choice([0, 100000, 150000, 250000])}.00",
                    "80D": f"{rng.choice([0, 25000, 50000, 80000])}.00",
                    "80D_parents": f"{rng.choice([0, 25000, 60000])}.00",
                    "80D_preventive": f"{rng.choice([0, 5000, 10000])}.00",
                    "parents_senior": rng.choice([True, False]),
                    "80CCD_1B": f"{rng.choice([0, 50000, 90000])}.00",
                    "80E": f"{rng.choice([0, 45000])}.00",
                    "80EEB": f"{rng.choice([0, 150000, 200000])}.00",
                    "80G_100_unlimited": f"{rng.choice([0, 10000])}.00",
                    "80G_50_limited": f"{rng.choice([0, 100000])}.00",
                    "80GG_rent_paid": f"{rng.choice([0, 120000])}.00",
                    "80DDB": f"{rng.choice([0, 50000, 120000])}.00",
                    "80U": f"{rng.choice([0, 75000])}.00",
                    "severe_disability": rng.choice([True, False]),
                },
            }
            _check_verified_response("deductions_exemptions", f"DED-{i:03d}", req, rng.choice(["FY2025-26", "TY2026-27"]))

        # 5. Capital-gains cases (150)
        for i in range(150):
            per = rng.choice(["FY2025-26", "TY2026-27"])
            props = []
            if rng.random() < 0.45:  # not money
                props.append({
                    "sale_price": f"{rng.randint(50, 300) * 100000}.00",
                    "cost_actual": f"{rng.randint(10, 120) * 100000}.00",
                    "purchase_fy_start": rng.randint(2001, 2023),
                    "exemption_54_54ec": f"{rng.choice([0, 1000000, 5000000])}.00",
                })
            req = {
                "taxpayer": {"dob": rng.choice(["1992-01-01", "1955-01-01"]), "residency": rng.choice(["ROR", "NON_RESIDENT"])},
                "regime": "BOTH",
                "employers": [{"gross_salary": f"{rng.choice([0, 400000, 1500000, 6000000])}.00"}],
                "capital_gains": {
                    "stcg_normal": f"{rng.choice([-100000, 0, 150000])}.00",
                    "stcg_111a": f"{rng.choice([-200000, 0, 250000, 4000000])}.00",
                    "ltcg_112a": f"{rng.choice([-100000, 0, 124999, 125000, 125001, 350000, 5000000])}.00",
                    "ltcg_112_no_index": f"{rng.choice([0, 300000, 2000000])}.00",
                    "vda_proceeds": f"{rng.choice([0, 200000, 900000])}.00",
                    "vda_cost": f"{rng.choice([0, 100000, 500000])}.00",
                    "buyback_proceeds": f"{rng.choice([0, 250000])}.00",
                    "buyback_cost": f"{rng.choice([0, 100000])}.00",
                    "buyback_is_ltcg": rng.choice([True, False]),
                    "exemption_54": f"{rng.choice([0, 500000])}.00",
                    "exemption_54ec": f"{rng.choice([0, 5000000, 7000000])}.00",
                    "pre_2024_properties": props,
                },
            }
            _check_verified_response("capital_gains", f"CG-{i:03d}", req, per)

        # 6. Loss adjustment cases (100) (50 HTTP engine + 50 LossLedger invariants)
        for i in range(50):
            req = {
                "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
                "regime": "BOTH",
                "employers": [{"gross_salary": f"{rng.choice([500000, 1800000])}.00"}],
                "house_properties": [{"type": "SELF_OCCUPIED", "interest_paid": f"{rng.choice([0, 250000])}.00"}],
                "business": {"fno_net_profit": f"{rng.choice([-300000, 0, 200000])}.00", "speculative_net_profit": f"{rng.choice([-100000, 50000])}.00"},
                "capital_gains": {"stcg_111a": f"{rng.choice([-150000, 300000])}.00", "ltcg_112a": f"{rng.choice([-100000, 400000])}.00"},
                "brought_forward_losses": {
                    "hp_loss": f"{rng.choice([0, 100000])}.00",
                    "business_loss": f"{rng.choice([0, 150000])}.00",
                    "speculative_loss": f"{rng.choice([0, 40000])}.00",
                    "stcl": f"{rng.choice([0, 80000])}.00",
                    "ltcl": f"{rng.choice([0, 60000])}.00",
                    "filed_within_due_date": rng.choice([True, False]),
                },
            }
            _check_verified_response("loss_adjustments", f"LOSS-{i:03d}", req, rng.choice(["FY2025-26", "TY2026-27"]))
        for i in range(50):
            led = LossLedger()
            lt = rng.choice(["HP", "BUSINESS_NON_SPEC", "SPECULATIVE", "STCL", "LTCL", "VDA_NON_CARRYFORWARD"])
            orig_yr = rng.randint(2016, 2025)
            timely = rng.choice([True, False])
            led.register_loss(lot_id=f"L{i}", origin_fy=f"FY{orig_yr}-{str(orig_yr+1)[-2:]}", loss_type=lt, amount="50000.00", filed_within_due_date=timely)
            head = {"HP": "HP", "BUSINESS_NON_SPEC": "BUSINESS_NON_SPEC", "SPECULATIVE": "SPECULATIVE", "STCL": "STCG", "LTCL": "LTCG", "VDA_NON_CARRYFORWARD": "LTCG"}[lt]
            res = led.apply_setoff(claim_id=f"CL{i}", target_fy="FY2025-26", target_head=head, available_gain="100000.00", regime="OLD")
            cf_yrs = {"HP": 8, "BUSINESS_NON_SPEC": 8, "SPECULATIVE": 4, "STCL": 8, "LTCL": 8, "VDA_NON_CARRYFORWARD": 0}[lt]
            should_zero = (lt == "VDA_NON_CARRYFORWARD") or (2025 > orig_yr + cf_yrs) or (not timely and lt != "HP")
            ok = (res["total_utilized"] == "0.00") if should_zero else (res["total_utilized"] == "50000.00")
            _rec("loss_adjustments", f"LL-{i:03d}", ok, 0.0, f"lt={lt} yr={orig_yr} timely={timely}", res, res)  # not money

        # 7. Boundary cases (300)
        boundary_incomes = [
            0, 1, 4, 5, 6, 9, 10, 11,
            249999, 250000, 250001, 299999, 300000, 300001,
            399999, 400000, 400001, 499999, 500000, 500001, 500004, 500005,
            799999, 800000, 800001, 1000000, 1199990, 1200000, 1200010,
            1274990, 1275000, 1275004, 1275005, 1275010, 1275100, 1280000,
            1599999, 1600000, 1600001, 1999999, 2000000, 2000001,
            2399999, 2400000, 2400001,
            5074990, 5075000, 5075004, 5075005, 5075010, 5100000, 5150000,
            10074990, 10075000, 10075010, 10150000,
            20074990, 20075000, 20075010, 20250000,
            50074990, 50075000, 50075010, 50500000,
        ]
        for idx in range(300):
            inc = boundary_incomes[idx % len(boundary_incomes)]
            paise = ".00" if idx % 3 != 1 else (".01" if idx % 6 == 1 else ".49")
            dob = ["1995-01-01", "1966-03-31", "1966-04-01", "1946-03-31", "1946-04-01", "2000-02-29"][idx % 6]
            per = "FY2025-26" if idx % 2 == 0 else "TY2026-27"
            req = {"taxpayer": {"dob": dob, "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": f"{inc}{paise}"}]}
            _check_verified_response("boundaries", f"BND-{idx:03d}", req, per)

        # 8. Invalid input cases (300) -> MUST return 4xx, NEVER 500 or silent 200!
        bad_payloads: list[tuple[str, str, bytes]] = []
        endpoints_json = ["/api/v2/compute", "/api/v2/compute/verified", "/api/v2/dag/execute"]
        bad_bodies = [
            b"{not-json",
            b'{"a":1,"a":2}',
            b'{"period":"FY2099-00","return_data":{}}',
            b'{"period":123,"return_data":{}}',
            b'{"period":"FY2025-26","return_data":[]}',
            b'{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":"NaN"}]}}',
            b'{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":"Infinity"}]}}',
            b'{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":12345.67}]}}',
            b'{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":true}]}}',
            b'{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":"-100.00"}]}}',
        ]
        for idx in range(300):
            if idx < 150:
                ep = endpoints_json[idx % len(endpoints_json)]
                raw = bad_bodies[idx % len(bad_bodies)]
            elif idx < 200:
                ep = "/api/v2/ais/reconcile"
                val = ["NaN", "Infinity", "-50.00", "abc", True][idx % 5]
                raw = json.dumps({"return_data": {}, "ais": {"salary": val}}).encode("utf-8")
            elif idx < 240:
                ep = "/api/v2/notice/triage"
                val = ["NaN", "Infinity", "-1.00", True][idx % 4]
                raw = json.dumps({"notice_type": "156", "demand_amount": val}).encode("utf-8")
            elif idx < 270:
                ep = "/api/v2/import/document-pdf"
                if idx % 3 == 0:
                    raw = json.dumps({"doc_kind": "FORM16", "pdf_base64": "!!!notbase64!!!"}).encode("utf-8")
                elif idx % 3 == 1:
                    raw = json.dumps({"doc_kind": "FORM16", "pdf_base64": base64.b64encode(b"\x89PNG\r\nfake").decode("ascii")}).encode("utf-8")
                else:
                    raw = json.dumps({"doc_kind": "FORM16", "pdf_base64": base64.b64encode(b"%PDF-1.4\n/Encrypt 1 0 R").decode("ascii")}).encode("utf-8")
            else:
                ep = "/api/v2/plan/itru"
                raw = json.dumps({"additional_tax_payable": ["NaN", "Infinity", "abc"][idx % 3], "months_after_ay_end": 6}).encode("utf-8")
            st, _, txt, ms = _http_req(port, "POST", ep, raw_bytes=raw, headers={"Content-Type": "application/json"})
            ok = 400 <= st < 500
            _rec("invalid_inputs", f"INV-{idx:03d}", ok, ms, f"ep={ep} expected 4xx got {st}", raw[:120], txt[:150])

        # 9. Combined complex cases (200) via DAG (all heads + loss + TDS + income_date!)
        for i in range(200):
            inc_dt = "2026-03-31" if i % 2 == 0 else "2026-04-01"
            per = "FY2025-26" if inc_dt == "2026-03-31" else "TY2026-27"
            clean_tds = (i % 5 != 0)
            claimed_t = [{"deductor_tan": SYNTH_TAN_1, "pan": SYNTH_PAN, "section": "192", "period": per, "cert_no": f"CC{i}", "amount": "200000.00"}]
            auth_t = list(claimed_t) if clean_tds else []
            req = {
                "taxpayer": {"dob": rng.choice(["1992-01-01", "1966-03-31", "1945-01-01"]), "residency": rng.choice(["ROR", "RNOR", "NON_RESIDENT"])},
                "regime": "BOTH",
                "employers": [
                    {"gross_salary": f"{rng.choice([1200000, 5200000, 11000000, 21000000])}.00", "basic_plus_da": "600000.00", "hra_received": "240000.00", "rent_paid": "360000.00", "metro_city": True, "employer_nps_80ccd2": "60000.00"},
                    {"gross_salary": f"{rng.choice([400000, 1200000])}.00", "basic_plus_da": "200000.00"},
                ],
                "house_properties": [{"type": rng.choice(["SELF_OCCUPIED", "LET_OUT"]), "annual_rent": "480000.00", "municipal_taxes": "20000.00", "interest_paid": "220000.00"}],
                "business": {"ad_digital_turnover": "8000000.00", "ad_cash_turnover": "200000.00", "ada_gross_receipts": "1500000.00", "fno_net_profit": f"{rng.choice([-100000, 200000])}.00"},
                "capital_gains": {
                    "stcg_111a": "800000.00",
                    "ltcg_112a": "1500000.00",
                    "vda_proceeds": "400000.00",
                    "vda_cost": "150000.00",
                    "buyback_proceeds": "200000.00",
                    "buyback_cost": "80000.00",
                    "buyback_is_ltcg": True,
                    "pre_2024_properties": [{"sale_price": "12000000.00", "cost_actual": "3000000.00", "purchase_fy_start": 2010}],
                },
                "other_sources": {"interest_savings": "20000.00", "interest_deposits": "80000.00", "dividends": "1500000.00", "winnings_115bb": "50000.00"},
                "deductions": {"80C": "150000.00", "80D": "25000.00", "80CCD_1B": "50000.00"},
                "tds_recon_input": {"taxpayer_pan": SYNTH_PAN, "claimed_records": claimed_t, "authoritative_records": auth_t},
            }
            st, _, txt, ms = _http_req(port, "POST", "/api/v2/dag/execute", {"income_date": inc_dt, "return_data": req})
            doc = json.loads(txt)
            exp_state = "VERIFIED_AUTOMATED" if clean_tds else "CA_REVIEW_REQUIRED"
            ok = (
                st == 200
                and doc["ruleset"]["period"] == per
                and doc["case_state"] == exp_state
                and doc["verification"]["discrepancies"] == []
                and doc["claims"]["independent_ca_approved"] is False
            )
            _rec("combined_complex", f"CMP-{i:03d}", ok, ms, f"exp_state={exp_state} got={doc.get('case_state')} per={per}", {"inc_dt": inc_dt}, doc.get("verification"))

        # 10. Concurrency scenarios (50 concurrent requests across 10 threads)
        def _conc_task(idx: int) -> tuple[bool, float, str]:  # not money
            r_req = {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": f"{(10 + idx % 10) * 500000}.00"}]}}
            ep = "/api/v2/dag/execute" if idx % 2 == 0 else "/api/v2/compute/verified"
            st, _, txt, ms = _http_req(port, "POST", ep, r_req)
            if st != 200:
                return False, ms, f"HTTP {st}"
            d = json.loads(txt)
            return (d.get("case_state") == "VERIFIED_AUTOMATED" and d["claims"]["independent_ca_approved"] is False), ms, d.get("case_state", "")

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for idx, (ok, ms, msg) in enumerate(ex.map(_conc_task, range(50))):
                _rec("concurrency", f"CON-{idx:02d}", ok, ms, msg)

        # 11. Security scenarios (100)
        # Register Firm A & Staff A & Firm B
        pw_a = "FirmA#" + secrets.token_hex(6)
        pw_s = "Staff#" + secrets.token_hex(6)
        pw_b = "FirmB#" + secrets.token_hex(6)
        st_a, ha, _txt_a, _ = _http_req(port, "POST", "/api/v2/auth/register", {"email": "a@example.invalid", "password": pw_a, "display_name": "Owner A", "account_kind": "FIRM", "workspace_name": "Firm A"}, headers={"X-Auth-Mode": "bearer"})
        tok_a = ha["x-session-token"]
        st_ca, _, txt_ca, _ = _http_req(port, "POST", "/api/v2/clients", {"display_name": "Client A", "category": "SALARIED"}, headers={"Authorization": f"Bearer {tok_a}"})
        cid_a = json.loads(txt_ca)["client"]["id"]
        _http_req(port, "POST", "/api/v2/firm/staff", {"email": "staff@example.invalid", "password": pw_s, "display_name": "Staff A"}, headers={"Authorization": f"Bearer {tok_a}"})
        _, hsl, _txt_sl, _ = _http_req(port, "POST", "/api/v2/auth/login", {"email": "staff@example.invalid", "password": pw_s}, headers={"X-Auth-Mode": "bearer"})
        tok_s = hsl["x-session-token"]
        _, hb, _txt_b, _ = _http_req(port, "POST", "/api/v2/auth/register", {"email": "b@example.invalid", "password": pw_b, "display_name": "Owner B", "account_kind": "FIRM", "workspace_name": "Firm B"}, headers={"X-Auth-Mode": "bearer"})
        tok_b = hb["x-session-token"]

        sec_probes: list[tuple[str, str, str, Any, dict[str, str], set[int]]] = []
        for idx in range(100):
            k = idx % 10
            if k == 0:
                sec_probes.append((f"SEC-{idx:02d}", "GET", "/api/v2/clients", None, {}, {401}))
            elif k == 1:
                sec_probes.append((f"SEC-{idx:02d}", "DELETE", f"/api/v2/clients/{cid_a}", None, {"Authorization": f"Bearer {tok_s}"}, {403}))
            elif k == 2:
                sec_probes.append((f"SEC-{idx:02d}", "PATCH", f"/api/v2/clients/{cid_a}", {"status": "DOCS_PENDING"}, {"Authorization": f"Bearer {tok_b}"}, {404}))
            elif k == 3:
                sec_probes.append((f"SEC-{idx:02d}", "GET", "/api/v2/clients", None, {"Authorization": "Bearer invalid_fake_token"}, {401}))
            elif k == 4:
                sec_probes.append((f"SEC-{idx:02d}", "POST", "/api/v2/clients", {"display_name": "=CMD|' /C calc'!A0"}, {"Authorization": f"Bearer {tok_a}"}, {422}))
            elif k == 5:
                sec_probes.append((f"SEC-{idx:02d}", "GET", "/health", None, {"Host": "evil.attacker.invalid"}, {421}))
            elif k == 6:
                sec_probes.append((f"SEC-{idx:02d}", "GET", "/../../etc/passwd", None, {}, {400, 403, 404}))
            elif k == 7:
                sec_probes.append((f"SEC-{idx:02d}", "GET", "/api/v2/clients?q=%27%20OR%201%3D1--", None, {"Authorization": f"Bearer {tok_b}"}, {200}))
            elif k == 8:
                sec_probes.append((f"SEC-{idx:02d}", "POST", "/api/v2/ca/signoff-validate", {"ca_name": "LLM", "ca_membership_no": "000000", "udin": "26000000ABCDEF1234", "verdict": "PASS"}, {}, {200}))
            else:
                sec_probes.append((f"SEC-{idx:02d}", "POST", "/api/v2/firm/staff", {"email": "s2@example.invalid", "password": "X#" + secrets.token_hex(6)}, {"Authorization": f"Bearer {tok_s}"}, {403}))

        for cid, method, path, body, hdrs, allowed in sec_probes:
            st, _, txt, ms = _http_req(port, method, path, body, headers=hdrs)
            ok = st in allowed
            if ok and "OR%201%3D1" in path:
                ok = cid_a not in txt
            if ok and path == "/api/v2/ca/signoff-validate":
                vd = json.loads(txt)["validation"]
                ok = vd["format_and_hash_valid"] is False and vd["claims"]["independent_ca_approved"] is False if "independent_ca_approved" in vd["claims"] else (vd["format_and_hash_valid"] is False and vd["claims"]["approved"] is False)
            _rec("security", cid, ok, ms, f"{method} {path} got {st} expected {allowed}", path, txt[:180])

        wall_s = time.perf_counter() - wall_t0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        total_cases = sum(v["total"] for v in cat_stats.values())
        total_passed = sum(v["passed"] for v in cat_stats.values())
        total_failed = sum(v["failed"] for v in cat_stats.values())
        summary_cats = {
            k: {
                "total": v["total"],
                "passed": v["passed"],
                "failed": v["failed"],
                "p50_ms": _pct(v["lat_ms"], 0.50),  # not money
                "p95_ms": _pct(v["lat_ms"], 0.95),  # not money
                "p99_ms": _pct(v["lat_ms"], 0.99),  # not money
            }
            for k, v in sorted(cat_stats.items())
        }
        report = {
            "seed": seed,
            "total_cases": total_cases,
            "passed": total_passed,
            "failed": total_failed,
            "wall_s": round(wall_s, 3),
            "throughput_rps": round(total_cases / wall_s, 1) if wall_s > 0 else 0.0,  # not money
            "latency_p50_ms": _pct(all_latencies, 0.50),  # not money
            "latency_p95_ms": _pct(all_latencies, 0.95),  # not money
            "latency_p99_ms": _pct(all_latencies, 0.99),  # not money
            "peak_tracemalloc_mb": round(peak_bytes / (1024 * 1024), 2),
            "categories": summary_cats,
            "findings": findings,
            "honesty": {
                "production_ready": False,
                "independent_ca_approved": False,
                "benchmark_label": "NOT_REPRESENTATIVE_LOCALHOST_EPHEMERAL",
            },
        }
        if out_json is not None:
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return report
    finally:
        if tracemalloc.is_tracing():
            tracemalloc.stop()
        srv.shutdown()
        srv.server_close()
        srv.registry.close()
        srv.store.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Run 1,950-case autonomous TaxDesk/AutoCA HTTP simulation.")
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out-json", type=Path, default=None)
    args = ap.parse_args()
    rep = run_simulation(seed=args.seed, out_json=args.out_json)
    return 0 if rep["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
