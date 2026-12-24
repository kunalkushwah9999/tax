"""AutoCA v8 Indian GST (GSTIN Mod-36, GSTR-1, GSTR-2B Recon, GSTR-3B Rule 88A) & TDS (FA2025) Engine.

Exact Decimal paise arithmetic (zero floats). Strictly marked PREPARATION_DRAFT_NOT_GSTN_FILED.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Any

ZERO = Decimal("0.00")
B2CL_THRESHOLD = Decimal("100000.00")  # Notification No. 12/2024-Central Tax (effective 2024-08-01)
MOD36_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
RE_GSTIN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
RE_PAN_ENTITY = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z]$")

STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra & Nagar Haveli and Daman & Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman & Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory",
}

ENTITY_TYPES = {
    "P": "Individual", "C": "Company", "H": "HUF", "F": "Firm / LLP",
    "A": "AOP", "T": "Trust", "B": "BOI", "L": "Local Authority", "J": "AJP", "G": "Government",
}


def _d(v: Any) -> Decimal:
    if v is None or v == "":
        return ZERO
    if isinstance(v, bool):
        raise ValueError(f"Boolean is not a valid monetary value: {v!r}")
    s = str(v).strip()
    if s == "":
        return ZERO
    try:
        dec = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal amount: {v!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal amount rejected: {v!r}")
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _m(v: Decimal) -> str:
    q = v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{ZERO if q == ZERO else q:.2f}"


def _norm_inv(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(raw or "").upper())


def gstin_check_digit(prefix14: str) -> str:
    """Official Indian GSTIN Mod-36 weighted checksum digit."""
    total = 0
    for idx, ch in enumerate(prefix14):
        code = MOD36_CHARS.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        prod = code * factor
        total += (prod // 36) + (prod % 36)
    rem = total % 36
    chk = (36 - rem) % 36
    return MOD36_CHARS[chk]


def validate_gstin(raw: str) -> dict[str, Any]:
    g = str(raw or "").strip().upper()
    if len(g) != 15:
        return {"valid": False, "gstin": g, "error": "GSTIN must be exactly 15 characters"}
    if not RE_GSTIN.fullmatch(g):
        return {"valid": False, "gstin": g, "error": "GSTIN structure invalid (expected SS + PAN + entity + Z + check)"}
    st_code = g[:2]
    if st_code not in STATE_CODES:
        return {"valid": False, "gstin": g, "error": f"Unknown GST state code {st_code}"}
    exp_chk = gstin_check_digit(g[:14])
    if g[14] != exp_chk:
        return {"valid": False, "gstin": g, "error": f"Checksum mismatch (expected check digit {exp_chk!r}, got {g[14]!r})"}
    pan = g[2:12]
    entity_note = ENTITY_TYPES.get(pan[3], "Unknown/Synthetic")
    return {
        "valid": True,
        "gstin": g,
        "state_code": st_code,
        "state_name": STATE_CODES[st_code],
        "pan_embedded": pan,
        "pan_entity_valid": bool(RE_PAN_ENTITY.fullmatch(pan)),
        "entity_type": entity_note,
        "check_digit": exp_chk,
    }


def _tax_split(taxable: Decimal, rate_pct: Decimal, inter_state: bool) -> tuple[Decimal, Decimal, Decimal]:
    total_tax = (taxable * rate_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if inter_state:
        return total_tax, ZERO, ZERO
    cgst = (total_tax / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sgst = total_tax - cgst
    return ZERO, cgst, sgst


def prepare_gstr1(supplier_gstin: str, invoices: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify outward invoices into GSTR-1 Tables (B2B, B2CL >₹1L, B2CS, CDNR) & HSN summary."""
    sg_info = validate_gstin(supplier_gstin)
    sup_state = sg_info["state_code"] if sg_info["valid"] else str(supplier_gstin or "")[:2]

    seen_inv: set[str] = set()
    duplicates: list[str] = []
    b2b: list[dict[str, Any]] = []
    b2cl: list[dict[str, Any]] = []
    b2cs_map: dict[tuple[str, str], dict[str, Decimal]] = {}
    cdnr: list[dict[str, Any]] = []
    hsn_map: dict[str, dict[str, Decimal]] = {}
    out_igst = out_cgst = out_sgst = total_taxable = ZERO

    for inv in invoices[:10_000]:
        inv_no = str(inv.get("invoice_no") or "").strip()
        norm = _norm_inv(inv_no)
        if not norm:
            continue
        inv_type = str(inv.get("doc_type") or "INV").strip().upper()
        dedup_k = f"{inv_type}:{norm}"
        if dedup_k in seen_inv:
            duplicates.append(inv_no)
            continue
        seen_inv.add(dedup_k)

        taxable = _d(inv.get("taxable_value"))
        rate = _d(inv.get("gst_rate_pct", "18"))
        buyer_gstin = str(inv.get("buyer_gstin") or "").strip().upper()
        pos = str(inv.get("place_of_supply") or (buyer_gstin[:2] if len(buyer_gstin) >= 2 else sup_state)).strip()[:2]
        inter = (pos != sup_state)
        sign = Decimal("-1") if inv_type == "CN" else Decimal("1")

        igst, cgst, sgst = _tax_split(taxable, rate, inter)
        inv_val = taxable + igst + cgst + sgst
        out_igst += sign * igst
        out_cgst += sign * cgst
        out_sgst += sign * sgst
        total_taxable += sign * taxable

        rec = {
            "invoice_no": inv_no,
            "date": str(inv.get("date") or ""),
            "buyer_gstin": buyer_gstin,
            "place_of_supply": pos,
            "taxable_value": _m(taxable),
            "gst_rate_pct": _m(rate),
            "igst": _m(igst),
            "cgst": _m(cgst),
            "sgst": _m(sgst),
            "invoice_value": _m(inv_val),
        }
        if inv_type in ("CN", "DN"):
            rec["note_type"] = inv_type
            cdnr.append(rec)
        elif buyer_gstin:
            b2b.append(rec)
        elif inter and inv_val > B2CL_THRESHOLD:
            b2cl.append(rec)
        else:
            bk = (pos, _m(rate))
            slot = b2cs_map.setdefault(bk, {"taxable": ZERO, "igst": ZERO, "cgst": ZERO, "sgst": ZERO})
            slot["taxable"] += taxable
            slot["igst"] += igst
            slot["cgst"] += cgst
            slot["sgst"] += sgst

        hsn = str(inv.get("hsn") or "9983").strip()[:8]
        hs = hsn_map.setdefault(hsn, {"qty": ZERO, "taxable": ZERO, "igst": ZERO, "cgst": ZERO, "sgst": ZERO})
        hs["qty"] += _d(inv.get("qty", "1"))
        hs["taxable"] += sign * taxable
        hs["igst"] += sign * igst
        hs["cgst"] += sign * cgst
        hs["sgst"] += sign * sgst

    return {
        "status": "PREPARATION_DRAFT_NOT_GSTN_FILED",
        "supplier_gstin_check": sg_info,
        "b2cl_threshold_inr": _m(B2CL_THRESHOLD),
        "duplicate_invoices_skipped": duplicates,
        "totals": {
            "taxable_value": _m(total_taxable),
            "output_igst": _m(max(ZERO, out_igst)),
            "output_cgst": _m(max(ZERO, out_cgst)),
            "output_sgst": _m(max(ZERO, out_sgst)),
        },
        "tables": {
            "b2b_count": len(b2b),
            "b2b": b2b[:200],
            "b2cl_count": len(b2cl),
            "b2cl": b2cl[:200],
            "b2cs": [{"pos": k[0], "rate": k[1], **{tk: _m(tv) for tk, tv in v.items()}} for k, v in sorted(b2cs_map.items())],
            "cdnr_count": len(cdnr),
            "cdnr": cdnr[:200],
            "hsn_summary": [{"hsn": k, **{tk: _m(tv) for tk, tv in v.items()}} for k, v in sorted(hsn_map.items())],
        },
        "claims": {"gstn_filed": False, "approved": False},
    }


