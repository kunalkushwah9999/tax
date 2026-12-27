"""Phase 29 deep audit: 30 Golden + 12 ITR inputs + 600 extreme multi-head complex cases + new P29 modules.

Strictly read-only with respect to taxdesk/golden_cases_v0.json and taxdesk/itr_forms/reviewer_cases_v1.json.
Never fabricates practicing CA sign-offs (0/30 & 0/12 remain PENDING / blank).
"""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import random
import secrets
import sys
import threading
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.engine_pool import CppEngineRegistry, from_return_input_v1  # noqa: E402
from autoca.backend.gst_engine import DEMO_BUYER_KA, DEMO_SUPPLIER_GSTIN  # noqa: E402
from autoca.backend.py_verifier_v2 import EXTENDED_VERIFIED_FIELDS, compute_independent_py_v2  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402
from autoca.backend.verifier import cross_verify_return  # noqa: E402
from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case  # noqa: E402

GOLDEN_PATH = REPO_ROOT / "taxdesk" / "golden_cases_v0.json"
ITR_PATH = REPO_ROOT / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json"
SEED = 20261229


def _http_h(port: int, method: str, path: str, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], Any]:
    hdrs = dict(headers or {})
    raw = None
    if body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(raw))
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.request(method, path, body=raw, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    rh = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, rh, (json.loads(data.decode("utf-8")) if data else {})


def _http(port: int, method: str, path: str, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, Any]:
    st, _rh, data = _http_h(port, method, path, body, headers)
    return st, data


def audit_30_golden(reg: CppEngineRegistry) -> dict[str, Any]:
    g = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert g["approved_case_count"] == 0, "Golden approvals must remain 0 until real practicing CA signs off"
    assert len(g["cases"]) == 30
    failures: list[str] = []
    details: list[dict[str, Any]] = []
    tri_engine_matched = 0

    for c in g["cases"]:
        cid = c["case_id"]
        ri = from_golden_case(c)
        req = from_return_input_v1(ri)
        res = cross_verify_return(req, reg, return_input_v1=ri, period="FY2025-26")

        # Every single case must keep CA approval claims strictly False
        if res["claims"]["independent_ca_approved"] is not False or res["claims"]["approved"] is not False:
            failures.append(f"{cid}: claims leaked approved=True")

        if cid in [f"G{i:02d}" for i in range(1, 25)]:
            # 3-way check: C++20 vs ASSEMBLER_FY2526 rulepacks vs py_verifier_v2 exact integer paise
            if res["case_state"] != "VERIFIED_AUTOMATED" or res["verification"]["status"] != "DUAL_ENGINE_MATCH":
                failures.append(f"{cid}: expected VERIFIED_AUTOMATED/DUAL_ENGINE_MATCH, got {res['case_state']}/{res['verification']['status']}")
            py2 = compute_independent_py_v2(req, period="FY2025-26")
            cpp_br = (res.get("engine_result") or {}).get("by_regime") or {}
            py2_br = py2["by_regime"]
            mismatches = []
            for rg in ("NEW", "OLD"):
                if rg in cpp_br and rg in py2_br:
                    for fld in EXTENDED_VERIFIED_FIELDS:
                        if str(cpp_br[rg].get(fld)) != str(py2_br[rg].get(fld)):
                            mismatches.append(f"{rg}.{fld}:{cpp_br[rg].get(fld)}!={py2_br[rg].get(fld)}")
            if mismatches:
                failures.append(f"{cid}: 3rd-path py_verifier_v2 mismatch: {mismatches}")
            else:
                tri_engine_matched += 1
        elif cid == "G25":
            # Rs 50,00,010 -> ITR-2 + surcharge > 0 + dual match
            if (res.get("engine_result") or {}).get("itr_form") != "ITR-2":
                failures.append(f"G25: expected ITR-2, got {(res.get('engine_result') or {}).get('itr_form')}")
            sc = Decimal(str(((res.get("engine_result") or {}).get("by_regime", {}).get("NEW") or {}).get("surcharge", "0")))
            if sc <= 0:
                failures.append(f"G25: expected positive surcharge/MR at 5000010, got {sc}")
            if not res["verification"]["dual_engine_matched"]:
                failures.append("G25: expected dual_engine_matched=True")
        elif cid == "G26":
            # RNOR gets s.87A u/s 6, NOT eligible for ITR-1 (must be ITR-2)
            if (res.get("engine_result") or {}).get("itr_form") != "ITR-2":
                failures.append(f"G26: expected ITR-2 for RNOR, got {(res.get('engine_result') or {}).get('itr_form')}")
            if not res["verification"]["dual_engine_matched"]:
                failures.append("G26: expected dual_engine_matched=True")
        elif cid == "G27":
            # BUG-P29-02: 112A_LTCG 5000.00 MUST be preserved (NOT silently zeroed!) and ITR-1 allowed
            raw_112a = ((res.get("engine_result") or {}).get("by_regime", {}).get("NEW") or {}).get("cg_ltcg_112a_raw")
            if raw_112a != "5000.00":
                failures.append(f"G27: expected cg_ltcg_112a_raw='5000.00', got {raw_112a!r}")
            if (res.get("engine_result") or {}).get("itr_form") != "ITR-1 (Sahaj)":
                failures.append(f"G27: expected ITR-1 (Sahaj) for LTCG 112A <= 1.25L, got {(res.get('engine_result') or {}).get('itr_form')}")
        elif cid == "G28":
            if (res.get("engine_result") or {}).get("itr_form") != "ITR-2":
                failures.append(f"G28: expected ITR-2 for company_director, got {(res.get('engine_result') or {}).get('itr_form')}")
        elif cid == "G29":
            if res["case_state"] != "CA_REVIEW_REQUIRED":
                failures.append(f"G29: expected CA_REVIEW_REQUIRED for UNKNOWN interest, got {res['case_state']}")
            if not any(r["code"] == "CORE_FACT_STATUS_UNKNOWN" for r in res["escalation"]["reasons"]):
                failures.append("G29: missing CORE_FACT_STATUS_UNKNOWN escalation reason")
        elif cid == "G30":
            # BUG-P29-01: incomplete OLD deduction inventory MUST suppress best-regime comparison
            cmp_obj = (res.get("engine_result") or {}).get("comparison") or {}
            if res["case_state"] != "CA_REVIEW_REQUIRED":
                failures.append(f"G30: expected CA_REVIEW_REQUIRED, got {res['case_state']}")
            if cmp_obj.get("cheaper_regime") is not None or cmp_obj.get("recommendation_suppressed") is not True:
                failures.append(f"G30: comparison not suppressed: {cmp_obj}")
            if not any(r["code"] == "DEDUCTION_INVENTORY_INCOMPLETE" for r in res["escalation"]["reasons"]):
                failures.append("G30: missing DEDUCTION_INVENTORY_INCOMPLETE reason")

        details.append({
            "case_id": cid,
            "case_state": res["case_state"],
            "verification": res["verification"]["status"],
            "itr_form": (res.get("engine_result") or {}).get("itr_form"),
            "ca_approved": False,
        })

    return {"total": 30, "tri_engine_g01_g24_matched": tri_engine_matched, "failures": failures, "details": details}


def audit_12_itr(reg: CppEngineRegistry) -> dict[str, Any]:
    doc = json.loads(ITR_PATH.read_text(encoding="utf-8"))
    assert doc["approved_case_count"] == 0, "ITR approvals must remain 0 until real practicing CA signs off"
    assert len(doc["cases"]) == 12
    pool = reg.get("FY2025-26")
    base = {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1000000.00"}]}
    scenarios = [
        ("F01", base, "ITR-1 (Sahaj)"),
        # CBDT Notification No. 45/2026 (30 Mar 2026): up to 2 HPs allowed in ITR-1 for AY 2026-27
        ("F02", {**base, "house_properties": [
            {"type": "SELF_OCCUPIED", "interest_paid": "0.00"},
            {"type": "LET_OUT", "annual_rent": "180000.00", "municipal_taxes": "5000.00", "interest_paid": "0.00"},
        ]}, "ITR-1 (Sahaj)"),
        ("F03", {**base, "capital_gains": {"ltcg_112a": "90000.00"}}, "ITR-1 (Sahaj)"),
        ("F04", {**base, "capital_gains": {"ltcg_112_no_index": "500000.00"}}, "ITR-2"),
        ("F05", {**base, "other_sources": {"agricultural_income": "5000.00"}}, "ITR-1 (Sahaj)"),
        ("F06", {**base, "complexity": {"company_director": True}}, "ITR-2"),
        ("F07", {"taxpayer": {"dob": "1995-06-15", "residency": "NR"}, "regime": "NEW", "employers": [{"gross_salary": "1000000.00"}]}, "ITR-2"),
        ("F08", {**base, "complexity": {"foreign_assets_or_income": True}}, "ITR-2"),
        ("F09", {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ada_gross_receipts": "2000000.00", "ada_declared_profit": "1000000.00"}}, "ITR-4 (Sugam)"),
        ("F10", {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}, "capital_gains": {"ltcg_112a": "90000.00"}}, "ITR-4 (Sugam)"),
        ("F11", {**base, "business": {"fno_turnover": "500000.00", "fno_net_profit": "50000.00"}}, "ITR-3"),
        ("F12", {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "5500000.00"}]}, "ITR-2"),
    ]
    # Extra cliff-edge boundary checks beyond the 12 personas
    boundaries = [
        ("B_3HP_ITR2", {**base, "house_properties": [{"type": "SELF_OCCUPIED"}, {"type": "SELF_OCCUPIED"}, {"type": "LET_OUT", "annual_rent": "100000.00"}]}, "ITR-2"),
        ("B_112A_125001", {**base, "capital_gains": {"ltcg_112a": "125001.00"}}, "ITR-2"),
        ("B_AGRI_5001", {**base, "other_sources": {"agricultural_income": "5001.00"}}, "ITR-2"),
        ("B_44AD_112A_OVER", {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}, "capital_gains": {"ltcg_112a": "130000.00"}}, "ITR-3"),
        ("B_44AD_NR", {"taxpayer": {"dob": "1995-06-15", "residency": "NR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}}, "ITR-3"),
        ("B_44AD_3HP", {"taxpayer": {"dob": "1995-06-15", "residency": "ROR"}, "regime": "NEW", "business": {"ad_digital_turnover": "2000000.00", "ad_declared_profit": "120000.00"}, "house_properties": [{"type": "SELF_OCCUPIED"}, {"type": "SELF_OCCUPIED"}, {"type": "LET_OUT", "annual_rent": "100000.00"}]}, "ITR-3"),
    ]
    failures: list[str] = []
    for fid, req, exp_form in scenarios + boundaries:
        out = pool.compute(req)
        if not out.get("ok") or out.get("itr_form") != exp_form:
            failures.append(f"{fid}: expected {exp_form}, got ok={out.get('ok')} itr_form={out.get('itr_form')}")
    return {"itr_cases": len(scenarios), "boundary_checks": len(boundaries), "failures": failures}


def _gen_complex_case(rng: random.Random, idx: int) -> tuple[str, dict[str, Any]]:
    period = "TY2026-27" if (idx % 3 == 0) else "FY2025-26"
    residency = rng.choice(["ROR", "ROR", "ROR", "RNOR", "NR"])
    dob = rng.choice(["1994-05-10", "1966-04-01", "1966-04-02", "1946-04-01", "1946-04-02", "1978-11-20"])
    n_emp = rng.choice([0, 1, 2, 3])
    emps = []
    # Mix surcharge cliff-edge salaries with random multi-head cases
    cliff_sal = rng.choice([None, 5075000, 10075000, 20075000, 50075000]) if (idx % 6 == 0) else None
    for ei in range(n_emp):
        g = cliff_sal if (ei == 0 and cliff_sal is not None) else rng.randint(100_000, 18_000_000)
        if cliff_sal is not None and ei == 0:
            g += rng.choice([-15000, -10, 0, 10, 50000, 250000])
        bas = int(g * rng.uniform(0.35, 0.55))  # not money
        emps.append({
            "gross_salary": f"{max(0, g)}.00",
            "perquisites": f"{rng.choice([0, 25000, 150000])}.00",
            "basic_plus_da": f"{max(0, bas)}.00",
            "hra_received": f"{rng.choice([0, 120000, 360000])}.00",
            "rent_paid": f"{rng.choice([0, 180000, 480000])}.00",
            "metro_city": rng.choice([True, False]),
            "professional_tax": f"{rng.choice([0, 2400, 2500])}.00",
            "employer_nps_80ccd2": f"{rng.choice([0, 50000, 180000])}.00",
            "employer_type": rng.choice(["PRIVATE", "PRIVATE", "CENTRAL_GOVT"]),
        })

    hps = []
    for _ in range(rng.choice([0, 1, 2])):
        ht = rng.choice(["SELF_OCCUPIED", "LET_OUT"])
        hps.append({
            "type": ht,
            "ownership_pct": rng.choice([50, 100]),
            "annual_rent": f"{rng.randint(120_000, 900_000) if ht == 'LET_OUT' else 0}.00",
            "municipal_taxes": f"{rng.randint(0, 30_000) if ht == 'LET_OUT' else 0}.00",
            "interest_paid": f"{rng.choice([0, 80000, 220000, 450000])}.00",
            "pre_construction_interest_one_fifth": f"{rng.choice([0, 20000])}.00",
            "repair_only_loan": rng.choice([False, False, True]) if ht == "SELF_OCCUPIED" else False,
        })

    biz: dict[str, Any] = {}
    if rng.random() < 0.55:  # not money
        biz["ad_digital_turnover"] = f"{rng.choice([0, 1500000, 6000000])}.00"
        biz["ad_cash_turnover"] = f"{rng.choice([0, 100000, 400000])}.00"
        biz["ad_declared_profit"] = f"{rng.choice([0, 120000, 550000])}.00"
    if rng.random() < 0.35:  # not money
        biz["ada_gross_receipts"] = f"{rng.choice([800000, 2400000])}.00"
        biz["ada_cash_receipts"] = f"{rng.choice([0, 50000])}.00"
        biz["ada_declared_profit"] = f"{rng.choice([400000, 1400000])}.00"
    if rng.random() < 0.35:  # not money
        biz["fno_turnover"] = f"{rng.randint(100_000, 5_000_000)}.00"
        biz["fno_net_profit"] = f"{rng.randint(-400_000, 1_200_000)}.00"
    if rng.random() < 0.25:  # not money
        biz["speculative_net_profit"] = f"{rng.randint(-80_000, 200_000)}.00"

    cg: dict[str, Any] = {}
    if rng.random() < 0.75:  # not money
        cg["stcg_normal"] = f"{rng.choice([0, -50000, 120000])}.00"
        cg["stcg_111a"] = f"{rng.choice([0, -100000, 80000, 450000, 2500000])}.00"
        cg["ltcg_112a"] = f"{rng.choice([0, 90000, 125000, 125010, 850000, 6000000])}.00"
        cg["ltcg_112_no_index"] = f"{rng.choice([0, 300000, 1800000])}.00"
    if rng.random() < 0.30:  # not money
        cg["vda_proceeds"] = f"{rng.randint(50_000, 600_000)}.00"
        cg["vda_cost"] = f"{rng.randint(20_000, 300_000)}.00"
    if rng.random() < 0.20:  # not money
        cg["buyback_proceeds"] = f"{rng.choice([100000, 400000])}.00"
        cg["buyback_cost"] = f"{rng.choice([50000, 150000])}.00"
        cg["buyback_is_promoter"] = rng.choice([False, False, True])

    req = {
        "taxpayer": {"dob": dob, "residency": residency},
        "regime": "BOTH",
        "filing": {"return_type": rng.choice(["ORIGINAL", "ORIGINAL", "BELATED"]), "filing_date": "2026-07-20", "due_date": "2026-07-31"},
        "employers": emps,
        "house_properties": hps,
        "business": biz,
        "capital_gains": cg,
        "other_sources": {
            "interest_savings": f"{rng.choice([0, 8000, 22000])}.00",
            "interest_deposits": f"{rng.choice([0, 45000, 180000])}.00",
            "dividends": f"{rng.choice([0, 50000, 800000, 3000000])}.00",
            "family_pension": f"{rng.choice([0, 60000, 120000])}.00",
            "winnings_115bb": f"{rng.choice([0, 100000])}.00",
            "online_games_115bbj": f"{rng.choice([0, 50000])}.00",
            "agricultural_income": f"{rng.choice([0, 5000, 5001, 250000])}.00",
        },
        "deductions": {
            "80C": f"{rng.choice([0, 100000, 150000, 200000])}.00",
            "80D": f"{rng.choice([0, 25000, 50000])}.00",
            "80D_parents": f"{rng.choice([0, 25000, 50000])}.00",
            "parents_senior": rng.choice([False, True]),
            "80CCD_1B": f"{rng.choice([0, 50000])}.00",
            "80E": f"{rng.choice([0, 60000])}.00",
            "80G": f"{rng.choice([0, 25000])}.00",
            "is_govt_employer": rng.choice([False, True]),
        },
        "credits": {"tds": f"{rng.choice([0, 120000, 500000])}.00", "advance_tax": f"{rng.choice([0, 100000])}.00"},
    }
    return period, req


def audit_600_complex(reg: CppEngineRegistry) -> dict[str, Any]:
    rng = random.Random(SEED)
    total = 600
    failures: list[str] = []
    promoter_escalated = 0
    surcharge_hit = 0
    t0 = time.monotonic()

    for idx in range(total):
        period, req = _gen_complex_case(rng, idx)
        res = cross_verify_return(req, reg, period=period)
        cg = req["capital_gains"]
        is_prom_ty26 = (period == "TY2026-27" and cg.get("buyback_is_promoter") is True and Decimal(str(cg.get("buyback_proceeds", "0"))) > 0)
        if is_prom_ty26:
            if res["case_state"] != "CA_REVIEW_REQUIRED" or not any(r["code"] == "PROMOTER_BUYBACK_FA2026" for r in res["escalation"]["reasons"]):
                failures.append(f"case_{idx} ({period}): expected PROMOTER_BUYBACK_FA2026 escalation")
            else:
                promoter_escalated += 1
        elif not res["verification"]["dual_engine_matched"]:
            failures.append(f"case_{idx} ({period}): dual-engine mismatch {res['verification']['status']} {res['verification']['discrepancies'][:2]}")

        if res["claims"]["independent_ca_approved"] is not False:
            failures.append(f"case_{idx}: claims.independent_ca_approved flipped True")
        eng_new = ((res.get("engine_result") or {}).get("by_regime") or {}).get("NEW") or {}
        if Decimal(str(eng_new.get("surcharge", "0"))) > 0:
            surcharge_hit += 1

    elapsed = time.monotonic() - t0
    return {
        "total": total,
        "elapsed_s": round(elapsed, 3),
        "rps": round(total / elapsed, 1) if elapsed > 0 else 0,
        "surcharge_cases_tested": surcharge_hit,
        "promoter_buyback_escalated": promoter_escalated,
        "failures": failures[:20],
        "failure_count": len(failures),
    }


def audit_p29_http_modules() -> dict[str, Any]:
    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    failures: list[str] = []
    try:
        pw_a = "P29#" + secrets.token_urlsafe(12)
        pw_b = "P29#" + secrets.token_urlsafe(12)
        st, ha, _ = _http_h(port, "POST", "/api/v2/auth/register", {"email": "p29a@example.invalid", "password": pw_a, "display_name": "P29A", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        assert st == 201
        ba = {"Authorization": f"Bearer {ha['x-session-token']}"}
        st, hb, _ = _http_h(port, "POST", "/api/v2/auth/register", {"email": "p29b@example.invalid", "password": pw_b, "display_name": "P29B", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        assert st == 201
        bb = {"Authorization": f"Bearer {hb['x-session-token']}"}

        # 1. Persistent LossLedger hydration into DAG + cache invalidation + tenant isolation
        st, _ = _http(port, "POST", "/api/v2/losses", {"origin_fy": "FY2023-24", "loss_type": "STCL", "amount": "60000.00", "filed_within_due_date": True}, ba)
        if st != 201:
            failures.append(f"loss POST returned {st}")
        st, _ = _http(port, "POST", "/api/v2/losses", {"origin_fy": "FY2022-23", "loss_type": "BUSINESS_NON_SPEC", "amount": "40000.00", "filed_within_due_date": False}, ba)
        if st != 201:
            failures.append(f"belated loss POST returned {st}")
        dag_payload = {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1992-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1200000.00"}], "capital_gains": {"stcg_111a": "100000.00"}, "business": {"ad_digital_turnover": "1000000.00", "ad_declared_profit": "80000.00"}}}
        st, d1 = _http(port, "POST", "/api/v2/dag/execute", dag_payload, ba)
        plan = d1.get("loss_ledger_plan") or {}
        if st != 200 or plan.get("lots_loaded") != 2 or plan.get("total_utilized_preview") != "60000.00":
            failures.append(f"DAG hydration failed: st={st} plan={plan}")
        if not any(b["code"] == "S80_BELATED_RETURN_BLOCK" for b in plan.get("blocked_lots", [])):
            failures.append("DAG hydration missed S80_BELATED_RETURN_BLOCK")
        st, db = _http(port, "POST", "/api/v2/dag/execute", dag_payload, bb)
        if st != 200 or db.get("loss_ledger_plan") is not None:
            failures.append(f"Cross-tenant DAG loss leak: {db.get('loss_ledger_plan')}")

        # 2. Corporate Actions (BONUS, SPLIT, RIGHTS, DEMERGER s.49(2C)/(2D))
        st, ca = _http(port, "POST", "/api/v2/import/corporate-actions", {
            "lots": [{"symbol": "ACME", "buy_date": "2017-05-10", "quantity": "100", "total_cost": "100000.00", "fmv_2018_total": "140000.00"}],
            "actions": [
                {"symbol": "ACME", "action_type": "SPLIT", "event_date": "2022-06-01", "ratio_new": "2", "ratio_old": "1"},
                {"symbol": "ACME", "action_type": "BONUS", "event_date": "2023-08-01", "ratio_new": "1", "ratio_old": "2"},
                {"symbol": "ACME", "action_type": "DEMERGER", "event_date": "2024-09-01", "resulting_symbol": "ACMEFIN", "cost_ratio_pct": "25", "ratio_new": "1", "ratio_old": "1"},
            ],
        })
        if st != 200 or ca["result"]["total_adjusted_cost"] != "100000.00":
            failures.append(f"corp-action cost conservation failed: st={st} res={ca}")
        res_lots = [l for l in ca["result"]["lots"] if l["symbol"] == "ACMEFIN"]
        if len(res_lots) != 2 or res_lots[0]["buy_date"] != "2017-05-10" or res_lots[0]["total_cost"] != "25000.00":
            failures.append(f"demerger s.49(2C)/s.2(42A)(g) failed: {res_lots}")

        # 3. Foreign RSU Rule 115 TTBR (incl. leap year 2024-02-29 & Form 67 trigger)
        st, fx = _http(port, "POST", "/api/v2/import/foreign-rsu-ttbr", {
            "events": [
                {"event_type": "SALARY_VEST", "event_date": "2025-01-15", "currency": "USD", "gross_amount_fx": "1000.00", "sbi_ttbr_rate": "84.50"},
                {"event_type": "DIVIDEND", "event_date": "2024-03-10", "currency": "USD", "gross_amount_fx": "200.00", "foreign_tax_withheld_fx": "50.00", "sbi_ttbr_rate": "82.00"},
            ]
        })
        if st != 200 or fx["result"]["events"][0]["rule115_specified_ttbr_date"] != "2024-12-31" or fx["result"]["events"][1]["rule115_specified_ttbr_date"] != "2024-02-29":
            failures.append(f"foreign RSU Rule 115 dates wrong: {fx}")
        if fx["result"]["form_67_required_for_ftc"] is not True or fx["result"]["claims"]["fx_rate_fetched_live"] is not False:
            failures.append(f"foreign RSU flags wrong: {fx}")
        st_bad, _ = _http(port, "POST", "/api/v2/import/foreign-rsu-ttbr", {"events": [{"event_type": "DIVIDEND", "event_date": "2025-05-10", "gross_amount_fx": "100"}]})
        if st_bad != 422:
            failures.append(f"missing TTBR rate must return 422, got {st_bad}")

        # 4. GST Cess + GSTR-9 + INV-01 v1.1 + TDS FVU precheck
        st, g1_res = _http(port, "POST", "/api/v2/gst/prepare-and-reconcile", {
            "supplier_gstin": DEMO_SUPPLIER_GSTIN,
            "outward_invoices": [{"invoice_no": "CES-1", "buyer_gstin": DEMO_BUYER_KA, "place_of_supply": "29", "taxable_value": "100000.00", "gst_rate_pct": "28", "cess_rate_pct": "12"}],
            "purchase_books": [],
            "gstr2b_invoices": [],
        })
        if st != 200 or g1_res["gstr1"]["totals"]["output_cess"] != "12000.00":
            failures.append(f"GST cess failed: {g1_res}")

        st, g9 = _http(port, "POST", "/api/v2/gst/gstr9-draft", {
            "monthly_gstr1": [{"output_igst": "18000.00", "output_cgst": "9000.00", "output_sgst": "9000.00", "taxable_value": "200000.00"}],
            "monthly_gstr3b": [{"output_igst": "16000.00", "output_cgst": "9000.00", "output_sgst": "9000.00", "itc_igst": "5000.00", "cash_paid": "29000.00"}],
        })
        if st != 200 or g9["summary"]["table9_tax_declared_diff_gstr1_minus_3b"]["reconciliation_mismatch"] is not True:
            failures.append(f"GSTR-9 diff check failed: {g9}")

        einv_doc = {
            "Version": "1.1",
            "TranDtls": {"SupTyp": "B2B"},
            "DocDtls": {"Typ": "INV", "No": "INV-001", "Dt": "15/07/2025"},
            "SellerDtls": {"Gstin": DEMO_SUPPLIER_GSTIN, "LglNm": "Demo Co", "Addr1": "MG Road", "Loc": "Bengaluru", "Pin": "560001", "Stcd": "29"},
            "BuyerDtls": {"Gstin": DEMO_BUYER_KA, "LglNm": "Buyer Co", "Addr1": "Indiranagar", "Loc": "Bengaluru", "Pin": "560038", "Stcd": "29", "Pos": "29"},
            "ItemList": [{"HsnCd": "998314", "AssAmt": "10000.00", "GstRt": "18", "IgstAmt": "0.00", "CgstAmt": "900.00", "SgstAmt": "900.00", "CesAmt": "0.00", "TotItemVal": "11800.00"}],
            "ValDtls": {"AssVal": "10000.00", "CgstVal": "900.00", "SgstVal": "900.00", "TotInvVal": "11800.00"},
        }
        st, ev = _http(port, "POST", "/api/v2/gst/einvoice-validate", {"invoice": einv_doc})
        if st != 200 or ev["validation"]["valid"] is not True or ev["validation"]["claims"]["irp_signed"] is not False:
            failures.append(f"INV-01 valid case failed: {ev}")

        st, fvu = _http(port, "POST", "/api/v2/tds/fvu-precheck", {
            "deductor_tan": "BLRA12345B",
            "form_type": "26Q",
            "challans": [{"bsr_code": "0510001", "serial_no": "00123", "deposit_date": "07/08/2025", "amount_deposited": "15000.00"}],
            "deductee_lines": [
                {"pan": "AAAAA0000A", "gross_amount": "50000.00", "tax_deducted": "5000.00", "challan_ref": "0510001:00123:07/08/2025"},
                {"pan": "PANNOTAVBL", "gross_amount": "50000.00", "tax_deducted": "10000.00", "challan_ref": "0510001:00123:07/08/2025"},
            ],
        })
        if st != 200 or fvu["precheck"]["valid"] is not True or fvu["precheck"]["claims"]["fvu_validated"] is not False:
            failures.append(f"TDS FVU precheck failed: {fvu}")
    finally:
        srv.shutdown()
        srv.server_close()
        srv.registry.close()
        srv.store.close()
    return {"failures": failures}


def main() -> int:
    reg = CppEngineRegistry(size_per_period=2)
    reg.warm()
    try:
        r_g = audit_30_golden(reg)
        r_i = audit_12_itr(reg)
        r_c = audit_600_complex(reg)
        r_h = audit_p29_http_modules()
    finally:
        reg.close()

    report = {
        "seed": SEED,
        "golden_30": {k: v for k, v in r_g.items() if k != "details"},
        "itr_12_plus_boundaries": r_i,
        "complex_600": r_c,
        "p29_http_modules": r_h,
        "ca_approvals_status": {"golden": "0/30 PENDING", "itr": "0/12 PENDING"},
        "claims": {"independent_ca_approved": False, "production_ready": False},
    }
    print(json.dumps(report, indent=2))
    all_fail = r_g["failures"] + r_i["failures"] + r_c["failures"] + r_h["failures"]
    return 1 if all_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
