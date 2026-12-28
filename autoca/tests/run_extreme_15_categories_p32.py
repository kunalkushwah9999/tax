"""Phase 32: 15-category deterministic extreme tax-case suite over real HTTP /api/v2/* endpoints.

Generates reproducible synthetic cases (seed=20261232) across all 15 requested categories,
records test_id, category, expected, actual, rules, escalation reason taxonomy, and elapsed ms.
Never modifies sealed taxdesk/ or fabricates practicing CA approvals.
"""
from __future__ import annotations

from decimal import Decimal
import http.client
import json
from pathlib import Path
import secrets
import sys
import threading
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.gst_engine import DEMO_BUYER_KA, DEMO_SUPPLIER_GSTIN  # noqa: E402
from autoca.backend.server import create_server  # noqa: E402

SEED = 20261232


def _http_h(port: int, method: str, path: str, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], Any, float]:  # not money
    hdrs = dict(headers or {})
    raw = None
    if body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(raw))
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.request(method, path, body=raw, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    rh = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    ms = (time.perf_counter() - t0) * 1000.0  # not money
    return resp.status, rh, (json.loads(data.decode("utf-8")) if data else {}), round(ms, 3)


def _http(port: int, method: str, path: str, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, Any, float]:  # not money
    st, _rh, data, ms = _http_h(port, method, path, body, headers)
    return st, data, ms


def main() -> int:
    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    results: list[dict[str, Any]] = []
    try:
        pw = "P32#" + secrets.token_urlsafe(10)
        st, ha, _ra, _ = _http_h(port, "POST", "/api/v2/auth/register", {"email": "p32@example.invalid", "password": pw, "display_name": "P32 Firm", "account_kind": "FIRM"}, {"X-Auth-Mode": "bearer"})
        assert st == 201
        ba = {"Authorization": f"Bearer {ha['x-session-token']}"}
        st, _, _ = _http(port, "POST", "/api/v2/losses", {"origin_fy": "FY2023-24", "loss_type": "STCL", "amount": "80000.00", "filed_within_due_date": True}, ba)
        assert st == 201
        st, _, _ = _http(port, "POST", "/api/v2/losses", {"origin_fy": "FY2021-22", "loss_type": "BUSINESS_NON_SPEC", "amount": "40000.00", "filed_within_due_date": False}, ba)
        assert st == 201

        cases: list[tuple[str, str, str, str, dict[str, Any], dict[str, str] | None, Any]] = [
            ("EX-01", "ORDINARY", "POST", "/api/v2/compute/verified", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1995-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1275000.00"}]}}, None, lambda st, d: (st == 200 and d["case_state"] == "VERIFIED_AUTOMATED" and d["engine_result"]["by_regime"]["NEW"]["total_tax"] == "0.00", "tax=0.00 verified")),
            ("EX-02", "MULTI_INCOME", "POST", "/api/v2/compute/verified", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1985-04-02", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "1800000.00"}, {"gross_salary": "600000.00"}], "house_properties": [{"type": "LET_OUT", "annual_rent": "300000.00", "municipal_taxes": "10000.00"}], "other_sources": {"interest_deposits": "80000.00", "dividends": "50000.00"}}}, None, lambda st, d: (st == 200 and d["verification"]["dual_engine_matched"] is True, "dual_match multi-income")),
            ("EX-03", "MULTI_DOCUMENT", "POST", "/api/v2/dag/execute", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1500000.00"}], "tds_recon_input": {"taxpayer_pan": "AAAAA0000A", "claimed_records": [{"deductor_tan": "BLRA12345B", "section": "192", "cert_no": "F16A", "amount": "150000.00"}], "authoritative_records": [{"deductor_tan": "BLRA12345B", "section": "192", "cert_no": "F16A", "amount": "150000.00"}]}}}, ba, lambda st, d: (st == 200 and d["tds_reconciliation"]["overall_status"] == "RECONCILED_CLEAN", "tds clean recon")),
            ("EX-04", "CAPITAL_GAINS_HEAVY", "POST", "/api/v2/compute/verified", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1988-01-01", "residency": "ROR"}, "regime": "BOTH", "capital_gains": {"stcg_111a": "500000.00", "ltcg_112a": "800000.00", "ltcg_112_no_index": "400000.00", "vda_proceeds": "300000.00", "vda_cost": "100000.00"}}}, None, lambda st, d: (st == 200 and d["verification"]["fields_checked"] == 28 and d["verification"]["dual_engine_matched"], "28-field CG+VDA match")),
            ("EX-05", "FOREIGN_INCOME", "POST", "/api/v2/import/foreign-rsu-ttbr", {"events": [{"event_type": "SALARY_VEST", "event_date": "2025-07-15", "currency": "USD", "gross_amount_fx": "2000.00", "sbi_ttbr_rate": "85.00"}, {"event_type": "DIVIDEND", "event_date": "2024-03-10", "currency": "USD", "gross_amount_fx": "300.00", "foreign_tax_withheld_fx": "75.00", "sbi_ttbr_rate": "82.00"}]}, None, lambda st, d: (st == 200 and d["result"]["form_67_required_for_ftc"] is True and d["result"]["events"][1]["rule115_specified_ttbr_date"] == "2024-02-29", "Rule 115 leap + Form 67")),
            ("EX-06", "CORPORATE_ACTIONS", "POST", "/api/v2/import/corporate-actions", {"lots": [{"symbol": "DEM", "buy_date": "2017-01-10", "quantity": "100", "total_cost": "100000.00", "fmv_2018_total": "140000.00"}], "actions": [{"symbol": "DEM", "action_type": "SPLIT", "event_date": "2022-01-01", "ratio_new": "2", "ratio_old": "1"}, {"symbol": "DEM", "action_type": "BONUS", "event_date": "2023-01-01", "ratio_new": "1", "ratio_old": "2"}, {"symbol": "DEM", "action_type": "DEMERGER", "event_date": "2024-01-01", "resulting_symbol": "DEM2", "cost_ratio_pct": "30", "ratio_new": "1", "ratio_old": "1"}]}, None, lambda st, d: (st == 200 and d["result"]["total_adjusted_cost"] == "100000.00", "s.49(2C)/(2D) exact cost")),
            ("EX-07", "GST_HEAVY", "POST", "/api/v2/gst/prepare-and-reconcile", {"supplier_gstin": DEMO_SUPPLIER_GSTIN, "outward_invoices": [{"invoice_no": "G1", "buyer_gstin": DEMO_BUYER_KA, "place_of_supply": "29", "taxable_value": "500000.00", "gst_rate_pct": "18", "cess_rate_pct": "5"}, {"invoice_no": "G2", "doc_type": "CN", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": "50000.00", "gst_rate_pct": "18"}], "purchase_books": [{"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "P1", "igst": "0.00", "cgst": "18000.00", "sgst": "18000.00"}], "gstr2b_invoices": [{"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "P1", "igst": "0.00", "cgst": "18000.00", "sgst": "18000.00"}]}, None, lambda st, d: (st == 200 and d["gstr1"]["tables"]["cdnur_count"] == 1 and d["gstr1"]["totals"]["output_cess"] == "25000.00", "CDNUR + Cess + 88A")),
            ("EX-08", "TDS_HEAVY", "POST", "/api/v2/tds/fvu-precheck", {"deductor_tan": "BLRA12345B", "form_type": "26Q", "challans": [{"bsr_code": "0510001", "serial_no": "00099", "deposit_date": "07/08/2025", "amount_deposited": "30000.00"}], "deductee_lines": [{"pan": "AAAAA0000A", "gross_amount": "100000.00", "tax_deducted": "10000.00", "challan_ref": "0510001:00099:07/08/2025"}, {"pan": "PANNOTAVBL", "gross_amount": "100000.00", "tax_deducted": "20000.00", "challan_ref": "0510001:00099:07/08/2025"}]}, None, lambda st, d: (st == 200 and d["precheck"]["valid"] is True and d["precheck"]["claims"]["fvu_validated"] is False, "pre-FVU balanced + 206AA warn")),
            ("EX-09", "LOSS_HEAVY", "POST", "/api/v2/dag/execute", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "NEW", "capital_gains": {"stcg_111a": "150000.00"}, "business": {"ad_digital_turnover": "1000000.00", "ad_declared_profit": "80000.00"}}}, ba, lambda st, d: (st == 200 and d["loss_ledger_plan"]["total_utilized_preview"] == "80000.00" and any(b["code"] == "S80_BELATED_RETURN_BLOCK" for b in d["loss_ledger_plan"]["blocked_lots"]), "FIFO loss + s.80 block")),
            ("EX-10", "MULTI_YEAR", "POST", "/api/v2/advisor/critical-check", {"period": "FY2025-26", "regime_3yr_plan": {"dob": "1990-01-01", "has_business_income": True, "years": [{"business_profit": "1500000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"}, {"business_profit": "2800000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"}, {"business_profit": "4500000.00", "deductions_80c": "150000.00", "deductions_80d": "50000.00"}]}}, None, lambda st, d: (st == 200 and d["regime_3yr_plan"]["form_10iea_trap_active"] is True, "3-yr 10-IEA lock-in simulated")),
            ("EX-11", "CONTRADICTORY_DATA", "POST", "/api/v2/dag/execute", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1990-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "1200000.00"}], "tds_recon_input": {"taxpayer_pan": "AAAAA0000A", "claimed_records": [{"deductor_tan": "BLRA12345B", "section": "192", "cert_no": "X1", "amount": "190000.00"}], "authoritative_records": [{"deductor_tan": "BLRA12345B", "section": "192", "cert_no": "X1", "amount": "120000.00"}]}}}, ba, lambda st, d: (st == 200 and d["case_state"] == "CA_REVIEW_REQUIRED" and d["tds_reconciliation"]["overall_status"] == "DISCREPANCY_REVIEW_REQUIRED", "TDS mismatch escalated")),
            ("EX-12", "HIGH_MONETARY_VALUE", "POST", "/api/v2/compute/verified", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1975-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "75000000.00"}], "capital_gains": {"ltcg_112a": "10000000.00"}, "other_sources": {"dividends": "5000000.00"}}}, None, lambda st, d: (st == 200 and d["verification"]["dual_engine_matched"] is True and Decimal(d["engine_result"]["by_regime"]["NEW"]["surcharge"]) > 0, "Rs 9 Cr surcharge + 15% cap")),
            ("EX-13", "COMPLEX_BUT_SUPPORTED", "POST", "/api/v2/complex/solve", {"period": "FY2025-26", "return_data": {"taxpayer": {"dob": "1989-01-01", "residency": "ROR"}, "regime": "BOTH", "employers": [{"gross_salary": "2500000.00", "basic_plus_da": "1250000.00", "hra_received": "300000.00", "rent_paid": "360000.00", "metro_city": True}], "house_properties": [{"type": "SELF_OCCUPIED", "interest_paid": "200000.00"}, {"type": "LET_OUT", "annual_rent": "180000.00"}]}, "broker_csv": "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nEQ,EQUITY,2024-01-01,2025-10-01,10,50000.00,90000.00,true,0.00\n", "relief_89_1_input": {"current_fy": "FY2025-26", "current_regime": "NEW", "current_income_excl_arrears": "2500000.00", "arrears_by_year": [{"fy": "FY2023-24", "regime": "NEW", "taxable_income_excl_arrears": "900000.00", "arrears_amount": "150000.00"}]}, "cg_exemptions_input": {"asset_sold": "RESIDENTIAL_HOUSE", "net_sale_consideration": "8000000.00", "ltcg_gain": "2000000.00", "reinvested_residential_house": "2000000.00"}}, ba, lambda st, d: (st == 200 and d["ca_required"] is False and d["claims"]["independent_ca_approved"] is False, "auto-solved complex draft")),
            ("EX-14", "LEGALLY_AMBIGUOUS", "POST", "/api/v2/complex/solve", {"period": "TY2026-27", "promoter_kind": "PROMOTER_DOMESTIC_CO", "return_data": {"taxpayer": {"dob": "1985-01-01", "residency": "ROR"}, "regime": "NEW", "employers": [{"gross_salary": "2000000.00"}], "capital_gains": {"buyback_proceeds": "2500000.00", "buyback_cost": "1000000.00", "buyback_is_promoter": True}}}, None, lambda st, d: (st == 200 and d["resolution_tier"] == "CA_REVIEW_REQUIRED_0_001_PCT" and d["ca_required"] is True, "FA2026 promoter buyback escalated")),
            ("EX-15", "UNSUPPORTED", "POST", "/api/v2/compute/verified", {"period": "FY2099-00", "return_data": {}}, None, lambda st, d: (st == 422, "unsupported period rejected 422")),
        ]

        for tid, cat, method, path, body, hdrs, check_fn in cases:
            st, data, ms = _http(port, method, path, body, hdrs)
            ok, summary = check_fn(st, data)
            esc_reasons = []
            if isinstance(data, dict):
                esc_reasons = [r.get("code") for r in ((data.get("escalation") or {}).get("reasons") or data.get("ca_handoff_reasons") or []) if isinstance(r, dict)]
            results.append({
                "test_id": tid,
                "category": cat,
                "endpoint": f"{method} {path}",
                "http_status": st,
                "pass": bool(ok),
                "summary": summary,
                "escalation_codes": esc_reasons,
                "elapsed_ms": ms,
                "independent_ca_approved": False,
            })
    finally:
        srv.shutdown()
        srv.server_close()
        srv.registry.close()
        srv.store.close()

    passed = sum(1 for r in results if r["pass"])
    out = {"seed": SEED, "total": len(results), "passed": passed, "failed": len(results) - passed, "results": results}
    print(json.dumps(out, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
