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


_RE_NON_ALNUM = re.compile(r"[^A-Z0-9]+")


def _norm_inv(raw: str) -> str:
    s = str(raw or "")
    if s and s.isascii() and s.isalnum() and s.isupper():
        return s
    return _RE_NON_ALNUM.sub("", s.upper())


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


STANDARD_GST_RATES = frozenset({
    Decimal("0.00"), Decimal("0.25"), Decimal("3.00"), Decimal("5.00"),
    Decimal("12.00"), Decimal("18.00"), Decimal("28.00"), Decimal("40.00"),
})
VALID_DOC_TYPES = frozenset({"INV", "CN", "DN"})


def prepare_gstr1(supplier_gstin: str, invoices: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify outward invoices into GSTR-1 Tables (B2B, B2CL >₹1L, B2CS, CDNR, CDNUR) & HSN summary."""
    sg_info = validate_gstin(supplier_gstin)
    sup_state = sg_info["state_code"] if sg_info["valid"] else str(supplier_gstin or "").strip()[:2]

    seen_inv: set[str] = set()
    buyer_gstin_valid_cache: dict[str, bool] = {}
    duplicates: list[str] = []
    invalid_buyer_gstins: list[str] = []
    non_standard_rates: list[str] = []
    b2b: list[dict[str, Any]] = []
    b2cl: list[dict[str, Any]] = []
    b2cs_map: dict[tuple[str, str], dict[str, Decimal]] = {}
    cdnr: list[dict[str, Any]] = []
    cdnur: list[dict[str, Any]] = []
    hsn_map: dict[str, dict[str, Decimal]] = {}
    out_igst = out_cgst = out_sgst = out_cess = total_taxable = ZERO

    if len(invoices) > 10_000:
        raise ValueError(f"GSTR-1 batch exceeds 10,000 invoice limit ({len(invoices)}); split into smaller batches instead of silently dropping rows")
    for inv in invoices:
        inv_no = str(inv.get("invoice_no") or "").strip()
        norm = _norm_inv(inv_no)
        if not norm:
            continue
        inv_type = str(inv.get("doc_type") or "INV").strip().upper()
        if inv_type not in VALID_DOC_TYPES:
            raise ValueError(f"Unsupported GST doc_type {inv_type!r} on {inv_no} (expected INV, CN, or DN)")
        dedup_k = f"{inv_type}:{norm}"
        if dedup_k in seen_inv:
            duplicates.append(inv_no)
            continue
        seen_inv.add(dedup_k)

        taxable = _d(inv.get("taxable_value"))
        if taxable < ZERO:
            raise ValueError(f"Negative taxable_value {taxable} rejected on invoice {inv_no}; use doc_type='CN' for credit notes")
        rate = _d(inv.get("gst_rate_pct", "18"))
        if rate < ZERO or rate > Decimal("40.00"):
            raise ValueError(f"GST rate {rate}% out of allowed statutory range [0, 40] on invoice {inv_no}")
        if rate not in STANDARD_GST_RATES:
            non_standard_rates.append(f"{inv_no}:{_m(rate)}%")
        cess_amt = ZERO
        if inv.get("cess_amount") not in (None, ""):
            cess_amt = _d(inv.get("cess_amount"))
            if cess_amt < ZERO:
                raise ValueError(f"Negative cess_amount {cess_amt} rejected on invoice {inv_no}")
        elif inv.get("cess_rate_pct") not in (None, ""):
            cr = _d(inv.get("cess_rate_pct"))
            if cr < ZERO:
                raise ValueError(f"Negative cess_rate_pct {cr} rejected on invoice {inv_no}")
            cess_amt = (taxable * cr / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        qty = _d(inv.get("qty", "1"))
        if qty < ZERO:
            raise ValueError(f"Negative qty {qty} rejected on invoice {inv_no}")

        buyer_gstin = str(inv.get("buyer_gstin") or "").strip().upper()
        if buyer_gstin:
            b_ok = buyer_gstin_valid_cache.get(buyer_gstin)
            if b_ok is None:
                b_ok = bool(validate_gstin(buyer_gstin)["valid"])
                buyer_gstin_valid_cache[buyer_gstin] = b_ok
            if not b_ok:
                invalid_buyer_gstins.append(f"{inv_no}:{buyer_gstin}")

        raw_pos = str(inv.get("place_of_supply") or "").strip()
        pos = raw_pos[:2] if raw_pos else (buyer_gstin[:2] if len(buyer_gstin) >= 2 else sup_state)
        if pos not in STATE_CODES:
            raise ValueError(f"Invalid GST place_of_supply state code {pos!r} on invoice {inv_no}")
        inter = (pos != sup_state)
        sign = Decimal("-1") if inv_type == "CN" else Decimal("1")

        igst, cgst, sgst = _tax_split(taxable, rate, inter)
        inv_val = taxable + igst + cgst + sgst + cess_amt
        out_igst += sign * igst
        out_cgst += sign * cgst
        out_sgst += sign * sgst
        out_cess += sign * cess_amt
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
            "cess": _m(cess_amt),
            "invoice_value": _m(inv_val),
        }
        if inv_type in ("CN", "DN"):
            rec["note_type"] = inv_type
            if buyer_gstin:
                cdnr.append(rec)
            else:
                cdnur.append(rec)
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
        hs["qty"] += qty
        hs["taxable"] += sign * taxable
        hs["igst"] += sign * igst
        hs["cgst"] += sign * cgst
        hs["sgst"] += sign * sgst

    return {
        "status": "PREPARATION_DRAFT_NOT_GSTN_FILED",
        "supplier_gstin_check": sg_info,
        "b2cl_threshold_inr": _m(B2CL_THRESHOLD),
        "duplicate_invoices_skipped": duplicates,
        "invalid_buyer_gstins": invalid_buyer_gstins,
        "non_standard_gst_rates": non_standard_rates,
        "totals": {
            "taxable_value": _m(total_taxable),
            "output_igst": _m(max(ZERO, out_igst)),
            "output_cgst": _m(max(ZERO, out_cgst)),
            "output_sgst": _m(max(ZERO, out_sgst)),
            "output_cess": _m(max(ZERO, out_cess)),
            "net_credit_note_excess_igst": _m(max(ZERO, -out_igst)),
            "net_credit_note_excess_cgst": _m(max(ZERO, -out_cgst)),
            "net_credit_note_excess_sgst": _m(max(ZERO, -out_sgst)),
            "net_credit_note_excess_cess": _m(max(ZERO, -out_cess)),
        },
        "tables": {
            "b2b_count": len(b2b),
            "b2b": b2b[:200],
            "b2cl_count": len(b2cl),
            "b2cl": b2cl[:200],
            "b2cs": [{"pos": k[0], "rate": k[1], **{tk: _m(tv) for tk, tv in v.items()}} for k, v in sorted(b2cs_map.items())],
            "cdnr_count": len(cdnr),
            "cdnr": cdnr[:200],
            "cdnur_count": len(cdnur),
            "cdnur": cdnur[:200],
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
    if tolerance_inr < ZERO:
        raise ValueError(f"tolerance_inr must be >= 0, got {tolerance_inr}")
    idx_2b: dict[tuple[str, str], tuple[str, Decimal, Decimal, Decimal]] = {}
    dup_2b: list[str] = []
    if len(gstr2b_invoices) > 20_000:
        raise ValueError(f"GSTR-2B batch exceeds 20,000 invoice limit ({len(gstr2b_invoices)}); split into smaller batches")
    for inv in gstr2b_invoices:
        raw_ino = str(inv.get("invoice_no") or "")
        key = (str(inv.get("supplier_gstin") or "").strip().upper(), _norm_inv(raw_ino))
        if not key[1]:
            continue
        if key in idx_2b:
            dup_2b.append(f"{key[0]}:{raw_ino}")
            continue
        g_i, g_c, g_s = _d(inv.get("igst")), _d(inv.get("cgst")), _d(inv.get("sgst"))
        if g_i < ZERO or g_c < ZERO or g_s < ZERO:
            raise ValueError(f"Negative GSTR-2B ITC rejected on invoice {raw_ino}")
        idx_2b[key] = (raw_ino, g_i, g_c, g_s)

    matched_keys: set[tuple[str, str]] = set()
    seen_books: set[tuple[str, str]] = set()
    dup_books: list[str] = []
    rows: list[dict[str, Any]] = []
    elig_igst = elig_cgst = elig_sgst = ZERO
    held_itc = ZERO
    counts = {"EXACT_MATCH": 0, "VALUE_MISMATCH": 0, "MISSING_IN_2B_HOLD_ITC": 0, "MISSING_IN_BOOKS": 0}

    if len(purchase_books) > 20_000:
        raise ValueError(f"Purchase books batch exceeds 20,000 invoice limit ({len(purchase_books)}); split into smaller batches")
    for pb in purchase_books:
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
        if b_igst < ZERO or b_cgst < ZERO or b_sgst < ZERO:
            raise ValueError(f"Negative purchase books ITC rejected on invoice {ino}")
        b_tot_tax = b_igst + b_cgst + b_sgst
        p_rec = idx_2b.get(key)
        if p_rec is None:
            counts["MISSING_IN_2B_HOLD_ITC"] += 1
            held_itc += b_tot_tax
            rows.append({"supplier_gstin": sg, "invoice_no": ino, "status": "MISSING_IN_2B_HOLD_ITC", "books_tax": _m(b_tot_tax), "gstr2b_tax": "0.00", "diff": _m(b_tot_tax), "action": "Hold ITC per s.16(2)(aa) until supplier files GSTR-1/IFF."})
            continue
        matched_keys.add(key)
        _g_ino, g_igst, g_cgst, g_sgst = p_rec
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

    for key, g_tuple in idx_2b.items():
        if key in matched_keys:
            continue
        counts["MISSING_IN_BOOKS"] += 1
        g_ino, gi, gc, gs = g_tuple
        g_tot = gi + gc + gs
        if len(rows) < 250:
            rows.append({"supplier_gstin": key[0], "invoice_no": g_ino, "status": "MISSING_IN_BOOKS", "books_tax": "0.00", "gstr2b_tax": _m(g_tot), "diff": _m(-g_tot), "action": "Book missing vendor invoice (if genuine business expense) to claim ITC."})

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
        "duplicate_books_skipped": dup_books,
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
    single_bill_amount: Decimal | None = None,
    is_specified_person: bool = True,
) -> dict[str, Any]:
    sec_key = str(section or "194J_PROF").strip().upper()
    rule = TDS_SECTIONS.get(sec_key)
    if rule is None:
        raise ValueError(f"Unsupported TDS section: {sec_key}")
    if amount < ZERO:
        raise ValueError(f"TDS payment amount must be >= 0, got {amount}")
    if months_late_deduct < 0 or months_late_deposit < 0 or days_late_return_234e < 0:
        raise ValueError("TDS late months/days must be non-negative integers")
    if single_bill_amount is not None and single_bill_amount < ZERO:
        raise ValueError(f"single_bill_amount must be >= 0, got {single_bill_amount}")
    amt = amount
    eff_threshold = rule["threshold"]
    if sec_key == "194S" and not is_specified_person:
        eff_threshold = Decimal("10000.00")
    below_thresh = amt <= eff_threshold
    if sec_key in ("194C_IND", "194C_OTH") and single_bill_amount is not None and single_bill_amount > Decimal("30000.00"):
        below_thresh = False
    base_rate = rule["rate"]
    eff_rate = Decimal("20") if (not pan_available and base_rate < Decimal("20")) else base_rate
    tds_amt = ZERO if below_thresh else (amt * eff_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    int_ded = (tds_amt * Decimal("0.01") * Decimal(months_late_deduct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    int_dep = (tds_amt * Decimal("0.015") * Decimal(months_late_deposit)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    raw_234e = Decimal("200.00") * Decimal(days_late_return_234e)
    fee_234e = min(tds_amt, raw_234e) if tds_amt > ZERO else ZERO
    return {
        "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
        "section": sec_key,
        "label": rule["label"],
        "rule_note": rule["note"],
        "payment_amount": _m(amt),
        "threshold": _m(eff_threshold),
        "is_specified_person": is_specified_person if sec_key == "194S" else None,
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


# Finance Act 2025 / 2026 TCS section rates & thresholds
TCS_SECTIONS: dict[str, dict[str, Any]] = {
    "206C_1G_LRS_EDU_LOAN": {
        "label": "LRS Education (Loan u/s 80E)",
        "threshold": Decimal("0.00"),
        "rate_fy2526": Decimal("0"),
        "rate_ty2627": Decimal("0"),
        "note": "Finance Act 2025: Nil TCS on LRS education funded via s.80E loan (eff. 2025-04-01).",
        "excess_only": True,
        "abolished": False,
    },
    "206C_1G_LRS_EDU_SELF": {
        "label": "LRS Education (Self-Funded)",
        "threshold": Decimal("1000000.00"),
        "rate_fy2526": Decimal("5"),
        "rate_ty2627": Decimal("2"),
        "note": "FA 2025: 5% above ₹10L (FY25-26); FA 2026: 2% above ₹10L (eff. 2026-04-01).",
        "excess_only": True,
        "abolished": False,
    },
    "206C_1G_LRS_MED": {
        "label": "LRS Medical Treatment",
        "threshold": Decimal("1000000.00"),
        "rate_fy2526": Decimal("5"),
        "rate_ty2627": Decimal("2"),
        "note": "FA 2025: 5% above ₹10L (FY25-26); FA 2026: 2% above ₹10L (eff. 2026-04-01).",
        "excess_only": True,
        "abolished": False,
    },
    "206C_1G_LRS_OTHER": {
        "label": "LRS Other Remittances",
        "threshold": Decimal("1000000.00"),
        "rate_fy2526": Decimal("20"),
        "rate_ty2627": Decimal("20"),
        "note": "FA 2025: 20% on amount exceeding ₹10L/yr (eff. 2025-04-01).",
        "excess_only": True,
        "abolished": False,
    },
    "206C_1G_TOUR": {
        "label": "Overseas Tour Program Package",
        "threshold": Decimal("1000000.00"),
        "rate_fy2526_below": Decimal("5"),
        "rate_fy2526": Decimal("20"),
        "rate_ty2627": Decimal("2"),
        "tiered_fy2526": True,
        "note": "FY25-26: 5% up to ₹10L, 20% above ₹10L; TY26-27: flat 2% (eff. 2026-04-01).",
        "excess_only": False,
        "abolished": False,
    },
    "206C_1F_VEHICLE": {
        "label": "Motor Vehicle Sale (>₹10L)",
        "threshold": Decimal("1000000.00"),
        "rate_fy2526": Decimal("1"),
        "rate_ty2627": Decimal("1"),
        "note": "1% on full sale consideration when single motor vehicle >₹10L.",
        "excess_only": False,
        "abolished": False,
    },
    "206C_1_SCRAP": {
        "label": "Sale of Scrap",
        "threshold": Decimal("0.00"),
        "rate_fy2526": Decimal("1"),
        "rate_ty2627": Decimal("1"),
        "note": "1% TCS on sale of scrap (unless buyer furnishes manufacturing declaration).",
        "excess_only": False,
        "abolished": False,
    },
    "206C_1H_GOODS": {
        "label": "Sale of Goods >₹50L (ABOLISHED)",
        "threshold": Decimal("5000000.00"),
        "rate_fy2526": Decimal("0"),
        "rate_ty2627": Decimal("0"),
        "note": "Abolished eff. 2025-04-01 by Finance Act 2025 to remove overlap with s.194Q.",
        "excess_only": True,
        "abolished": True,
    },
}


def compute_tcs_compliance(
    section: str,
    amount: Decimal,
    *,
    period: str = "FY2025-26",
    pan_available: bool = True,
) -> dict[str, Any]:
    """Deterministic draft TCS calculator covering FA 2025 & TY 2026-27 transitions."""
    sec_key = str(section or "206C_1G_LRS_OTHER").strip().upper()
    rule = TCS_SECTIONS.get(sec_key)
    if rule is None:
        raise ValueError(f"Unsupported TCS section: {sec_key}")
    per = str(period or "FY2025-26").strip().upper()
    if per not in ("FY2025-26", "TY2026-27"):
        raise ValueError(f"Unsupported TCS period: {period!r} (expected FY2025-26 or TY2026-27)")
    if amount < ZERO:
        raise ValueError(f"TCS amount must be >= 0, got {amount}")

    if rule["abolished"]:
        return {
            "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
            "section": sec_key,
            "period": per,
            "label": rule["label"],
            "rule_note": rule["note"],
            "amount": _m(amount),
            "threshold": _m(rule["threshold"]),
            "applicable": False,
            "abolished": True,
            "effective_rate_pct": "0.00",
            "tcs_payable": "0.00",
            "claims": {"traces_filed": False, "approved": False},
        }

    thresh = rule["threshold"]
    is_ty26 = (per == "TY2026-27")
    if rule.get("tiered_fy2526") and not is_ty26:
        low_part = min(amount, thresh)
        high_part = max(ZERO, amount - thresh)
        r_low = rule["rate_fy2526_below"]
        r_high = rule["rate_fy2526"]
        if not pan_available:
            # s.206CC: higher of 2x rate or 5%, capped at 20%
            r_low = min(Decimal("20"), max(r_low * Decimal("2"), Decimal("5")))
            r_high = min(Decimal("20"), max(r_high * Decimal("2"), Decimal("5")))
        tcs_amt = (
            (low_part * r_low / Decimal("100")) + (high_part * r_high / Decimal("100"))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        applicable = amount > ZERO
        eff_rate = r_high if high_part > ZERO else r_low
    else:
        base_rate = rule["rate_ty2627"] if is_ty26 else rule["rate_fy2526"]
        if base_rate == ZERO:
            return {
                "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
                "section": sec_key,
                "period": per,
                "label": rule["label"],
                "rule_note": rule["note"],
                "amount": _m(amount),
                "threshold": _m(thresh),
                "applicable": False,
                "abolished": False,
                "effective_rate_pct": "0.00",
                "tcs_payable": "0.00",
                "claims": {"traces_filed": False, "approved": False},
            }
        applicable = amount > thresh
        taxable_base = max(ZERO, amount - thresh) if rule["excess_only"] else (amount if applicable else ZERO)
        eff_rate = base_rate if pan_available else min(Decimal("20"), max(base_rate * Decimal("2"), Decimal("5")))
        tcs_amt = ZERO if not applicable else (taxable_base * eff_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
        "section": sec_key,
        "period": per,
        "label": rule["label"],
        "rule_note": rule["note"],
        "amount": _m(amount),
        "threshold": _m(thresh),
        "applicable": applicable,
        "abolished": False,
        "pan_206cc_triggered": not pan_available and applicable,
        "effective_rate_pct": _m(eff_rate),
        "tcs_payable": _m(tcs_amt),
        "claims": {"traces_filed": False, "approved": False},
    }


VALID_TDS_FORMS = frozenset({"24Q", "26Q", "27Q", "27EQ"})


def build_quarterly_tds_summary(
    form_type: str,
    quarter: str,
    period: str,
    deductions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Draft quarterly TDS/TCS return summary (strictly NOT an NSDL FVU upload file)."""
    ft = str(form_type or "26Q").strip().upper()
    if ft not in VALID_TDS_FORMS:
        raise ValueError(f"Unsupported form_type {ft!r} (expected 24Q, 26Q, 27Q, or 27EQ)")
    q = str(quarter or "Q1").strip().upper()
    if q not in ("Q1", "Q2", "Q3", "Q4"):
        raise ValueError(f"Unsupported quarter {q!r} (expected Q1..Q4)")
    per = str(period or "FY2025-26").strip().upper()
    if per not in ("FY2025-26", "TY2026-27"):
        raise ValueError(f"Unsupported period {per!r}")
    if not isinstance(deductions, list):
        raise ValueError("deductions must be a JSON array")
    if len(deductions) > 10_000:
        raise ValueError(f"TDS quarterly summary exceeds 10,000 deduction limit ({len(deductions)}); split into smaller batches")

    by_sec: dict[str, dict[str, Decimal]] = {}
    tot_gross = tot_tax = ZERO
    row_count = 0
    for row in deductions:
        if not isinstance(row, dict):
            raise ValueError("Each deduction entry must be a JSON object")
        sec = str(row.get("section") or ("192" if ft == "24Q" else "194J")).strip().upper()[:24]
        gross = _d(row.get("gross_amount"))
        tax = _d(row.get("tax_deducted"))
        if gross < ZERO or tax < ZERO:
            raise ValueError(f"Negative gross_amount/tax_deducted rejected on section {sec}")
        if tax > gross:
            raise ValueError(f"tax_deducted ({tax}) cannot exceed gross_amount ({gross}) on section {sec}")
        slot = by_sec.setdefault(sec, {"count": ZERO, "gross": ZERO, "tax": ZERO})
        slot["count"] += Decimal("1")
        slot["gross"] += gross
        slot["tax"] += tax
        tot_gross += gross
        tot_tax += tax
        row_count += 1

    return {
        "status": "PREPARATION_DRAFT_NOT_TRACES_FILED",
        "warning": "Draft quarterly reconciliation summary ONLY. Official NSDL/Protean FVU validation & TRACES filing are NOT implemented.",
        "form_type": ft,
        "quarter": q,
        "period": per,
        "entry_count": row_count,
        "total_gross_amount": _m(tot_gross),
        "total_tax_deducted_or_collected": _m(tot_tax),
        "by_section": [
            {"section": k, "entry_count": int(v["count"]), "gross_amount": _m(v["gross"]), "tax_amount": _m(v["tax"])}
            for k, v in sorted(by_sec.items())
        ],
        "claims": {"traces_filed": False, "fvu_validated": False, "approved": False},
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

_RE_DDMMYYYY = re.compile(r"^(0[1-9]|[12][0-9]|3[01])/(0[1-9]|1[0-2])/[0-9]{4}$")
_RE_PIN = re.compile(r"^[1-9][0-9]{5}$")
_RE_TAN_FVU = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
_VALID_SUP_TYPES = frozenset({"B2B", "B2C", "SEZWP", "SEZWOP", "EXPWP", "EXPWOP", "DEXP"})
_VALID_EINV_DOCTYPES = frozenset({"INV", "CRN", "DBN"})


def validate_einvoice_inv01_draft(doc: Any) -> dict[str, Any]:
    """Fail-closed NIC/GSTN INV-01 v1.1 draft schema validator (strictly NOT IRP-signed!)."""
    errors: list[dict[str, str]] = []
    if not isinstance(doc, dict):
        return {
            "valid": False,
            "schema": "GST_INV_01_V1_1_DRAFT",
            "errors": [{"path": "$", "message": "e-Invoice payload must be a JSON object"}],
            "claims": {"irp_signed": False, "irn_generated": False, "gstn_filed": False},
        }
    if str(doc.get("Version") or "") != "1.1":
        errors.append({"path": "Version", "message": "Version must be '1.1'"})
    sup_typ = str(((doc.get("TranDtls") or {}).get("SupTyp")) if isinstance(doc.get("TranDtls"), dict) else "").upper()
    if sup_typ not in _VALID_SUP_TYPES:
        errors.append({"path": "TranDtls.SupTyp", "message": f"Invalid supply type {sup_typ!r}"})
    dd = doc.get("DocDtls") if isinstance(doc.get("DocDtls"), dict) else {}
    dtyp = str(dd.get("Typ") or "").upper()
    dno = str(dd.get("No") or "").strip()
    ddt = str(dd.get("Dt") or "").strip()
    if dtyp not in _VALID_EINV_DOCTYPES:
        errors.append({"path": "DocDtls.Typ", "message": f"Typ must be INV, CRN, or DBN (got {dtyp!r})"})
    if not (1 <= len(dno) <= 16):
        errors.append({"path": "DocDtls.No", "message": "Document number must be 1..16 characters"})
    if not _RE_DDMMYYYY.fullmatch(ddt):
        errors.append({"path": "DocDtls.Dt", "message": "Document date must be DD/MM/YYYY"})

    for party_key in ("SellerDtls", "BuyerDtls"):
        party = doc.get(party_key) if isinstance(doc.get(party_key), dict) else None
        if party is None:
            errors.append({"path": party_key, "message": f"{party_key} object required"})
            continue
        gstin = str(party.get("Gstin") or "").strip().upper()
        if not (party_key == "BuyerDtls" and gstin == "URP" and sup_typ in ("B2C", "EXPWP", "EXPWOP")):
            chk = validate_gstin(gstin)
            if not chk["valid"]:
                errors.append({"path": f"{party_key}.Gstin", "message": chk["error"]})
        for rk in ("LglNm", "Addr1", "Loc"):
            if not str(party.get(rk) or "").strip():
                errors.append({"path": f"{party_key}.{rk}", "message": f"{rk} is required"})
        pin_s = str(party.get("Pin") or "").strip()
        if not _RE_PIN.fullmatch(pin_s) and not (party_key == "BuyerDtls" and sup_typ in ("EXPWP", "EXPWOP")):
            errors.append({"path": f"{party_key}.Pin", "message": "Valid 6-digit PIN code required"})
        stcd = str(party.get("Stcd") or "").strip()
        if stcd not in STATE_CODES and not (party_key == "BuyerDtls" and sup_typ in ("EXPWP", "EXPWOP") and stcd == "96"):
            errors.append({"path": f"{party_key}.Stcd", "message": f"Invalid state code {stcd!r}"})
        if party_key == "BuyerDtls":
            pos = str(party.get("Pos") or "").strip()
            if pos not in STATE_CODES and not (sup_typ in ("EXPWP", "EXPWOP") and pos == "96"):
                errors.append({"path": "BuyerDtls.Pos", "message": f"Invalid place of supply {pos!r}"})

    items = doc.get("ItemList")
    sum_ass = sum_igst = sum_cgst = sum_sgst = sum_ces = sum_tot_item = ZERO
    if not isinstance(items, list) or not items:
        errors.append({"path": "ItemList", "message": "At least one line item required"})
    elif len(items) > 1000:
        errors.append({"path": "ItemList", "message": f"NIC INV-01 allows at most 1,000 line items (got {len(items)})"})
    else:
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                errors.append({"path": f"ItemList[{idx}]", "message": "Item must be an object"})
                continue
            hsn = str(it.get("HsnCd") or "").strip()
            if not (hsn.isascii() and hsn.isdigit() and len(hsn) in (4, 6, 8)):
                errors.append({"path": f"ItemList[{idx}].HsnCd", "message": "HSN code must be 4, 6, or 8 ASCII digits"})
            try:
                ass = _d(it.get("AssAmt"))
                rt = _d(it.get("GstRt"))
                ig = _d(it.get("IgstAmt"))
                cg = _d(it.get("CgstAmt"))
                sg = _d(it.get("SgstAmt"))
                ce = _d(it.get("CesAmt"))
                ti = _d(it.get("TotItemVal"))
                if any(x < ZERO for x in (ass, rt, ig, cg, sg, ce, ti)):
                    raise ValueError("negative item amount")
            except ValueError as exc:
                errors.append({"path": f"ItemList[{idx}]", "message": str(exc)})
                continue
            if rt > Decimal("40.00"):
                errors.append({"path": f"ItemList[{idx}].GstRt", "message": f"GST rate {rt}% exceeds 40%"})
            if ig > ZERO and (cg > ZERO or sg > ZERO):
                errors.append({"path": f"ItemList[{idx}]", "message": "Cannot charge both IGST and CGST/SGST on one line"})
            if abs((ass + ig + cg + sg + ce) - ti) > Decimal("0.05"):
                errors.append({"path": f"ItemList[{idx}].TotItemVal", "message": "TotItemVal differs from AssAmt + taxes + cess by >0.05"})
            sum_ass += ass
            sum_igst += ig
            sum_cgst += cg
            sum_sgst += sg
            sum_ces += ce
            sum_tot_item += ti

    vd = doc.get("ValDtls") if isinstance(doc.get("ValDtls"), dict) else None
    if vd is None:
        errors.append({"path": "ValDtls", "message": "ValDtls object required"})
    else:
        for vk, exp_v in (
            ("AssVal", sum_ass),
            ("IgstVal", sum_igst),
            ("CgstVal", sum_cgst),
            ("SgstVal", sum_sgst),
            ("CesVal", sum_ces),
            ("TotInvVal", sum_tot_item),
        ):
            if vd.get(vk) in (None, "") and vk in ("IgstVal", "CgstVal", "SgstVal", "CesVal") and exp_v == ZERO:
                continue
            try:
                got_v = _d(vd.get(vk))
            except ValueError as exc:
                errors.append({"path": f"ValDtls.{vk}", "message": str(exc)})
                continue
            tol = Decimal("1.00") if vk == "TotInvVal" else Decimal("0.05")
            if abs(got_v - exp_v) > tol:
                errors.append({"path": f"ValDtls.{vk}", "message": f"Expected {_m(exp_v)}, got {_m(got_v)}"})

    return {
        "valid": len(errors) == 0,
        "schema": "GST_INV_01_V1_1_DRAFT",
        "errors": errors,
        "reconciled_totals": {
            "taxable": _m(sum_ass),
            "igst": _m(sum_igst),
            "cgst": _m(sum_cgst),
            "sgst": _m(sum_sgst),
            "cess": _m(sum_ces),
            "total_item_value": _m(sum_tot_item),
        },
        "claims": {"irp_signed": False, "irn_generated": False, "gstn_filed": False},
    }


def build_gstr9_annual_summary(
    monthly_gstr1_list: list[dict[str, Any]],
    monthly_gstr3b_list: list[dict[str, Any]],
    *,
    fy: str = "FY2025-26",
) -> dict[str, Any]:
    """Aggregate up to 12 monthly GSTR-1 and GSTR-3B summaries into a GSTR-9 Table 4/6/9 draft."""
    if not isinstance(monthly_gstr1_list, list) or not isinstance(monthly_gstr3b_list, list):
        raise ValueError("monthly_gstr1_list and monthly_gstr3b_list must be arrays")
    if len(monthly_gstr1_list) > 12 or len(monthly_gstr3b_list) > 12:
        raise ValueError("Annual GSTR-9 accepts at most 12 monthly periods per return type")
    fy_norm = str(fy or "FY2025-26").strip().upper()
    if not re.fullmatch(r"(?:FY|TY)20[1-3][0-9]-[0-9]{2}", fy_norm):
        raise ValueError(f"Unsupported GSTR-9 fy format: {fy!r}")

    g1_taxable = g1_i = g1_c = g1_s = g1_ces = ZERO
    for row in monthly_gstr1_list:
        if not isinstance(row, dict):
            raise ValueError("GSTR-1 month entry must be an object")
        t = row.get("totals") if isinstance(row.get("totals"), dict) else row
        g1_taxable += _d(t.get("taxable_value"))
        g1_i += _d(t.get("output_igst"))
        g1_c += _d(t.get("output_cgst"))
        g1_s += _d(t.get("output_sgst"))
        g1_ces += _d(t.get("output_cess"))

    g3_i = g3_c = g3_s = g3_ces = itc_i = itc_c = itc_s = cash_tot = ZERO
    for row in monthly_gstr3b_list:
        if not isinstance(row, dict):
            raise ValueError("GSTR-3B month entry must be an object")
        o_i = _d(row.get("output_igst"))
        o_c = _d(row.get("output_cgst"))
        o_s = _d(row.get("output_sgst"))
        o_ces = _d(row.get("output_cess"))
        m_itc_i = _d(row.get("itc_igst"))
        m_itc_c = _d(row.get("itc_cgst"))
        m_itc_s = _d(row.get("itc_sgst"))
        m_cash = _d(row.get("cash_paid"))
        if any(x < ZERO for x in (o_i, o_c, o_s, o_ces, m_itc_i, m_itc_c, m_itc_s, m_cash)):
            raise ValueError("GSTR-3B monthly output/ITC/cash_paid values must be non-negative")
        g3_i += o_i
        g3_c += o_c
        g3_s += o_s
        g3_ces += o_ces
        itc_i += m_itc_i
        itc_c += m_itc_c
        itc_s += m_itc_s
        cash_tot += m_cash

    diff_i = g1_i - g3_i
    diff_c = g1_c - g3_c
    diff_s = g1_s - g3_s
    diff_ces = g1_ces - g3_ces
    has_diff = any(abs(x) > Decimal("1.00") for x in (diff_i, diff_c, diff_s, diff_ces))
    return {
        "status": "PREPARATION_DRAFT_NOT_GSTN_FILED",
        "fy": fy_norm,
        "months_gstr1": len(monthly_gstr1_list),
        "months_gstr3b": len(monthly_gstr3b_list),
        "table4_outward_gstr1": {
            "taxable_value": _m(g1_taxable),
            "igst": _m(g1_i),
            "cgst": _m(g1_c),
            "sgst": _m(g1_s),
            "cess": _m(g1_ces),
        },
        "table6_itc_claimed_gstr3b": {
            "igst": _m(itc_i),
            "cgst": _m(itc_c),
            "sgst": _m(itc_s),
            "total": _m(itc_i + itc_c + itc_s),
        },
        "table9_tax_declared_diff_gstr1_minus_3b": {
            "igst": _m(diff_i),
            "cgst": _m(diff_c),
            "sgst": _m(diff_s),
            "cess": _m(diff_ces),
            "reconciliation_mismatch": has_diff,
            "cash_paid_3b": _m(cash_tot),
        },
        "claims": {"gstn_filed": False, "gstr9c_ca_audited": False, "approved": False},
    }


def validate_tds_fvu_draft_lines(
    deductor_tan: str,
    challans: list[dict[str, Any]],
    deductee_lines: list[dict[str, Any]],
    *,
    form_type: str = "26Q",
) -> dict[str, Any]:
    """Deterministic pre-FVU structural & challan-balance check (strictly NOT official NSDL/Protean FVU!)."""
    ft = str(form_type or "26Q").strip().upper()
    if ft not in VALID_TDS_FORMS:
        raise ValueError(f"Unsupported form_type {ft!r}")
    tan = str(deductor_tan or "").strip().upper()
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    if not _RE_TAN_FVU.fullmatch(tan):
        errors.append({"code": "INVALID_TAN", "message": f"Deductor TAN {tan!r} must match AAAA99999A"})
    if not isinstance(challans, list) or not isinstance(deductee_lines, list):
        raise ValueError("challans and deductee_lines must be JSON arrays")
    if len(challans) > 5_000:
        raise ValueError(f"TDS challans exceed 5,000 limit ({len(challans)}); split statement instead of truncating")
    if len(deductee_lines) > 20_000:
        raise ValueError(f"TDS deductee lines exceed 20,000 limit ({len(deductee_lines)}); split statement instead of truncating")

    challan_map: dict[str, Decimal] = {}
    tot_challan = ZERO
    for idx, ch in enumerate(challans):
        if not isinstance(ch, dict):
            errors.append({"code": "BAD_CHALLAN", "message": f"Challan {idx} must be an object"})
            continue
        bsr = str(ch.get("bsr_code") or "").strip()
        ser = str(ch.get("serial_no") or "").strip()
        dt = str(ch.get("deposit_date") or "").strip()
        if not (bsr.isascii() and bsr.isdigit() and len(bsr) == 7):
            errors.append({"code": "INVALID_BSR", "message": f"Challan {idx} BSR code must be 7 ASCII digits"})
        if not (ser.isascii() and ser.isdigit() and len(ser) == 5):
            errors.append({"code": "INVALID_CHALLAN_SERIAL", "message": f"Challan {idx} serial_no must be 5 ASCII digits"})
        if not _RE_DDMMYYYY.fullmatch(dt):
            errors.append({"code": "INVALID_CHALLAN_DATE", "message": f"Challan {idx} deposit_date must be DD/MM/YYYY"})
        amt = _d(ch.get("amount_deposited"))
        if amt < ZERO:
            raise ValueError(f"Challan {idx} amount_deposited must be >= 0")
        ck = f"{bsr}:{ser}:{dt}"
        if ck in challan_map:
            errors.append({"code": "DUPLICATE_CHALLAN", "message": f"Duplicate challan {ck}"})
            continue
        challan_map[ck] = amt
        tot_challan += amt

    tot_deducted = ZERO
    challan_used: dict[str, Decimal] = {k: ZERO for k in challan_map}
    for idx, dl in enumerate(deductee_lines):
        if not isinstance(dl, dict):
            errors.append({"code": "BAD_DEDUCTEE", "message": f"Deductee line {idx} must be an object"})
            continue
        pan = str(dl.get("pan") or "").strip().upper()
        if pan == "PANNOTAVBL":
            warnings.append(f"Deductee {idx}: PANNOTAVBL — verify s.206AA 20% higher TDS rate applied.")
        elif not RE_PAN_ENTITY.fullmatch(pan):
            errors.append({"code": "INVALID_DEDUCTEE_PAN", "message": f"Deductee {idx} invalid PAN {pan!r}"})
        gross = _d(dl.get("gross_amount"))
        tax = _d(dl.get("tax_deducted"))
        if gross < ZERO or tax < ZERO:
            raise ValueError(f"Deductee {idx} negative gross_amount/tax_deducted rejected")
        if tax > gross:
            errors.append({"code": "TAX_EXCEEDS_GROSS", "message": f"Deductee {idx} tax_deducted exceeds gross_amount"})
        ck = str(dl.get("challan_ref") or "").strip()
        if ck not in challan_map:
            errors.append({"code": "CHALLAN_REF_MISSING", "message": f"Deductee {idx} references unknown challan {ck!r}"})
        else:
            challan_used[ck] += tax
        tot_deducted += tax

    for ck, dep in challan_map.items():
        if challan_used.get(ck, ZERO) > dep:
            errors.append({"code": "CHALLAN_OVER_ALLOCATED", "message": f"Challan {ck} allocated {_m(challan_used[ck])} > deposited {_m(dep)}"})

    return {
        "valid": len(errors) == 0,
        "form_type": ft,
        "deductor_tan": tan,
        "total_challan_deposited": _m(tot_challan),
        "total_deductee_tax": _m(tot_deducted),
        "unallocated_challan_balance": _m(max(ZERO, tot_challan - tot_deducted)),
        "errors": errors,
        "warnings": warnings[:25],
        "claims": {"fvu_validated": False, "traces_filed": False, "approved": False},
    }


def _clean_tds_token(raw: Any, max_len: int = 24) -> str:
    s = str(raw or "").strip()
    if any(ch in s for ch in ("^", "\r", "\n", "\x00")):
        raise ValueError("Delimiter or control character forbidden in TDS draft statement field")
    return s[:max_len]


def build_tds_draft_statement_text(
    deductor_tan: str,
    challans: list[dict[str, Any]],
    deductee_lines: list[dict[str, Any]],
    *,
    form_type: str = "26Q",
    quarter: str = "Q1",
    period: str = "FY2025-26",
) -> dict[str, Any]:
    """Generate a caret-delimited internal DRAFT TDS workpaper (.txt), strictly NOT an official NSDL/Protean FVU file."""
    q = str(quarter or "Q1").strip().upper()
    if q not in ("Q1", "Q2", "Q3", "Q4"):
        raise ValueError(f"Unsupported quarter {q!r} (expected Q1..Q4)")
    per = str(period or "FY2025-26").strip().upper()
    if per not in ("FY2025-26", "TY2026-27"):
        raise ValueError(f"Unsupported period {per!r}")

    pre = validate_tds_fvu_draft_lines(deductor_tan, challans, deductee_lines, form_type=form_type)
    if not pre["valid"]:
        return {
            "ok": False,
            "status": "VALIDATION_FAILED_NO_DRAFT_GENERATED",
            "statement_text": "",
            "sha256": "",
            "line_count": 0,
            "precheck": pre,
            "claims": {"official_fvu_file": False, "fvu_validated": False, "traces_filed": False, "approved": False},
        }

    ft = pre["form_type"]
    tan = pre["deductor_tan"]
    lines: list[str] = [
        f"FH^DRAFT_WORKPAPER_NOT_OFFICIAL_NSDL_FVU_FILE^{ft}^{per}^{q}^1",
        f"BH^{ft}^{tan}^{per}^{q}^{len(challans)}^{len(deductee_lines)}^{pre['total_challan_deposited']}^{pre['total_deductee_tax']}",
    ]
    if len(challans) > 5_000:
        raise ValueError(f"TDS challans exceed 5,000 limit ({len(challans)}); split statement instead of truncating")
    if len(deductee_lines) > 20_000:
        raise ValueError(f"TDS deductee lines exceed 20,000 limit ({len(deductee_lines)}); split statement instead of truncating")
    for idx, ch in enumerate(challans, start=1):
        bsr = _clean_tds_token(ch.get("bsr_code"), 7)
        ser = _clean_tds_token(ch.get("serial_no"), 5)
        dt = _clean_tds_token(ch.get("deposit_date"), 10)
        amt = _m(_d(ch.get("amount_deposited")))
        lines.append(f"CD^{idx}^{bsr}^{ser}^{dt}^{amt}")
    for idx, dl in enumerate(deductee_lines, start=1):
        pan = _clean_tds_token(dl.get("pan"), 10).upper()
        sec = _clean_tds_token(dl.get("section") or ("192" if ft == "24Q" else "194J"), 16).upper()
        gross = _m(_d(dl.get("gross_amount")))
        tax = _m(_d(dl.get("tax_deducted")))
        cref = _clean_tds_token(dl.get("challan_ref"), 26)
        lines.append(f"DD^{idx}^{pan}^{sec}^{gross}^{tax}^{cref}")
    lines.append(f"TR^DRAFT_END^{len(lines) + 1}")
    text = "\n".join(lines) + "\n"
    import hashlib
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "status": "DRAFT_WORKPAPER_NOT_OFFICIAL_NSDL_FVU_FILE",
        "filename": f"draft_tds_{ft}_{per}_{q}.txt",
        "statement_text": text,
        "sha256": digest,
        "line_count": len(lines),
        "precheck": pre,
        "claims": {"official_fvu_file": False, "fvu_validated": False, "traces_filed": False, "approved": False},
    }