def apply_rule_88a_itc_setoff(
    out_igst: Decimal,
    out_cgst: Decimal,
    out_sgst: Decimal,
    itc_igst: Decimal,
    itc_cgst: Decimal,
    itc_sgst: Decimal,
) -> dict[str, Any]:
    """Exact CGST Rule 88A / s.49A / s.49B ITC utilization minimizing Electronic Cash Ledger outflow."""
    oi, oc, os_ = max(ZERO, out_igst), max(ZERO, out_cgst), max(ZERO, out_sgst)
    ci, cc, cs = max(ZERO, itc_igst), max(ZERO, itc_cgst), max(ZERO, itc_sgst)
    trace: list[dict[str, str]] = []

    # Step 1: Exhaust IGST credit against Output IGST first
    u_ii = min(ci, oi)
    ci -= u_ii
    oi -= u_ii
    if u_ii > ZERO:
        trace.append({"credit": "IGST", "against": "IGST", "amount": _m(u_ii)})

    # Step 2: Optimal split of remaining IGST credit between Output CGST & SGST (Rule 88A: any order/proportion!)
    # Prioritize whichever head has LESS own credit deficit protection so cash outflow is strictly minimized.
    rem_cgst_gap = max(ZERO, oc - cc)
    rem_sgst_gap = max(ZERO, os_ - cs)
    if rem_cgst_gap >= rem_sgst_gap:
        u_ic = min(ci, rem_cgst_gap) if ci > ZERO else ZERO
        ci -= u_ic; oc -= u_ic
        u_is = min(ci, rem_sgst_gap) if ci > ZERO else ZERO
        ci -= u_is; os_ -= u_is
        # Use any leftover IGST credit against remaining CGST then SGST (saves own CGST/SGST credit for next month!)
        extra_c = min(ci, oc); ci -= extra_c; oc -= extra_c
        extra_s = min(ci, os_); ci -= extra_s; os_ -= extra_s
        u_ic += extra_c
        u_is += extra_s
    else:
        u_is = min(ci, rem_sgst_gap) if ci > ZERO else ZERO
        ci -= u_is; os_ -= u_is
        u_ic = min(ci, rem_cgst_gap) if ci > ZERO else ZERO
        ci -= u_ic; oc -= u_ic
        extra_s = min(ci, os_); ci -= extra_s; os_ -= extra_s
        extra_c = min(ci, oc); ci -= extra_c; oc -= extra_c
        u_is += extra_s
        u_ic += extra_c
    if u_ic > ZERO:
        trace.append({"credit": "IGST", "against": "CGST", "amount": _m(u_ic)})
    if u_is > ZERO:
        trace.append({"credit": "IGST", "against": "SGST", "amount": _m(u_is)})

    # Step 3: CGST credit -> CGST, then IGST (NEVER SGST!)
    u_cc = min(cc, oc); cc -= u_cc; oc -= u_cc
    u_ci = min(cc, oi); cc -= u_ci; oi -= u_ci
    if u_cc > ZERO:
        trace.append({"credit": "CGST", "against": "CGST", "amount": _m(u_cc)})
    if u_ci > ZERO:
        trace.append({"credit": "CGST", "against": "IGST", "amount": _m(u_ci)})

    # Step 4: SGST credit -> SGST, then IGST (NEVER CGST!)
    u_ss = min(cs, os_); cs -= u_ss; os_ -= u_ss
    u_si = min(cs, oi); cs -= u_si; oi -= u_si
    if u_ss > ZERO:
        trace.append({"credit": "SGST", "against": "SGST", "amount": _m(u_ss)})
    if u_si > ZERO:
        trace.append({"credit": "SGST", "against": "IGST", "amount": _m(u_si)})

    cash_total = oi + oc + os_
    return {
        "rule": "CGST Rule 88A (s.49A / s.49B) — IGST exhausted first; CGST↔SGST cross-utilization strictly blocked",
        "cash_payable": {"igst": _m(oi), "cgst": _m(oc), "sgst": _m(os_), "total": _m(cash_total)},
        "closing_itc_balance": {"igst": _m(ci), "cgst": _m(cc), "sgst": _m(cs), "total": _m(ci + cc + cs)},
        "setoff_trace": trace,
    }


