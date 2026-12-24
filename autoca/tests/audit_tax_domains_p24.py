#!/usr/bin/env python3
"""Phase 24 Complete Indian Tax Domain Autonomous Audit (1,650 real-HTTP + oracle cases).

Covers 8 domains with deterministic seed 20261224 against an isolated ephemeral
AutoCA server (SQLite :memory:):
  1. GST (300): GSTIN Mod-36, GSTR-1 B2B/B2CL/B2CS/CDNR/CDNUR, Rule 88A exact
     cash minimization, GSTR-2B recon, negative/invalid value rejection.
  2. TDS/TCS (250): All 11 Finance Act 2025 sections, s.206AA, s.201(1A),
     s.234E cap, negative value rejection, multi-source tds_recon.
  3. ITR Schedules & Validation (300): Draft schedule sums, s.288A/B, form
     selection, preflight blockers (114AAA/3CD/10-IEA/10E/67), schema fuzzing.
  4. Capital Gains FIFO & Grandfathering (200): 12m/24m calendar-month & leap-day
     rules, s.55(2)(ac) 31-Jan-2018 grandfathering, s.50AA, F&O, intraday, VDA,
     missing dates, negative/invalid values.
  5. Business 44AD/44ADA/44AB/F&O (150): 5% cash thresholds, 6%/8%/50% floors,
     audit flags, Form 10-IEA, dual-engine match.
  6. Regime Comparison & Period Validation (150): FY2025-26 vs TY2026-27 buyback
     switch, NR/RNOR 87A ban, belated 139(4), senior/super-senior slabs.
  7. Cross-Domain Complex Combos (150): 5 multi-head scenarios end-to-end across
     compute/verified, dag/execute, export/itr-draft, eri/preflight, GST & TDS.
  8. Taxpayer Classification & Invalid/Contradictory (150): Form 16/AIS/Bank
     parsers, negative inputs across heads, UNKNOWN escalation, malformed JSON.

Outputs JSON summary to --out (optional) with every unique defect grouped by bug code.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import http.client
import json
from pathlib import Path
import random
import sys
import threading
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from autoca.backend import eri_adapter, tds_recon
from autoca.backend.server import create_server

D = Decimal
ZERO = D("0.00")
VALID_STATE_CODES = {
    "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14",
    "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "26", "27", "29", "30",
    "31", "32", "33", "34", "35", "36", "37", "38", "97",
}
MOD36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VALID_GST_SLABS = (D("0"), D("0.25"), D("3"), D("5"), D("12"), D("18"), D("28"), D("40"))


def _q2(x: Decimal) -> Decimal:
    return x.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def _m(x: Decimal) -> str:
    q = _q2(x)
    return f"{ZERO if q == ZERO else q:.2f}"


def _oracle_mod36_digit(prefix14: str) -> str:
    # Independent double-weight alternating sum formula from CBIC GSTIN spec
    s = 0
    for i, ch in enumerate(prefix14):
        v = MOD36.index(ch)
        p = v * (2 if (i & 1) else 1)
        q, r = divmod(p, 36)
        s += q + r
    return MOD36[(36 - (s % 36)) % 36]


def _make_gstin(st: str, pan: str, entity: str = "1") -> str:
    pref = f"{st}{pan}{entity}Z"
    return pref + _oracle_mod36_digit(pref)


def _synth_pan(rng: random.Random, entity: str = "P") -> str:
    letters = "ABCFGHJKLMNPQRSTVWXYZ"
    return (
        "".join(rng.choice(letters) for _ in range(3))
        + entity
        + rng.choice(letters)
        + f"{rng.randint(1000, 9999)}"
        + rng.choice(letters)
    )


def _synth_tan(rng: random.Random) -> str:
    letters = "ABCFGHJKLMNPQRSTVWXYZ"
    return "".join(rng.choice(letters) for _ in range(4)) + f"{rng.randint(10000, 99999)}" + rng.choice(letters)


def _oracle_rule_88a_min_cash(oi: Decimal, oc: Decimal, os_: Decimal, ci: Decimal, cc: Decimal, cs: Decimal) -> Decimal:
    """Independent exact grid/analytic minimum cash payable under s.49A/49B/Rule 88A.

    IGST credit must first offset output IGST; leftover IGST credit may split arbitrarily
    between output CGST (u_ic) and output SGST (u_is) with u_ic + u_is <= rem_ci.
    CGST credit offsets remaining CGST then IGST (never SGST); SGST offsets SGST then IGST.
    """
    oi, oc, os_ = max(ZERO, oi), max(ZERO, oc), max(ZERO, os_)
    ci, cc, cs = max(ZERO, ci), max(ZERO, cc), max(ZERO, cs)
    u_ii = min(ci, oi)
    rem_ci = ci - u_ii
    rem_oi = oi - u_ii
    # Test critical breakpoints for u_ic: 0, rem_ci, oc, max(0, oc-cc), rem_ci - os_, rem_ci - max(0, os_-cs)
    cands = {
        ZERO,
        min(rem_ci, oc),
        min(rem_ci, max(ZERO, oc - cc)),
        max(ZERO, rem_ci - min(rem_ci, os_)),
        max(ZERO, rem_ci - min(rem_ci, max(ZERO, os_ - cs))),
    }
    best = None
    for u_ic in cands:
        u_is = min(rem_ci - u_ic, os_)
        o_i2, o_c2, o_s2 = rem_oi, oc - u_ic, os_ - u_is
        c_c = cc
        c_s = cs
        u_cc = min(c_c, o_c2); c_c -= u_cc; o_c2 -= u_cc
        u_ci = min(c_c, o_i2); c_c -= u_ci; o_i2 -= u_ci
        u_ss = min(c_s, o_s2); c_s -= u_ss; o_s2 -= u_ss
        u_si = min(c_s, o_i2); c_s -= u_si; o_i2 -= u_si
        tot = o_i2 + o_c2 + o_s2
        if best is None or tot < best:
            best = tot
    return best if best is not None else ZERO


def _round_10(v: Decimal) -> Decimal:
    # Statutory s.288A / s.288B: ignore paise FIRST (truncate), then >=5 rounds up to nearest 10
    if v <= ZERO:
        return ZERO
    v_int = int(v)
    rem = v_int % 10
    return D(v_int + (10 - rem) if rem >= 5 else v_int - rem)


class HttpClient:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port

    def req(self, method: str, path: str, body: Any = None, raw_body: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, Any]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=15)
        try:
            hdrs = {"Accept": "application/json"}
            data: bytes | None = raw_body
            if body is not None and raw_body is None:
                data = json.dumps(body).encode("utf-8")
                hdrs["Content-Type"] = "application/json"
            if headers:
                hdrs.update(headers)
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = raw.decode("utf-8", errors="replace")
            return resp.status, parsed
        finally:
            conn.close()


class Recorder:
    def __init__(self) -> None:
        self.domain_counts: Counter[str] = Counter()
        self.domain_pass: Counter[str] = Counter()
        self.domain_fail: Counter[str] = Counter()
        self.defects: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.latencies_ms: dict[str, list[float]] = defaultdict(list)  # not money

    def check(self, domain: str, case_id: str, ok: bool, bug_code: str = "", detail: str = "", sample: Any = None) -> None:
        self.domain_counts[domain] += 1
        if ok:
            self.domain_pass[domain] += 1
        else:
            self.domain_fail[domain] += 1
            bucket = self.defects[bug_code or "UNCLASSIFIED"]
            if len(bucket) < 5:
                bucket.append({"case_id": case_id, "domain": domain, "detail": detail, "sample": sample})


def run_gst_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "GST"
    valid_states = sorted(VALID_STATE_CODES)
    # 1..80: GSTIN validation (40 valid, 40 invalid)
    for i in range(40):
        st = rng.choice(valid_states)
        pan = _synth_pan(rng, rng.choice("PCHFATBLJG"))
        g = _make_gstin(st, pan, str(rng.randint(1, 9)))
        t0 = time.perf_counter()
        code, resp = cli.req("POST", "/api/v2/gst/validate-gstin", {"gstin": g.lower() if i % 5 == 0 else g})
        rec.latencies_ms[dom].append((time.perf_counter() - t0) * 1000)  # not money
        ok = code == 200 and resp.get("result", {}).get("valid") is True and resp["result"].get("state_code") == st
        rec.check(dom, f"GST-{i+1:03d}", ok, "GST-GSTIN-VALID-FAIL", f"valid GSTIN rejected: {g} -> {resp}")

    bad_states = ["00", "25", "28", "39", "98", "99"]
    for i in range(40):
        st = rng.choice(valid_states)
        pan = _synth_pan(rng)
        good = _make_gstin(st, pan, "1")
        if i % 4 == 0:
            bad = good[:-1] + MOD36[(MOD36.index(good[-1]) + 1) % 36]
        elif i % 4 == 1:
            bad = rng.choice(bad_states) + good[2:]
            bad = bad[:14] + _oracle_mod36_digit(bad[:14])
        elif i % 4 == 2:
            bad = good[:13] + "X" + _oracle_mod36_digit(good[:13] + "X")
        else:
            bad = good[:-1] if i % 8 == 3 else good + "A"
        code, resp = cli.req("POST", "/api/v2/gst/validate-gstin", {"gstin": bad})
        ok = code == 200 and resp.get("result", {}).get("valid") is False
        rec.check(dom, f"GST-{41+i:03d}", ok, "GST-GSTIN-INVALID-ACCEPTED", f"bad GSTIN accepted: {bad} -> {resp}")

    # 81..150: GSTR-1 classification, B2CL exact ₹1L boundary, all GST slabs, duplicate skip, CN/DN
    sup_gstin = _make_gstin("29", _synth_pan(rng, "C"), "1")
    buyer_ka = _make_gstin("29", _synth_pan(rng, "P"), "1")
    buyer_mh = _make_gstin("27", _synth_pan(rng, "F"), "1")
    boundary_cases = [
        (D("99999.99"), D("0"), "b2cs"),
        (D("100000.00"), D("0"), "b2cs"),
        (D("100000.01"), D("0"), "b2cl"),
        (D("84745.76"), D("18"), "b2cs"),   # 84745.76 * 1.18 = 99999.9968 -> 100000.00 exact B2CS!
        (D("84745.77"), D("18"), "b2cl"),   # 84745.77 * 1.18 = 100000.0086 -> 100000.01 B2CL!
    ]
    for idx, (val, rate, exp_tbl) in enumerate(boundary_cases):
        payload = {
            "supplier_gstin": sup_gstin,
            "outward_invoices": [{"invoice_no": f"B-{idx}", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": str(val), "gst_rate_pct": str(rate)}],
        }
        code, resp = cli.req("POST", "/api/v2/gst/prepare-and-reconcile", payload)
        tables = (resp.get("gstr1") or {}).get("tables") or {} if isinstance(resp, dict) else {}
        got_tbl = "b2cl" if tables.get("b2cl_count") == 1 else ("b2cs" if tables.get("b2cs") else "other")
        rec.check(dom, f"GST-{81+idx:03d}", code == 200 and got_tbl == exp_tbl, "GST-B2CL-BOUNDARY", f"val={val} rate={rate} exp={exp_tbl} got={got_tbl}")

    for i in range(65):
        slab = VALID_GST_SLABS[i % len(VALID_GST_SLABS)]
        inter = (i % 2 == 0)
        pos = "27" if inter else "29"
        tv = D(rng.randint(1000, 300000)) / D("1")
        buyer = buyer_mh if (i % 3 == 0 and inter) else (buyer_ka if i % 3 == 0 else "")
        invs = [
            {"invoice_no": f"S-{i}-1", "buyer_gstin": buyer, "place_of_supply": pos, "taxable_value": _m(tv), "gst_rate_pct": str(slab), "hsn": "998314"},
            {"invoice_no": f"S-{i}-1", "buyer_gstin": buyer, "place_of_supply": pos, "taxable_value": _m(tv), "gst_rate_pct": str(slab), "hsn": "998314"},
        ]
        code, resp = cli.req("POST", "/api/v2/gst/prepare-and-reconcile", {"supplier_gstin": sup_gstin, "outward_invoices": invs})
        tot_tax = _q2(tv * slab / D("100"))
        if inter:
            exp_i, exp_c, exp_s = tot_tax, ZERO, ZERO
        else:
            exp_c = _q2(tot_tax / D("2"))
            exp_s = tot_tax - exp_c
            exp_i = ZERO
        g1 = resp.get("gstr1", {}) if isinstance(resp, dict) else {}
        t = g1.get("totals", {})
        ok = (
            code == 200
            and t.get("output_igst") == _m(exp_i)
            and t.get("output_cgst") == _m(exp_c)
            and t.get("output_sgst") == _m(exp_s)
            and len(g1.get("duplicate_invoices_skipped", [])) == 1
        )
        rec.check(dom, f"GST-{86+i:03d}", ok, "GST-GSTR1-MATH-DUP", f"slab={slab} inter={inter} got={t}")

    # 151..240: Rule 88A exact minimum cash outflow + GSTR-2B reconciliation (90 cases)
    for i in range(90):
        oi = D(rng.randint(0, 50000))
        oc = D(rng.randint(0, 50000))
        os_ = D(rng.randint(0, 50000))
        ci = D(rng.randint(0, 60000))
        cc = D(rng.randint(0, 60000))
        cs = D(rng.randint(0, 60000))
        # Manufacture outward taxable matching oi, oc, os_ via 100% rate? Use 18% invoices? Easier: pass exact taxable = tax/0.18? No, 10% rate gives exact integer!
        # Or put exact GST via rate=10% and taxable=oi*10, oc*10+os_*10 (keep oc==os_ for intra)
        os_sym = oc
        invs = []
        if oi > 0:
            invs.append({"invoice_no": f"R-I-{i}", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": _m(oi * 10), "gst_rate_pct": "10"})
        if oc > 0:
            invs.append({"invoice_no": f"R-C-{i}", "buyer_gstin": buyer_ka, "place_of_supply": "29", "taxable_value": _m(oc * 5), "gst_rate_pct": "20"})
            # Wait: 20% non-standard? Use 10% -> total tax = (oc*2)*10% -> wait oc*20 * 10% = 2*oc -> cgst=oc, sgst=oc!
            invs[-1] = {"invoice_no": f"R-C-{i}", "buyer_gstin": buyer_ka, "place_of_supply": "29", "taxable_value": _m(oc * 20), "gst_rate_pct": "10"}
        pb = [
            {"supplier_gstin": buyer_mh, "invoice_no": f"P1-{i}", "igst": _m(ci), "cgst": "0.00", "sgst": "0.00"},
            {"supplier_gstin": buyer_ka, "invoice_no": f"P2-{i}", "igst": "0.00", "cgst": _m(cc), "sgst": _m(cs)},
        ]
        g2b = list(pb)
        if i % 3 == 0:
            # Inject duplicate in purchase books to check duplicate_books_skipped reporting!
            pb.append(pb[0])
        if i % 5 == 0:
            # Head mismatch: IGST in books vs CGST+SGST in 2B
            pb.append({"supplier_gstin": buyer_mh, "invoice_no": f"HM-{i}", "igst": "1000.00", "cgst": "0.00", "sgst": "0.00"})
            g2b.append({"supplier_gstin": buyer_mh, "invoice_no": f"HM-{i}", "igst": "0.00", "cgst": "500.00", "sgst": "500.00"})
        if i % 7 == 0:
            # Missing in 2B -> held ITC
            pb.append({"supplier_gstin": buyer_mh, "invoice_no": f"M2B-{i}", "igst": "2000.00", "cgst": "0.00", "sgst": "0.00"})
        code, resp = cli.req("POST", "/api/v2/gst/prepare-and-reconcile", {"supplier_gstin": sup_gstin, "outward_invoices": invs, "purchase_books": pb, "gstr2b_invoices": g2b})
        g3 = resp.get("gstr3b_recon", {}) if isinstance(resp, dict) else {}
        cash_got = D(g3.get("gstr3b_setoff", {}).get("cash_payable", {}).get("total", "-1"))
        exp_cash = _oracle_rule_88a_min_cash(oi, oc, os_sym, ci, cc, cs)
        # Ensure zero CGST<->SGST cross-utilization in trace
        trace = g3.get("gstr3b_setoff", {}).get("setoff_trace", [])
        cross_bad = any((t["credit"], t["against"]) in (("CGST", "SGST"), ("SGST", "CGST")) for t in trace)
        dup_reported = True
        if i % 3 == 0:
            dup_reported = "duplicate_books_skipped" in g3 and len(g3.get("duplicate_books_skipped", [])) == 1
        if not dup_reported:
            rec.check(dom, f"GST-{151+i:03d}", False, "GST-DUP-BOOKS-OMITTED", "dup_books computed internally but omitted from API response")
        elif i % 5 == 0 and g3.get("counts", {}).get("VALUE_MISMATCH", 0) < 1:
            rec.check(dom, f"GST-{151+i:03d}", False, "GST-HEAD-MISMATCH-NOT-FLAGGED", f"got counts={g3.get('counts')}")
        elif i % 7 == 0 and D(g3.get("held_itc_at_risk", "0")) < D("2000.00"):
            rec.check(dom, f"GST-{151+i:03d}", False, "GST-MISSING-2B-NOT-HELD", f"held={g3.get('held_itc_at_risk')}")
        else:
            rec.check(dom, f"GST-{151+i:03d}", code == 200 and cash_got == exp_cash and not cross_bad, "GST-RULE88A-SUBOPTIMAL", f"exp={exp_cash} got={cash_got} cross={cross_bad}")

    # 241..300: Adversarial / Invalid GST inputs (60 cases)
    # Test negative taxable_value, negative rate, rate > 40, invalid doc_type, invalid POS, invalid buyer_gstin warning, B2C CN in cdnr, negative tolerance, negative purchase tax, CN > INV net clamping
    adv_tests = [
        ("GST-NEG-TAXABLE", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N1", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "-50000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 422),
        ("GST-NEG-RATE", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N2", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "10000.00", "gst_rate_pct": "-18"}]}, lambda c, r: c == 422),
        ("GST-RATE-OVER-40", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N3", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "10000.00", "gst_rate_pct": "75"}]}, lambda c, r: c == 422),
        ("GST-BAD-DOCTYPE", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N4", "doc_type": "BOGUS", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "10000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 422),
        ("GST-BAD-POS", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N5", "buyer_gstin": "", "place_of_supply": "99", "taxable_value": "10000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 422),
        ("GST-NEG-QTY", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "N6", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "10000.00", "gst_rate_pct": "18", "qty": "-5"}]}, lambda c, r: c == 422),
        ("GST-NEG-TOLERANCE", {"supplier_gstin": sup_gstin, "outward_invoices": [], "tolerance_inr": "-10.00"}, lambda c, r: c == 422),
        ("GST-NEG-PURCHASE-ITC", {"supplier_gstin": sup_gstin, "outward_invoices": [], "purchase_books": [{"supplier_gstin": buyer_mh, "invoice_no": "P1", "igst": "-500.00", "cgst": "0", "sgst": "0"}], "gstr2b_invoices": []}, lambda c, r: c == 422),
        ("GST-B2C-CN-IN-CDNR", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "CN1", "doc_type": "CN", "buyer_gstin": "", "place_of_supply": "29", "taxable_value": "5000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 200 and r.get("gstr1", {}).get("tables", {}).get("cdnr_count", 0) == 0),
        ("GST-EXCESS-CN-CLAMPED", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "CN2", "doc_type": "CN", "buyer_gstin": buyer_mh, "place_of_supply": "27", "taxable_value": "5000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 200 and "net_credit_note_excess_igst" in (r.get("gstr1", {}).get("totals") or {})),
        ("GST-BAD-BUYER-GSTIN-UNWARNED", {"supplier_gstin": sup_gstin, "outward_invoices": [{"invoice_no": "B9", "buyer_gstin": "29INVALID123456", "place_of_supply": "29", "taxable_value": "5000.00", "gst_rate_pct": "18"}]}, lambda c, r: c == 422 or bool((r.get("gstr1") or {}).get("invalid_buyer_gstins"))),
        ("GST-ZERO-TOLERANCE-OVERRIDDEN", {"supplier_gstin": sup_gstin, "outward_invoices": [], "tolerance_inr": 0, "purchase_books": [{"supplier_gstin": buyer_mh, "invoice_no": "T1", "igst": "100.00", "cgst": "0", "sgst": "0"}], "gstr2b_invoices": [{"supplier_gstin": buyer_mh, "invoice_no": "T1", "igst": "99.00", "cgst": "0", "sgst": "0"}]}, lambda c, r: c == 200 and r.get("gstr3b_recon", {}).get("tolerance_inr") == "0.00" and r.get("gstr3b_recon", {}).get("counts", {}).get("VALUE_MISMATCH") == 1),
    ]
    for i in range(60):
        bcode, payload, pred = adv_tests[i % len(adv_tests)]
        code, resp = cli.req("POST", "/api/v2/gst/prepare-and-reconcile", payload)
        rec.check(dom, f"GST-{241+i:03d}", pred(code, resp), bcode, f"status={code} resp_keys={list(resp.keys()) if isinstance(resp, dict) else resp}")


def run_tds_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "TDS"
    sections = {
        "194C_IND": (D("1"), D("100000.00")),
        "194C_OTH": (D("2"), D("100000.00")),
        "194J_PROF": (D("10"), D("50000.00")),
        "194J_TECH": (D("2"), D("50000.00")),
        "194I_LAND": (D("10"), D("50000.00")),
        "194I_PLANT": (D("2"), D("50000.00")),
        "194H": (D("2"), D("20000.00")),
        "194A_BANK": (D("10"), D("50000.00")),
        "194A_BANK_SR": (D("10"), D("100000.00")),
        "194A_OTH": (D("10"), D("10000.00")),
        "194S": (D("1"), D("50000.00")),
    }
    idx = 0
    # 1..165: Boundary & rate sweep across all 11 sections (15 per section)
    for sec, (rate, thresh) in sections.items():
        amts = [ZERO, thresh - D("0.01"), thresh, thresh + D("0.01"), thresh * D("2"), D(rng.randint(120000, 950000))]
        for k in range(15):
            idx += 1
            amt = amts[k % len(amts)]
            pan_ok = (k % 3 != 0)
            m_ded = k % 4
            m_dep = k % 3
            d_234e = 0 if k % 2 == 0 else rng.randint(1, 500)
            t0 = time.perf_counter()
            code, resp = cli.req("POST", "/api/v2/tds/compute", {
                "section": sec, "amount": _m(amt), "pan_available": pan_ok,
                "months_late_deduct": m_ded, "months_late_deposit": m_dep, "days_late_return_234e": d_234e,
            })
            rec.latencies_ms[dom].append((time.perf_counter() - t0) * 1000)  # not money
            eff = D("20") if (not pan_ok and rate < D("20")) else rate
            exp_tds = ZERO if amt <= thresh else _q2(amt * eff / D("100"))
            exp_ded = _q2(exp_tds * D("0.01") * m_ded)
            exp_dep = _q2(exp_tds * D("0.015") * m_dep)
            exp_234e = min(exp_tds, D("200.00") * d_234e) if exp_tds > 0 else ZERO
            t = resp.get("tds", {}) if isinstance(resp, dict) else {}
            ok = (
                code == 200
                and t.get("tds_payable") == _m(exp_tds)
                and t.get("interest_201_1a_late_deduct") == _m(exp_ded)
                and t.get("interest_201_1a_late_deposit") == _m(exp_dep)
                and t.get("late_fee_234e") == _m(exp_234e)
                and t.get("total_challan_estimate") == _m(exp_tds + exp_ded + exp_dep + exp_234e)
            )
            rec.check(dom, f"TDS-{idx:03d}", ok, "TDS-MATH-MISMATCH", f"sec={sec} amt={amt} got={t}")

    # 166..195: Negative, unsupported & 194C single-bill >30k checks (30 cases)
    bad_tds = [
        ("TDS-NEG-AMOUNT", {"section": "194J_PROF", "amount": "-75000.00"}, 422),
        ("TDS-NEG-LATE-DEDUCT", {"section": "194J_PROF", "amount": "75000.00", "months_late_deduct": -2}, 422),
        ("TDS-NEG-LATE-DEPOSIT", {"section": "194J_PROF", "amount": "75000.00", "months_late_deposit": -3}, 422),
        ("TDS-NEG-234E-DAYS", {"section": "194J_PROF", "amount": "75000.00", "days_late_return_234e": -10}, 422),
        ("TDS-UNSUPPORTED-SEC", {"section": "194XYZ", "amount": "75000.00"}, 422),
        ("TDS-BAD-BOOL", {"section": "194J_PROF", "amount": "75000.00", "pan_available": "yes"}, 422),
        ("TDS-194C-SINGLE-BILL", {"section": "194C_IND", "amount": "35000.00", "single_bill_amount": "35000.00"}, 200),
    ]
    for k in range(30):
        idx += 1
        bcode, payload, exp_c = bad_tds[k % len(bad_tds)]
        code, resp = cli.req("POST", "/api/v2/tds/compute", payload)
        ok = code == exp_c
        if bcode == "TDS-194C-SINGLE-BILL" and ok:
            ok = resp.get("tds", {}).get("applicable") is True and resp.get("tds", {}).get("tds_payable") == "350.00"
        rec.check(dom, f"TDS-{idx:03d}", ok, bcode, f"expected {exp_c} got {code}: {resp}")

    # 196..250: O(N) multi-source tds_recon audit (55 cases)
    for k in range(55):
        idx += 1
        pan = _synth_pan(rng, "P")
        tan1, tan2 = _synth_tan(rng), _synth_tan(rng)
        c_rows = [
            {"deductor_tan": tan1, "pan": pan, "section": "192", "period": "FY2025-26", "cert_no": f"C1-{k}", "amount": "50000.00"},
            {"deductor_tan": tan1, "pan": pan, "section": "192", "period": "FY2025-26", "cert_no": f"C1-{k}", "amount": "50000.00"},  # exact dup
            {"deductor_tan": tan2, "pan": pan, "section": "194A", "period": "FY2025-26", "cert_no": f"C2-{k}", "amount": "12000.00"},
        ]
        a_rows = [
            {"deductor_tan": tan1, "pan": pan, "section": "192", "period": "FY2025-26", "cert_no": f"A1-{k}", "amount": "50000.00"},
        ]
        if k % 4 == 0:
            a_rows.append({"deductor_tan": tan2, "pan": pan, "section": "194A", "period": "FY2025-26", "cert_no": f"A2-{k}", "amount": "8000.00"})
            exp_conf, exp_held = "58000.00", "4000.00"
        elif k % 4 == 1:
            c_rows.append({"deductor_tan": tan2, "pan": _synth_pan(rng, "P"), "section": "194J", "period": "FY2025-26", "cert_no": "BAD", "amount": "5000.00"})
            exp_conf, exp_held = "50000.00", "12000.00"
        elif k % 4 == 2:
            c_rows.append({"deductor_tan": tan2, "pan": pan, "section": "194J", "period": "FY2024-25", "cert_no": "OLD", "amount": "3000.00"})
            exp_conf, exp_held = "50000.00", "12000.00"
        else:
            c_rows.append({"deductor_tan": "BADTAN", "pan": pan, "section": "194J", "period": "FY2025-26", "cert_no": "T", "amount": "1000.00"})
            exp_conf, exp_held = "50000.00", "12000.00"
        res = tds_recon.reconcile_tax_credits(taxpayer_pan=pan, period="FY2025-26", claimed_records=c_rows, authoritative_records=a_rows)
        ok = (
            res["confirmed_credit_total"] == exp_conf
            and res["held_unmatched_claimed_total"] == exp_held
            and res["duplicates_dropped"]["claimed"] == 1
            and res["claims"]["unmatched_credits_auto_confirmed"] is False
            and res["overall_status"] == "DISCREPANCY_REVIEW_REQUIRED"
        )
        rec.check(dom, f"TDS-{idx:03d}", ok, "TDS-RECON-MISMATCH", f"got={res}")


def _base_return(rng: random.Random, *, period: str = "FY2025-26", gross_sal: int = 1200000) -> dict[str, Any]:
    return {
        "period": period,
        "profile": {"residency": "RESIDENT", "age_category": "NORMAL"},
        "filing": {"filing_date": "2026-07-15" if period == "FY2025-26" else "2027-07-15", "due_date": "2026-07-31" if period == "FY2025-26" else "2027-07-31"},
        "employers": [{"gross_salary": f"{gross_sal}.00"}],
        "other_sources": {"interest_savings": f"{rng.randint(0, 15000)}.00", "interest_deposits": f"{rng.randint(0, 40000)}.00"},
        "deductions": {"80C": f"{rng.randint(0, 150000)}.00", "80D": f"{rng.randint(0, 25000)}.00"},
        "credits": {"tds": f"{rng.randint(0, 80000)}.00"},
    }


def run_itr_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "ITR"
    # 1..160: Draft ITR schedule cross-checks + arithmetic invariants
    for i in range(160):
        per = "FY2025-26" if i % 2 == 0 else "TY2026-27"
        ret = _base_return(rng, period=per, gross_sal=rng.randint(400000, 4000000))
        if i % 4 == 1:
            ret["capital_gains"] = {"stcg_111a": "80000.00", "ltcg_112a": "225000.00"}
        elif i % 4 == 2:
            ret["business"] = {"ad_digital_turnover": "8000000.00", "ad_cash_turnover": "200000.00", "ad_declared_profit": "550000.00"}
        elif i % 4 == 3:
            ret["business"] = {"regular_net_profit": "600000.00", "regular_turnover": "15000000.00", "regular_digital_receipts": "0.00"}
        t0 = time.perf_counter()
        code, doc = cli.req("POST", "/api/v2/export/itr-draft", ret)
        rec.latencies_ms[dom].append((time.perf_counter() - t0) * 1000)  # not money
        if code != 200 or not isinstance(doc, dict):
            rec.check(dom, f"ITR-{i+1:03d}", False, "ITR-EXPORT-HTTP", f"code={code} doc={doc}")
            continue
        sch = eri_adapter.validate_draft_itr_schedule_schema(doc)
        ti = doc["PartB_TI"]
        tti = doc["PartB_TTI"]
        s_net = D(doc["Schedule_S"]["net_salary"])
        hp_t = D(doc["Schedule_HP"]["hp_taxable"])
        bp = doc["Schedule_BP"]
        bp_tot = D(bp["presumptive_44AD"]) + D(bp["presumptive_44ADA"]) + D(bp["regular_and_fno_net"]) + max(ZERO, D(bp["speculative_net"]))
        cg = doc["Schedule_CG"]
        # GTI includes gross 112A (per Indian ITR PartB_TI), deducts VIA only from normal income
        cg_gti = D(cg["stcg_normal"]) + D(cg["stcg_111A_20pct"]) + D(cg["ltcg_112A_gross"]) + D(cg["ltcg_112_no_index_12_5pct"]) + D(cg["ltcg_112_indexed_20pct"]) + D(cg["vda_115BBH_30pct"])
        os_ = doc["Schedule_OS"]
        os_tot = D(os_["other_sources_normal"]) + D(os_["dividends_15pct_sc_cap"]) + D(os_["winnings_115BB_30pct"]) + D(os_["online_games_115BBJ_30pct"])
        head_sum = s_net + hp_t + bp_tot + cg_gti + os_tot
        gti = D(ti["gross_total_income"])
        via = D(ti["chapter_via_deductions"])
        ex_112a = D(cg["ltcg_112A_gross"]) - D(cg["ltcg_112A_taxable_above_1_25L"])
        ti_r = D(ti["total_income_rounded_288A"])
        tax_r = D(tti["total_tax_288B"])
        raw_tax = D(tti["slab_tax"]) + D(tti["special_rate_tax"]) - D(tti["rebate_87A"]) - D(tti["marginal_relief_87A"]) + D(tti["surcharge"]) + D(tti["cess_4pct"])
        ok = (
            sch["valid"]
            and head_sum == gti
            and _round_10(max(ZERO, gti - ex_112a - via)) == ti_r
            and _round_10(max(ZERO, raw_tax)) == tax_r
            and doc["claims"] == {"approved": False, "filing_ready": False, "official_utility_verified": False}
        )
        rec.check(dom, f"ITR-{i+1:03d}", ok, "ITR-SCHEDULE-INVARIANT", f"sch={sch['errors']} heads={head_sum} gti={gti} raw_tax={raw_tax} tax_r={tax_r}")

    # 161..240: Preflight blockers & non-bypass checks (80 cases)
    good_meta = {"pan": _synth_pan(rng, "P"), "aadhaar_linked": True, "bank_ifsc": "SBIN0001234", "bank_account": "123456789012"}
    pf_cases = [
        ("ok", _base_return(rng), good_meta, True, ""),
        ("bad_pan", _base_return(rng), {**good_meta, "pan": "BADPAN1234"}, False, "INVALID_PAN"),
        ("no_aadhaar", _base_return(rng), {**good_meta, "aadhaar_linked": False}, False, "AADHAAR_PAN_LINK"),
        ("str_aadhaar", _base_return(rng), {**good_meta, "aadhaar_linked": "true"}, False, "AADHAAR_PAN_LINK"),
        ("bad_ifsc", _base_return(rng), {**good_meta, "bank_ifsc": "BADIFSC"}, False, "INVALID_IFSC"),
        ("bad_acct", _base_return(rng), {**good_meta, "bank_account": "123"}, False, "INVALID_BANK_ACCOUNT"),
        ("miss_3cd", {**_base_return(rng), "business": {"regular_net_profit": "900000.00", "regular_turnover": "20000000.00", "regular_digital_receipts": "0.00"}}, good_meta, False, "FORM_3CD_MISSING"),
        ("miss_10e", {**_base_return(rng), "credits": {"relief_89_1": "5000.00"}}, good_meta, False, "FORM_10E_MISSING"),
        ("miss_67", {**_base_return(rng), "credits": {"ftc_form67": "2000.00"}}, good_meta, False, "FORM_67_MISSING"),
        ("str_form67_bypass", {**_base_return(rng), "credits": {"ftc_form67": "2000.00"}}, {**good_meta, "form_67_filed": "true"}, False, "FORM_67_MISSING"),
    ]
    for i in range(80):
        tag, ret, meta, exp_ok, exp_blk = pf_cases[i % len(pf_cases)]
        code, resp = cli.req("POST", "/api/v2/eri/preflight", {"return_data": ret, "filing_meta": meta, "sandbox_submit": (tag == "ok")})
        pf = resp.get("preflight", {}) if isinstance(resp, dict) else {}
        blks = {b["code"] for b in pf.get("blockers", [])}
        ok = (
            code == 200
            and pf.get("preflight_ok_for_sandbox") is exp_ok
            and (not exp_blk or exp_blk in blks)
            and pf.get("claims", {}).get("official_cbdt_schema") is False
            and pf.get("claims", {}).get("filing_ready") is False
        )
        if tag == "ok":
            ok = ok and (resp.get("sandbox_receipt") or {}).get("official_filing") is False and (resp.get("sandbox_receipt") or {}).get("accepted") is True
        rec.check(dom, f"ITR-{161+i:03d}", ok, "ITR-PREFLIGHT-GATE", f"tag={tag} pf={pf}")

    # 241..300: Direct schema tamper fuzzing (60 cases)
    code, template = cli.req("POST", "/api/v2/export/itr-draft", _base_return(rng))
    for i in range(60):
        bad = json.loads(json.dumps(template))
        mode = i % 6
        if mode == 0:
            bad["claims"]["approved"] = True
        elif mode == 1:
            bad["extra_injected"] = "x"
        elif mode == 2:
            bad["PartB_TI"]["total_income_rounded_288A"] = "12345.00"
        elif mode == 3:
            bad["PartB_TTI"]["total_tax_288B"] = "9999.00"
        elif mode == 4:
            bad["meta"]["period"] = "FY2099-00"
        else:
            bad["meta"]["recommended_form"] = "ITR-7"
        chk = eri_adapter.validate_draft_itr_schedule_schema(bad)
        rec.check(dom, f"ITR-{241+i:03d}", chk["valid"] is False, "ITR-SCHEMA-TAMPER-ACCEPTED", f"mode={mode} accepted")


def run_cg_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "CG"
    idx = 0
    # 1..50: Exact 12-mo / 24-mo calendar-month & leap-year boundaries via broker CSV
    dt_cases = [
        ("EQUITY", "2024-02-28", "2025-02-28", "stcg_111a"),
        ("EQUITY", "2024-02-28", "2025-03-01", "ltcg_112a"),
        ("EQUITY", "2024-02-29", "2025-02-28", "stcg_111a"),
        ("EQUITY", "2024-02-29", "2025-03-01", "ltcg_112a"),
        ("GOLD", "2023-05-10", "2025-05-10", "stcg_normal"),
        ("GOLD", "2023-05-10", "2025-05-11", "ltcg_112_no_index"),
        ("DEBT_MF", "2021-01-01", "2025-10-01", "stcg_normal"),  # s.50AA always slab!
        ("CRYPTO", "2020-01-01", "2025-10-01", "vda_proceeds"),
        ("EQUITY", "2025-08-01", "2025-08-01", "speculative_net_profit"),
        ("FNO", "2025-08-01", "2025-08-05", "fno_net_profit"),
    ]
    for k in range(50):
        idx += 1
        at, bd, sd, exp_key = dt_cases[k % len(dt_cases)]
        stt = "true" if at == "EQUITY" else "false"
        csv_txt = f"symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nTEST, {at},{bd},{sd},10,100000.00,150000.00,{stt},0.00\n".replace(", ", ",")
        t0 = time.perf_counter()
        code, resp = cli.req("POST", "/api/v2/import/broker-csv", {"csv_text": csv_txt})
        rec.latencies_ms[dom].append((time.perf_counter() - t0) * 1000)  # not money
        imp = resp.get("imported", {}) if isinstance(resp, dict) else {}
        cg = imp.get("capital_gains", {})
        biz = imp.get("business", {})
        got_val = biz.get(exp_key) if exp_key in biz else cg.get(exp_key)
        exp_val = "150000.00" if exp_key == "vda_proceeds" else "50000.00"
        rec.check(dom, f"CG-{idx:03d}", code == 200 and got_val == exp_val, "CG-HOLDING-BUCKET", f"at={at} {bd}->{sd} exp={exp_key}:{exp_val} got={cg}/{biz}")

    # 51..110: s.55(2)(ac) 31-Jan-2018 grandfathering (all 3 orderings + post-Jan-31-2018 ignored)
    for k in range(60):
        idx += 1
        buy = D(rng.randint(40000, 140000))
        fmv = D(rng.randint(40000, 200000))
        sell = D(rng.randint(40000, 220000))
        b_dt = "2018-01-31" if k % 3 != 2 else "2018-02-01"
        csv_txt = f"symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nGF{k},EQUITY,{b_dt},2025-10-15,10,{_m(buy)},{_m(sell)},true,{_m(fmv)}\n"
        code, resp = cli.req("POST", "/api/v2/import/broker-csv", {"csv_text": csv_txt})
        eff_cost = max(buy, min(fmv, sell)) if b_dt == "2018-01-31" else buy
        exp_gain = sell - eff_cost
        got = (resp.get("imported") or {}).get("capital_gains", {}).get("ltcg_112a") if isinstance(resp, dict) else None
        rec.check(dom, f"CG-{idx:03d}", code == 200 and got == _m(exp_gain), "CG-GRANDFATHERING-MATH", f"b={buy} f={fmv} s={sell} dt={b_dt} exp={_m(exp_gain)} got={got}")

    # 111..155: Raw BUY/SELL FIFO tradebook + F&O absolute-PnL turnover (45 cases)
    for k in range(45):
        idx += 1
        q1, p1 = rng.randint(20, 60), rng.randint(500, 900)
        fmv_u = p1 + rng.randint(100, 300)
        q2, p2 = rng.randint(20, 60), rng.randint(1200, 1600)
        qs = q1 + rng.randint(5, q2)
        ps = rng.randint(1300, 2000)
        # First lot grandfathered (2017-01-15 -> 2025-11-05), second lot STCG (2025-01-10 -> 2025-11-05)
        csv_txt = (
            "trade_date,symbol,side,quantity,price,asset_type,stt_paid,fmv_2018\n"
            f"2017-01-15,SYM{k},BUY,{q1},{p1}.00,EQUITY,true,{fmv_u}.00\n"
            f"2025-01-10,SYM{k},BUY,{q2},{p2}.00,EQUITY,true,0.00\n"
            f"2025-11-05,SYM{k},SELL,{qs},{ps}.00,EQUITY,true,0.00\n"
        )
        code, resp = cli.req("POST", "/api/v2/import/broker-csv", {"csv_text": csv_txt})
        lt_cost = max(D(q1 * p1), min(D(q1 * fmv_u), D(q1 * ps)))
        exp_lt = D(q1 * ps) - lt_cost
        st_q = qs - q1
        exp_st = D(st_q * (ps - p2))
        cg = (resp.get("imported") or {}).get("capital_gains", {}) if isinstance(resp, dict) else {}
        ok = code == 200 and cg.get("ltcg_112a") == _m(exp_lt) and cg.get("stcg_111a") == _m(exp_st)
        rec.check(dom, f"CG-{idx:03d}", ok, "CG-FIFO-LOT-MATCH", f"exp_lt={_m(exp_lt)} exp_st={_m(exp_st)} got={cg}")

    # 156..200: Missing dates, unmatched SELL, negative buy/sell/qty, reversed dates (45 cases)
    cg_adv = [
        ("CG-NEG-BUY-VAL", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2024-01-01,2025-10-01,10,-5000.00,15000.00,true,0\n", lambda c, r: c == 422),
        ("CG-NEG-SELL-VAL", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2024-01-01,2025-10-01,10,5000.00,-15000.00,true,0\n", lambda c, r: c == 422),
        ("CG-NEG-QTY", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2024-01-01,2025-10-01,-10,5000.00,15000.00,true,0\n", lambda c, r: c == 422),
        ("CG-MISSING-BUYDATE-NO-WARN", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,,2025-10-01,10,5000.00,15000.00,true,0\n", lambda c, r: c == 200 and len((r.get("imported") or {}).get("warnings", [])) >= 1),
        ("CG-REVERSED-DATES-NO-WARN", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2025-11-01,2025-10-01,10,5000.00,15000.00,true,0\n", lambda c, r: c == 200 and len((r.get("imported") or {}).get("warnings", [])) >= 1),
        ("CG-UNMATCHED-SELL-WARN", "trade_date,symbol,side,quantity,price,asset_type,stt_paid,fmv_2018\n2025-11-05,MISS,SELL,10,500.00,EQUITY,true,0\n", lambda c, r: c == 200 and any("Unmatched SELL" in w for w in (r.get("imported") or {}).get("warnings", []))),
        ("CG-NEG-FMV-2018", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2017-01-01,2025-10-01,10,5000.00,15000.00,true,-100.00\n", lambda c, r: c == 422),
        ("CG-FNO-ABS-TURNOVER", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nF1,FNO,2025-08-01,2025-08-02,10,100000,80000,true,0\nF2,FNO,2025-08-03,2025-08-04,10,100000,115000,true,0\n", lambda c, r: c == 200 and (r.get("imported") or {}).get("business", {}).get("fno_turnover") == "35000.00" and (r.get("imported") or {}).get("business", {}).get("fno_net_profit") == "-5000.00"),
        ("CG-MISSING-BUYDATE-GF", "symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total\nX,EQUITY,2025-01-01,,10,5000.00,15000.00,true,0\n", lambda c, r: c == 200 and len((r.get("imported") or {}).get("warnings", [])) >= 1),
    ]
    for k in range(45):
        idx += 1
        bcode, csv_txt, pred = cg_adv[k % len(cg_adv)]
        code, resp = cli.req("POST", "/api/v2/import/broker-csv", {"csv_text": csv_txt})
        rec.check(dom, f"CG-{idx:03d}", pred(code, resp), bcode, f"status={code} resp={str(resp)[:160]}")


def run_business_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "BIZ_44AD"
    # 150 cases covering 44AD (2Cr/3Cr 5% cash, 6%/8%), 44ADA (50L/75L 5% cash, 50%), 44AB, Form 10-IEA
    for i in range(150):
        mode = i % 5
        if mode == 0:
            # 44AD digital+cash boundary around 5% cash & 2Cr/3Cr
            tot = rng.choice([20000000, 20000001, 25000000, 30000000, 30000001])
            cash_pct = rng.choice([0, 4, 5, 6])
            cash = (tot * cash_pct) // 100
            dig = tot - cash
            decl = _q2(D(dig) * D("0.06") + D(cash) * D("0.08"))
            req = {"period": "FY2025-26", "business": {"ad_digital_turnover": _m(D(dig)), "ad_cash_turnover": _m(D(cash)), "ad_declared_profit": _m(decl)}}
            exp_audit = tot > 30000000 or (tot > 20000000 and D(cash) * 100 > D(tot) * 5)
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            er = resp.get("engine_result", {}) if isinstance(resp, dict) else {}
            ver = resp.get("verification", {}) if isinstance(resp, dict) else {}
            r_new = (er.get("by_regime") or {}).get("NEW", {})
            r_old = (er.get("by_regime") or {}).get("OLD", {})
            ok = (
                code == 200
                and ver.get("dual_engine_matched") is True
                and D(r_new.get("biz_44ad", "-1")) == decl
                and r_old.get("form_10iea_required") is True
                and r_new.get("form_10iea_required") is False
            )
            if ok and bool(r_new.get("audit_44ab_required")) != exp_audit:
                rec.check(dom, f"BIZ-{i+1:03d}", False, "BIZ-44AD-AUDIT-FLAG", f"tot={tot} cash={cash} exp_audit={exp_audit} got={r_new.get('audit_44ab_required')}")
            else:
                rec.check(dom, f"BIZ-{i+1:03d}", ok, "BIZ-44AD-DUAL-ENGINE", f"got={r_new.get('biz_44ad')} ver={ver.get('dual_engine_matched')}")
        elif mode == 1:
            # 44ADA 50L / 75L boundary
            tot = rng.choice([5000000, 5000001, 6500000, 7500000, 7500001])
            cash_pct = rng.choice([0, 5, 6])
            cash = (tot * cash_pct) // 100
            decl = _q2(D(tot) * D("0.50"))
            req = {"period": "FY2025-26", "business": {"ada_gross_receipts": _m(D(tot)), "ada_cash_receipts": _m(D(cash)), "ada_declared_profit": _m(decl)}}
            exp_audit = tot > 7500000 or (tot > 5000000 and D(cash) * 100 > D(tot) * 5)
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            er = resp.get("engine_result", {}) if isinstance(resp, dict) else {}
            ver = resp.get("verification", {}) if isinstance(resp, dict) else {}
            r_new = (er.get("by_regime") or {}).get("NEW", {})
            ok = code == 200 and ver.get("dual_engine_matched") is True and D(r_new.get("biz_44ada", "-1")) == decl
            if ok and bool(r_new.get("audit_44ab_required")) != exp_audit:
                rec.check(dom, f"BIZ-{i+1:03d}", False, "BIZ-44ADA-AUDIT-FLAG", f"tot={tot} cash={cash} exp_audit={exp_audit} got={r_new.get('audit_44ab_required')}")
            else:
                rec.check(dom, f"BIZ-{i+1:03d}", ok, "BIZ-44ADA-DUAL-ENGINE", f"got={r_new.get('biz_44ada')} ver={ver.get('dual_engine_matched')}")
        elif mode == 2:
            # Declared profit ABOVE statutory floor must preserve declared profit
            dig = rng.randint(1000000, 10000000)
            decl = _q2(D(dig) * D("0.15"))
            req = {"period": "FY2025-26", "business": {"ad_digital_turnover": _m(D(dig)), "ad_declared_profit": _m(decl)}}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            ver = resp.get("verification", {}) if isinstance(resp, dict) else {}
            r_new = (resp.get("engine_result", {}).get("by_regime") or {}).get("NEW", {})
            rec.check(dom, f"BIZ-{i+1:03d}", code == 200 and ver.get("dual_engine_matched") is True and D(r_new.get("biz_44ad", "-1")) == decl, "BIZ-44AD-DECLARED-HIGHER", f"exp={decl} got={r_new.get('biz_44ad')}")
        elif mode == 3:
            # Declared profit BELOW 6% digital floor must clamp UP to 6% floor
            dig = 5000000
            decl = D("100000.00")  # 2% < 6% (300000)
            req = {"period": "FY2025-26", "business": {"ad_digital_turnover": _m(D(dig)), "ad_declared_profit": _m(decl)}}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            ver = resp.get("verification", {}) if isinstance(resp, dict) else {}
            r_new = (resp.get("engine_result", {}).get("by_regime") or {}).get("NEW", {})
            rec.check(dom, f"BIZ-{i+1:03d}", code == 200 and ver.get("dual_engine_matched") is True and D(r_new.get("biz_44ad", "0")) >= D("300000.00"), "BIZ-44AD-FLOOR-BYPASS", f"got={r_new.get('biz_44ad')}")
        else:
            # Regular business 1Cr / 10Cr (95% digital) + exchange F&O (>10Cr) audit thresholds
            to = rng.choice([9999999, 10000001, 99999999, 100000001])
            dig95 = (i % 2 == 0)
            dig_amt = to if dig95 else 0
            exp_audit = to > 100000000 or (to > 10000000 and not dig95)
            req = {"period": "FY2025-26", "business": {"regular_turnover": _m(D(to)), "regular_digital_receipts": _m(D(dig_amt)), "regular_net_profit": "450000.00"}}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            ver = resp.get("verification", {}) if isinstance(resp, dict) else {}
            r_new = (resp.get("engine_result", {}).get("by_regime") or {}).get("NEW", {})
            ok = code == 200 and ver.get("dual_engine_matched") is True and bool(r_new.get("audit_44ab_required")) == exp_audit
            rec.check(dom, f"BIZ-{i+1:03d}", ok, "BIZ-44AB-AUDIT-FLAG", f"to={to} dig95={dig95} exp={exp_audit} got={r_new.get('audit_44ab_required')}")


def run_regime_period_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "REGIME_PERIOD"
    for i in range(150):
        mode = i % 5
        if mode == 0:
            # Buyback switch: FY2025-26 deemed dividend (OS) vs TY2026-27 CG!
            proc = rng.randint(200000, 1500000)
            cost = rng.randint(100000, proc)
            r1 = {"period": "FY2025-26", "employers": [{"gross_salary": "1000000.00"}], "capital_gains": {"buyback_proceeds": f"{proc}.00", "buyback_cost": f"{cost}.00", "buyback_is_ltcg": True}}
            r2 = {**r1, "period": "TY2026-27"}
            c1, b1 = cli.req("POST", "/api/v2/compute/verified", r1)
            c2, b2 = cli.req("POST", "/api/v2/compute/verified", r2)
            ok = (
                c1 == 200 and c2 == 200
                and b1["verification"]["dual_engine_matched"] is True
                and b2["verification"]["dual_engine_matched"] is True
                and b1["engine_result"]["act"] == "ITA_1961"
                and b2["engine_result"]["act"] == "ITA_2025"
                and D(b1["engine_result"]["by_regime"]["NEW"]["dividends"]) == D(proc)
                and D(b2["engine_result"]["by_regime"]["NEW"]["dividends"]) == ZERO
            )
            rec.check(dom, f"REG-{i+1:03d}", ok, "REG-BUYBACK-TRANSITION", f"fy_div={b1.get('engine_result', {}).get('by_regime', {}).get('NEW', {}).get('dividends')} ty_div={b2.get('engine_result', {}).get('by_regime', {}).get('NEW', {}).get('dividends')}")
        elif mode == 1:
            # NR is barred from s.87A rebate; RNOR IS resident u/s 6 (eligible for 87A!)
            res = rng.choice(["NR", "RNOR"])
            sal = rng.randint(500000, 1100000)
            req = {"period": "FY2025-26", "taxpayer": {"residency": res}, "employers": [{"gross_salary": f"{sal}.00"}]}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            r_new = (resp.get("engine_result", {}).get("by_regime") or {}).get("NEW", {})
            if res == "NR":
                ok = code == 200 and resp.get("verification", {}).get("dual_engine_matched") is True and D(r_new.get("rebate_87a", "1")) == ZERO and D(r_new.get("total_tax", "0")) > ZERO
            else:
                ok = code == 200 and resp.get("verification", {}).get("dual_engine_matched") is True and D(r_new.get("total_tax", "1")) == ZERO
            rec.check(dom, f"REG-{i+1:03d}", ok, "REG-NR-87A-LEAK", f"res={res} rebate={r_new.get('rebate_87a')} tax={r_new.get('total_tax')}")
        elif mode == 2:
            # Senior (60-79) and Super Senior (80+) OLD regime exemption slabs
            dob = rng.choice(["1960-01-01", "1940-01-01"])
            req = {"period": "FY2025-26", "taxpayer": {"residency": "ROR", "dob": dob}, "employers": [{"gross_salary": "550000.00"}]}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            r_old = (resp.get("engine_result", {}).get("by_regime") or {}).get("OLD", {})
            ok = code == 200 and resp.get("verification", {}).get("dual_engine_matched") is True and D(r_old.get("standard_deduction", "0")) == D("50000.00")
            rec.check(dom, f"REG-{i+1:03d}", ok, "REG-SENIOR-SLAB", f"dob={dob} std={r_old.get('standard_deduction')}")
        elif mode == 3:
            # Belated return s.139(4) levies 234F
            req = {"period": "FY2025-26", "filing": {"return_type": "BELATED", "filing_date": "2026-10-15", "due_date": "2026-07-31"}, "employers": [{"gross_salary": "1800000.00"}], "deductions": {"80C": "150000.00", "80D": "50000.00"}}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            er = resp.get("engine_result", {}) if isinstance(resp, dict) else {}
            r_new = (er.get("by_regime") or {}).get("NEW", {})
            ok = code == 200 and resp.get("verification", {}).get("dual_engine_matched") is True and er.get("filing_type") == "BELATED" and D(r_new.get("fee_234f", "0")) == D("5000.00")
            rec.check(dom, f"REG-{i+1:03d}", ok, "REG-BELATED-139-4", f"ft={er.get('filing_type')} 234f={r_new.get('fee_234f')}")
        else:
            # Unsupported periods must fail closed (422)
            bad_per = rng.choice(["FY2024-25", "FY2023-24", "FY2099-00", "TY2025-26", ""])
            req = {"period": bad_per, "employers": [{"gross_salary": "1000000.00"}]}
            code, resp = cli.req("POST", "/api/v2/compute/verified", req)
            rec.check(dom, f"REG-{i+1:03d}", code == 422, "REG-UNSUPPORTED-PERIOD", f"per={bad_per!r} code={code}")


def run_complex_combos(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "COMPLEX_COMBO"
    for i in range(150):
        scen = i % 5
        per = "FY2025-26" if i % 2 == 0 else "TY2026-27"
        if scen == 0:
            # Multi-employer + arrears + 3 bank interest + HP let-out + Ch VIA + TDS
            ret = {
                "period": per,
                "employers": [{"gross_salary": "1800000.00", "hra_received": "300000.00", "basic_plus_da": "900000.00", "rent_paid": "360000.00", "metro_city": True}, {"gross_salary": "900000.00"}],
                "house_properties": [{"type": "LET_OUT", "annual_rent": "480000.00", "municipal_tax": "20000.00", "loan_interest": "250000.00"}],
                "other_sources": {"interest_savings": "14000.00", "interest_deposits": "65000.00", "dividends": "40000.00"},
                "deductions": {"80C": "150000.00", "80D": "25000.00", "80CCD_1B": "50000.00"},
                "credits": {"tds": "350000.00", "advance_tax": "50000.00"},
            }
        elif scen == 1:
            # HNI surcharge + equity CG (111A/112A) + VDA + dividends cap
            ret = {
                "period": per,
                "employers": [{"gross_salary": "6500000.00"}],
                "capital_gains": {"stcg_111a": "400000.00", "ltcg_112a": "900000.00", "vda_proceeds": "500000.00", "vda_cost": "200000.00"},
                "other_sources": {"dividends": "300000.00"},
                "credits": {"tds": "1800000.00"},
            }
        elif scen == 2:
            # Founder: 44ADA + F&O + brought-forward losses
            ret = {
                "period": per,
                "business": {"ada_gross_receipts": "6000000.00", "ada_declared_profit": "3200000.00", "fno_turnover": "25000000.00", "fno_net_profit": "300000.00"},
                "losses": {"bf_ltcl": "150000.00"},
                "capital_gains": {"ltcg_112a": "500000.00"},
                "credits": {"tds": "300000.00"},
            }
        elif scen == 3:
            # NRI with Indian rent, equity CG, FD interest (no 87A)
            ret = {
                "period": per,
                "taxpayer": {"residency": "NR"},
                "house_properties": [{"type": "LET_OUT", "annual_rent": "360000.00", "municipal_taxes": "12000.00", "interest_paid": "100000.00"}],
                "capital_gains": {"ltcg_112a": "400000.00", "stcg_111a": "150000.00"},
                "other_sources": {"interest_deposits": "80000.00"},
                "credits": {"tds": "120000.00"},
            }
        else:
            # Full stack: Salary + HP + 44AD + CG + VDA + Dividends + Ded + TDS
            ret = {
                "period": per,
                "employers": [{"gross_salary": f"{rng.randint(800000, 3000000)}.00"}],
                "business": {"ad_digital_turnover": "4000000.00", "ad_declared_profit": "280000.00"},
                "capital_gains": {"stcg_111a": "120000.00", "ltcg_112a": "300000.00", "vda_proceeds": "100000.00", "vda_cost": "40000.00"},
                "other_sources": {"interest_deposits": "45000.00", "dividends": "25000.00"},
                "deductions": {"80C": "150000.00"},
                "credits": {"tds": "250000.00"},
            }
        t0 = time.perf_counter()
        c_v, b_v = cli.req("POST", "/api/v2/compute/verified", ret)
        c_d, b_d = cli.req("POST", "/api/v2/dag/execute", {"return_data": ret})
        c_e, b_e = cli.req("POST", "/api/v2/export/itr-draft", ret)
        rec.latencies_ms[dom].append((time.perf_counter() - t0) * 1000)  # not money
        sch = eri_adapter.validate_draft_itr_schedule_schema(b_e) if c_e == 200 else {"valid": False}
        ok = (
            c_v == 200 and b_v.get("verification", {}).get("dual_engine_matched") is True
            and b_v.get("claims", {}).get("independent_ca_approved") is False
            and c_d == 200 and b_d.get("ok") is True and len(b_d.get("node_trace", [])) == 15
            and c_e == 200 and sch.get("valid") is True
        )
        rec.check(dom, f"CMP-{i+1:03d}", ok, "COMPLEX-COMBO-FAIL", f"scen={scen} cv={c_v} cd={c_d} ce={c_e} match={b_v.get('verification', {}).get('dual_engine_matched') if isinstance(b_v, dict) else None} sch={sch.get('valid')}")


def run_classification_audit(cli: HttpClient, rec: Recorder, rng: random.Random) -> None:
    dom = "CLASSIFICATION_INVALID"
    bad_cases: list[tuple[str, str, Any, Any]] = [
        ("CLS-BAD-RESIDENCY", "/api/v2/compute/verified", {"period": "FY2025-26", "taxpayer": {"residency": "ALIEN"}, "employers": [{"gross_salary": "1000000.00"}]}, 422),
        ("CLS-BAD-AGE-CAT", "/api/v2/compute/verified", {"period": "FY2025-26", "taxpayer": {"age_category": "CENTURION"}, "employers": [{"gross_salary": "1000000.00"}]}, 422),
        ("CLS-NEG-SALARY", "/api/v2/compute/verified", {"period": "FY2025-26", "employers": [{"gross_salary": "-500000.00"}]}, 422),
        ("CLS-NEG-DIVIDENDS", "/api/v2/compute/verified", {"period": "FY2025-26", "other_sources": {"dividends": "-50000.00"}}, 422),
        ("CLS-NEG-INT-FD", "/api/v2/compute/verified", {"period": "FY2025-26", "other_sources": {"interest_deposits": "-10000.00"}}, 422),
        ("CLS-NEG-80C", "/api/v2/compute/verified", {"period": "FY2025-26", "deductions": {"80C": "-50000.00"}}, 422),
        ("CLS-NEG-TDS", "/api/v2/compute/verified", {"period": "FY2025-26", "credits": {"tds": "-20000.00"}}, 422),
        ("CLS-FORM16-NEG-SAL", "/api/v2/import/form16", {"raw_text": '{"gross_salary": "-100000.00", "tds": "5000.00"}'}, 422),
        ("CLS-FORM16-FLOAT", "/api/v2/import/form16", {"raw_text": '{"gross_salary": 100000.5}'}, 422),
        ("CLS-AIS-DUP-KEY", "/api/v2/import/ais", {"raw_text": '{"salary": "100.00", "salary": "200.00"}'}, 422),
        ("CLS-AIS-NEG-TDS", "/api/v2/import/ais", {"raw_text": '{"entries": [{"code": "TDS-192", "amount": "100000.00", "tds": "-5000.00"}]}'}, 422),
        ("CLS-FORM16-BOM", "/api/v2/import/form16", {"raw_text": '\ufeff{"gross_salary": "100000.00"}'}, 422),
        ("CLS-UNKNOWN-INCOME-ESCALATE", "/api/v2/compute/verified", {"period": "FY2025-26", "income_completeness": "UNKNOWN", "employers": [{"gross_salary": "900000.00"}]}, 200),
        ("CLS-VDA-NO-LOSS-OFFSET", "/api/v2/compute/verified", {"period": "FY2025-26", "employers": [{"gross_salary": "1000000.00"}], "capital_gains": {"vda_proceeds": "100000.00", "vda_cost": "300000.00"}}, 200),
        ("CLS-NON-SCALAR-SAL", "/api/v2/compute/verified", {"period": "FY2025-26", "employers": [{"gross_salary": ["1000000.00"]}]}, 422),
    ]
    for i in range(150):
        bcode, path, payload, exp_status = bad_cases[i % len(bad_cases)]
        code, resp = cli.req("POST", path, payload)
        ok = code == exp_status
        if bcode == "CLS-UNKNOWN-INCOME-ESCALATE" and ok:
            ok = resp.get("escalation", {}).get("required") is True and resp.get("case_state") == "CA_REVIEW_REQUIRED"
        elif bcode == "CLS-VDA-NO-LOSS-OFFSET" and ok:
            r_new = (resp.get("engine_result", {}).get("by_regime") or {}).get("NEW", {})
            ok = D(r_new.get("cg_vda_115bbh", "1")) == ZERO and resp.get("verification", {}).get("dual_engine_matched") is True
        rec.check(dom, f"CLS-{i+1:03d}", ok, bcode, f"expected {exp_status} got {code}: {str(resp)[:160]}")


def _pct(vals: list[float], p: float) -> float:  # not money
    if not vals:
        return 0.0  # not money
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))  # not money
    return round(s[idx], 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=4)
    srv.rate_limiter.max_requests = 50000
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    cli = HttpClient("127.0.0.1", port)
    rec = Recorder()
    t0 = time.perf_counter()
    try:
        run_gst_audit(cli, rec, rng)
        run_tds_audit(cli, rec, rng)
        run_itr_audit(cli, rec, rng)
        run_cg_audit(cli, rec, rng)
        run_business_audit(cli, rec, rng)
        run_regime_period_audit(cli, rec, rng)
        run_complex_combos(cli, rec, rng)
        run_classification_audit(cli, rec, rng)
    finally:
        srv.shutdown()
        srv.server_close()

    elapsed = round(time.perf_counter() - t0, 3)
    tot = sum(rec.domain_counts.values())
    passed = sum(rec.domain_pass.values())
    failed = sum(rec.domain_fail.values())
    summary = {
        "seed": args.seed,
        "elapsed_s": elapsed,
        "total_cases": tot,
        "passed": passed,
        "failed": failed,
        "domains": {
            d: {
                "total": rec.domain_counts[d],
                "passed": rec.domain_pass[d],
                "failed": rec.domain_fail[d],
                "p50_ms": _pct(rec.latencies_ms[d], 50.0),  # not money
                "p95_ms": _pct(rec.latencies_ms[d], 95.0),  # not money
            }
            for d in sorted(rec.domain_counts)
        },
        "defect_counts": {k: sum(1 for _ in ()) for k in ()},
        "unique_defects": {k: v for k, v in sorted(rec.defects.items())},
    }
    del summary["defect_counts"]
    print(json.dumps({
        "elapsed_s": elapsed,
        "total_cases": tot,
        "passed": passed,
        "failed": failed,
        "domains": summary["domains"],
        "unique_defect_codes": sorted(rec.defects.keys()),
    }, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