def reconcile_gstr2b_and_3b(
    outward_totals: dict[str, Any],
    purchase_books: list[dict[str, Any]],
    gstr2b_invoices: list[dict[str, Any]],
    tolerance_inr: Decimal = Decimal("10.00"),
) -> dict[str, Any]:
    """O(n) GSTR-2B vs Purchase Books reconciliation + Rule 88A GSTR-3B cash liability."""
    idx_2b: dict[tuple[str, str], dict[str, Any]] = {}
    dup_2b: list[str] = []
    for inv in gstr2b_invoices[:20_000]:
        key = (str(inv.get("supplier_gstin") or "").strip().upper(), _norm_inv(str(inv.get("invoice_no") or "")))
        if not key[1]:
            continue
        if key in idx_2b:
            dup_2b.append(f"{key[0]}:{inv.get('invoice_no')}")
            continue
        idx_2b[key] = inv

    matched_keys: set[tuple[str, str]] = set()
    seen_books: set[tuple[str, str]] = set()
    dup_books: list[str] = []
    rows: list[dict[str, Any]] = []
    elig_igst = elig_cgst = elig_sgst = ZERO
    held_itc = ZERO
    counts = {"EXACT_MATCH": 0, "VALUE_MISMATCH": 0, "MISSING_IN_2B_HOLD_ITC": 0, "MISSING_IN_BOOKS": 0}

    for pb in purchase_books[:20_000]:
        sg = str(pb.get("supplier_gstin") or "").strip().upper()
        ino = str(pb.get("invoice_no") or "").strip()
        key = (sg, _norm_inv(ino))
        if not key[1]:
            continue
        if key in seen_books:
            dup_books.append(f"{sg}:{ino}")
            continue
        seen_books.add(key)
        b_igst, b_cgst, b_sgst = _d(pb.get("igst")), _d(pb.get("cgst")), _d(pb.get("sgst"))
        b_tot_tax = b_igst + b_cgst + b_sgst
        p_rec = idx_2b.get(key)
        if p_rec is None:
            counts["MISSING_IN_2B_HOLD_ITC"] += 1
            held_itc += b_tot_tax
            rows.append({"supplier_gstin": sg, "invoice_no": ino, "status": "MISSING_IN_2B_HOLD_ITC", "books_tax": _m(b_tot_tax), "gstr2b_tax": "0.00", "diff": _m(b_tot_tax), "action": "Hold ITC per s.16(2)(aa) until supplier files GSTR-1/IFF."})
            continue
        matched_keys.add(key)
        g_igst, g_cgst, g_sgst = _d(p_rec.get("igst")), _d(p_rec.get("cgst")), _d(p_rec.get("sgst"))
        g_tot_tax = g_igst + g_cgst + g_sgst
        diff = b_tot_tax - g_tot_tax
        head_match = (
            abs(b_igst - g_igst) <= tolerance_inr
            and abs(b_cgst - g_cgst) <= tolerance_inr
            and abs(b_sgst - g_sgst) <= tolerance_inr
        )
        if abs(diff) <= tolerance_inr and head_match:
            counts["EXACT_MATCH"] += 1
            elig_igst += min(b_igst, g_igst)
            elig_cgst += min(b_cgst, g_cgst)
            elig_sgst += min(b_sgst, g_sgst)
            status = "EXACT_MATCH"
            act = "Eligible for GSTR-3B Table 4(A)(5)."
        else:
            counts["VALUE_MISMATCH"] += 1
            # Conservative claim: lower of books & 2B per head; track unclaimable head/value excess as held ITC!
            c_i, c_c, c_s = min(b_igst, g_igst), min(b_cgst, g_cgst), min(b_sgst, g_sgst)
            elig_igst += c_i
            elig_cgst += c_c
            elig_sgst += c_s
            held_itc += max(ZERO, b_tot_tax - (c_i + c_c + c_s))
            status = "VALUE_MISMATCH"
            act = "Head or value mismatch (IGST vs CGST+SGST) — claim lower per head and reconcile supplier GSTR-1."
        if len(rows) < 250:
            rows.append({"supplier_gstin": sg, "invoice_no": ino, "status": status, "books_tax": _m(b_tot_tax), "gstr2b_tax": _m(g_tot_tax), "diff": _m(diff), "action": act})

    for key, g_inv in idx_2b.items():
        if key in matched_keys:
            continue
        counts["MISSING_IN_BOOKS"] += 1
        g_tot = _d(g_inv.get("igst")) + _d(g_inv.get("cgst")) + _d(g_inv.get("sgst"))
        if len(rows) < 250:
            rows.append({"supplier_gstin": key[0], "invoice_no": str(g_inv.get("invoice_no") or ""), "status": "MISSING_IN_BOOKS", "books_tax": "0.00", "gstr2b_tax": _m(g_tot), "diff": _m(-g_tot), "action": "Book missing vendor invoice (if genuine business expense) to claim ITC."})

    setoff = apply_rule_88a_itc_setoff(
        _d(outward_totals.get("output_igst")),
        _d(outward_totals.get("output_cgst")),
        _d(outward_totals.get("output_sgst")),
        elig_igst, elig_cgst, elig_sgst,
    )
    return {
        "status": "PREPARATION_DRAFT_NOT_GSTN_FILED",
        "tolerance_inr": _m(tolerance_inr),
        "counts": counts,
        "duplicate_2b_skipped": dup_2b,
        "eligible_itc": {"igst": _m(elig_igst), "cgst": _m(elig_cgst), "sgst": _m(elig_sgst), "total": _m(elig_igst + elig_cgst + elig_sgst)},
        "held_itc_at_risk": _m(held_itc),
        "gstr3b_setoff": setoff,
        "rows_preview": rows,
        "claims": {"gstn_filed": False, "approved": False},
    }


# Finance Act 2025 TDS section rates & thresholds (FY 2025-26)
TDS_SECTIONS: dict[str, dict[str, Any]] = {
    "194C_IND": {"label": "Contractors — Individual/HUF", "rate": Decimal("1"), "threshold": Decimal("100000.00"), "note": "Single bill >₹30k OR FY aggregate >₹1L"},
    "194C_OTH": {"label": "Contractors — Company/Firm/Others", "rate": Decimal("2"), "threshold": Decimal("100000.00"), "note": "Single bill >₹30k OR FY aggregate >₹1L"},
    "194J_PROF": {"label": "Professional Fees / Royalty", "rate": Decimal("10"), "threshold": Decimal("50000.00"), "note": "Finance Act 2025 threshold raised ₹30k → ₹50k/yr"},
    "194J_TECH": {"label": "Technical Services / Call Centre", "rate": Decimal("2"), "threshold": Decimal("50000.00"), "note": "Finance Act 2025 threshold raised ₹30k → ₹50k/yr"},
    "194I_LAND": {"label": "Rent — Land / Building / Furniture", "rate": Decimal("10"), "threshold": Decimal("50000.00"), "note": "Finance Act 2025: ₹50,000/month (not ₹2.4L/yr)"},
    "194I_PLANT": {"label": "Rent — Plant / Machinery / Equipment", "rate": Decimal("2"), "threshold": Decimal("50000.00"), "note": "Finance Act 2025: ₹50,000/month"},
    "194H": {"label": "Commission / Brokerage", "rate": Decimal("2"), "threshold": Decimal("20000.00"), "note": "Rate 2%, threshold ₹20,000/yr"},
    "194A_BANK": {"label": "Bank / Post Office FD Interest (General)", "rate": Decimal("10"), "threshold": Decimal("50000.00"), "note": "Finance Act 2025: ₹40k → ₹50k/yr"},
    "194A_BANK_SR": {"label": "Bank / Post Office FD Interest (Senior 60+)", "rate": Decimal("10"), "threshold": Decimal("100000.00"), "note": "Finance Act 2025: ₹50k → ₹1,00,000/yr"},
    "194A_OTH": {"label": "Other Interest (Non-Bank)", "rate": Decimal("10"), "threshold": Decimal("10000.00"), "note": "Finance Act 2025: ₹5k → ₹10k/yr"},
    "194S": {"label": "Crypto / VDA Transfer", "rate": Decimal("1"), "threshold": Decimal("50000.00"), "note": "1% on VDA consideration (₹10k for non-specified)"},
}


def compute_tds_compliance(
    section: str,
    amount: Decimal,
    *,
    pan_available: bool = True,
    months_late_deduct: int = 0,
    months_late_deposit: int = 0,
    days_late_return_234e: int = 0,
) -> dict[str, Any]:
    sec_key = str(section or "194J_PROF").strip().upper()
    rule = TDS_SECTIONS.get(sec_key)
    if rule is None:
        raise ValueError(f"Unsupported TDS section: {sec_key}")
    amt = max(ZERO, amount)
    below_thresh = amt <= rule["threshold"]
    base_rate = rule["rate"]
    eff_rate = Decimal("20") if (not pan_available and base_rate < Decimal("20")) else base_rate
    tds_amt = ZERO if below_thresh else (amt * eff_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    int_ded = (tds_amt * Decimal("0.01") * Decimal(max(0, months_late_deduct))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    int_dep = (tds_amt * Decimal("0.015") * Decimal(max(0, months_late_deposit))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    raw_234e = Decimal("200.00") * Decimal(max(0, days_late_return_234e))
    fee_234e = min(tds_amt, raw_234e) if tds_amt > ZERO else ZERO
    return {
        "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
        "section": sec_key,
        "label": rule["label"],
        "rule_note": rule["note"],
        "payment_amount": _m(amt),
        "threshold": _m(rule["threshold"]),
        "applicable": not below_thresh,
        "pan_206aa_triggered": not pan_available,
        "effective_rate_pct": _m(eff_rate),
        "tds_payable": _m(tds_amt),
        "interest_201_1a_late_deduct": _m(int_ded),
        "interest_201_1a_late_deposit": _m(int_dep),
        "late_fee_234e": _m(fee_234e),
        "total_challan_estimate": _m(tds_amt + int_ded + int_dep + fee_234e),
        "claims": {"traces_filed": False, "approved": False},
    }


def _make_valid_gstin(state: str, pan: str, entity_num: str = "1") -> str:
    prefix = f"{state}{pan}{entity_num}Z"
    return prefix + gstin_check_digit(prefix)


DEMO_SUPPLIER_GSTIN = _make_valid_gstin("29", "ABCDE1234F", "1")
DEMO_BUYER_KA = _make_valid_gstin("29", "AAAAA0000A", "1")
DEMO_BUYER_MH = _make_valid_gstin("27", "ZZZZZ9999Z", "1")
DEMO_VENDOR_DL = _make_valid_gstin("07", "ZZZZZ0000Z", "1")

DEMO_GST_PAYLOAD: dict[str, Any] = {
    "supplier_gstin": DEMO_SUPPLIER_GSTIN,
    "outward_invoices": [
        {"invoice_no": "INV-2526-001", "date": "2025-07-05", "buyer_gstin": DEMO_BUYER_KA, "place_of_supply": "29", "taxable_value": "200000.00", "gst_rate_pct": "18", "hsn": "998314"},
        {"invoice_no": "INV-2526-002", "date": "2025-07-12", "buyer_gstin": DEMO_BUYER_MH, "place_of_supply": "27", "taxable_value": "150000.00", "gst_rate_pct": "18", "hsn": "998314"},
        {"invoice_no": "INV-2526-003", "date": "2025-07-18", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": "110000.00", "gst_rate_pct": "18", "hsn": "998314"},
        {"invoice_no": "INV-2526-004", "date": "2025-07-21", "buyer_gstin": "", "place_of_supply": "29", "taxable_value": "25000.00", "gst_rate_pct": "18", "hsn": "998314"},
    ],
    "purchase_books": [
        {"supplier_gstin": DEMO_VENDOR_DL, "invoice_no": "VND-101", "igst": "18000.00", "cgst": "0.00", "sgst": "0.00"},
        {"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "VND-102", "igst": "0.00", "cgst": "9000.00", "sgst": "9000.00"},
        {"supplier_gstin": DEMO_BUYER_MH, "invoice_no": "VND-103", "igst": "7200.00", "cgst": "0.00", "sgst": "0.00"},
    ],
    "gstr2b_invoices": [
        {"supplier_gstin": DEMO_VENDOR_DL, "invoice_no": "VND-101", "igst": "18000.00", "cgst": "0.00", "sgst": "0.00"},
        {"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "VND-102", "igst": "0.00", "cgst": "8000.00", "sgst": "8000.00"},
        {"supplier_gstin": DEMO_VENDOR_DL, "invoice_no": "VND-199", "igst": "3600.00", "cgst": "0.00", "sgst": "0.00"},
    ],
}
