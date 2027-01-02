"""Zero-dependency CSV/JSON importers for Indian tax statements (zero float money math).

Supports:
- Broker Realized P&L / Tradebook CSV (Zerodha, Groww, Upstox, AngelOne generic headers)
  with exact holding-period classification, 31-Jan-2018 s.112A grandfathering FMV,
  FIFO lot matching for raw BUY/SELL trades, VDA/Crypto 115BBH, F&O ICAI turnover,
  and Intraday speculative separation.
- AIS / Form 26AS JSON & CSV parser.
- Form 16 Part-B JSON & CSV parser.
- Bank Savings/FD Interest CSV parser.
"""
from __future__ import annotations

from collections import defaultdict, deque
import csv
import re
import calendar
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import io
import json
from typing import Any

ZERO = Decimal("0.00")
GRANDFATHER_DATE = date(2018, 1, 31)
MAX_ROWS = 20_000


def _d(raw: Any) -> Decimal:
    if isinstance(raw, bool):
        raise ValueError(f"Boolean is not a valid monetary value: {raw!r}")
    s = str(raw if raw is not None else "").strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if s in ("", "-", "N/A", "null", "None"):
        return ZERO
    try:
        dec = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal amount: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal amount rejected: {raw!r}")
    return dec


def _m(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{ZERO if q == ZERO else q:.2f}"


def _parse_date(raw: Any) -> date | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt_part in (s[:10],):
        if len(fmt_part) == 10 and fmt_part[4] == "-" and fmt_part[7] == "-":
            return date.fromisoformat(fmt_part)
        if len(fmt_part) == 10 and fmt_part[2] in ("-", "/") and fmt_part[5] in ("-", "/"):
            dd, mm, yyyy = int(fmt_part[:2]), int(fmt_part[3:5]), int(fmt_part[6:10])
            return date(yyyy, mm, dd)
    return None


def _norm_headers(row: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in row.items():
        if k is None:
            continue
        nk = str(k).strip().lower().replace(" ", "_").replace("-", "_").replace(".", "").replace("(", "").replace(")", "")
        # Neutralize CSV formula prefixes safely when echoing text
        sv = str(v if v is not None else "").strip()
        out[nk] = sv
    return out


def _pick(row: dict[str, str], *aliases: str, default: str = "") -> str:
    for a in aliases:
        if a in row and row[a] != "":
            return row[a]
    return default


def _safe_text(s: str, max_len: int = 80) -> str:
    s = s.strip()
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        s = "'" + s
    return s[:max_len]


def _is_long_term_holding(buy_dt: date | None, sell_dt: date | None, months_required: int) -> bool:
    """Exact calendar-month holding rule (e.g. 2024-02-28 -> 2025-02-28 is 12 mo STCG, NOT 366-day LTCG)."""
    if buy_dt is None or sell_dt is None or sell_dt <= buy_dt:
        return False
    tot_m = buy_dt.year * 12 + (buy_dt.month - 1) + months_required
    ny, nm = divmod(tot_m, 12)
    nm += 1
    nd = min(buy_dt.day, calendar.monthrange(ny, nm)[1])
    return sell_dt > date(ny, nm, nd)


def _parse_strict_json_obj(text: str, label: str) -> dict[str, Any]:
    raw = text.encode("utf-8")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{label} UTF-8 BOM not allowed")

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate key in {label}: {k!r}")
            out[k] = v
        return out

    def _no_float(tok: str) -> Any:
        raise ValueError(f"Numeric float literal not allowed in {label}: {tok!r}")

    def _no_const(tok: str) -> Any:
        raise ValueError(f"Non-finite constant not allowed in {label}: {tok!r}")

    try:
        doc = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_no_dup, parse_float=_no_float, parse_constant=_no_const)
    except RecursionError as exc:
        raise ValueError(f"{label} JSON nesting depth exceeded") from exc
    if not isinstance(doc, dict):
        raise ValueError(f"{label} JSON must be an object")
    return doc


def _read_csv_rows(csv_text: str) -> list[dict[str, str]]:
    if len(csv_text.encode("utf-8")) > 2_000_000:
        raise ValueError("CSV exceeds 2 MB limit")
    if "\x00" in csv_text:
        raise ValueError("Malformed CSV: NUL byte not allowed")
    if "\r" in csv_text.replace("\r\n", ""):
        raise ValueError("Malformed CSV: bare CR character not allowed")
    if csv_text.startswith("\ufeff"):
        csv_text = csv_text[1:]
    try:
        reader = csv.DictReader(io.StringIO(csv_text, newline=""))
        rows: list[dict[str, str]] = []
        for i, r in enumerate(reader):
            if i >= MAX_ROWS:
                raise ValueError(f"CSV exceeds {MAX_ROWS} row limit")
            rows.append(_norm_headers(r))
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV: {exc}") from exc
    return rows


def parse_broker_pnl_csv(csv_text: str) -> dict[str, Any]:
    """Parse realized P&L CSV OR raw BUY/SELL tradebook CSV with FIFO matching + 31-Jan-2018 grandfathering."""
    rows = _read_csv_rows(csv_text)
    if not rows:
        raise ValueError("Broker CSV has no data rows")

    first = rows[0]
    is_tradebook = any(k in first for k in ("trade_type", "side", "action", "buy_sell")) and "buy_date" not in first

    stcg_111a = ZERO
    ltcg_112a = ZERO
    stcg_normal = ZERO
    ltcg_112 = ZERO
    vda_proceeds = ZERO
    vda_cost = ZERO
    fno_profit = ZERO
    fno_turnover = ZERO
    intraday_profit = ZERO
    grandfathered_count = 0
    matched_lots: list[dict[str, Any]] = []
    warnings: list[str] = []

    def _classify_lot(symbol: str, asset_type: str, stt_paid: bool, buy_dt: date | None, sell_dt: date | None,
                      qty: Decimal, buy_val: Decimal, sell_val: Decimal, fmv_2018_total: Decimal) -> None:
        nonlocal stcg_111a, ltcg_112a, stcg_normal, ltcg_112, vda_proceeds, vda_cost
        nonlocal fno_profit, fno_turnover, intraday_profit, grandfathered_count

        at = asset_type.upper()
        if at in ("CRYPTO", "VDA", "VIRTUAL_DIGITAL_ASSET"):
            vda_proceeds += sell_val
            vda_cost += buy_val
            matched_lots.append({"symbol": _safe_text(symbol), "bucket": "VDA_115BBH", "qty": _m(qty), "gain": _m(sell_val - buy_val)})
            return

        if at in ("FNO", "FUTURES", "OPTIONS", "FO", "DERIVATIVES"):
            pnl = sell_val - buy_val
            fno_profit += pnl
            # ICAI Guidance Note turnover = abs(positive profit) + abs(loss)
            fno_turnover += abs(pnl)
            matched_lots.append({"symbol": _safe_text(symbol), "bucket": "FNO_BUSINESS", "qty": _m(qty), "gain": _m(pnl)})
            return

        if at in ("INTRADAY", "SPECULATIVE"):
            pnl = sell_val - buy_val
            intraday_profit += pnl
            matched_lots.append({"symbol": _safe_text(symbol), "bucket": "SPECULATIVE_43_5", "qty": _m(qty), "gain": _m(pnl)})
            return

        days = (sell_dt - buy_dt).days if (buy_dt and sell_dt) else 0
        if buy_dt and sell_dt and days == 0 and at in ("EQUITY", "STOCK", ""):
            pnl = sell_val - buy_val
            intraday_profit += pnl
            matched_lots.append({"symbol": _safe_text(symbol), "bucket": "SPECULATIVE_43_5", "qty": _m(qty), "gain": _m(pnl)})
            return

        # Holding period thresholds (post-Budget 2024): listed equity/equity MF = >12 calendar months; other = >24 calendar months
        is_equity = at in ("EQUITY", "EQUITY_MF", "MUTUAL_FUND_EQUITY", "LISTED_EQUITY", "STOCK", "")
        is_lt = _is_long_term_holding(buy_dt, sell_dt, 12 if is_equity else 24)

        eff_cost = buy_val
        if is_equity and stt_paid and is_lt and buy_dt is not None and buy_dt <= GRANDFATHER_DATE and fmv_2018_total > ZERO:
            # s.55(2)(ac) grandfathering: deemed cost = max(actual_cost, min(fmv_2018, sale_price))
            eff_cost = max(buy_val, min(fmv_2018_total, sell_val))
            grandfathered_count += 1

        gain = sell_val - eff_cost
        if is_equity and stt_paid:
            if is_lt:
                ltcg_112a += gain
                bucket = "LTCG_112A"
            else:
                stcg_111a += gain
                bucket = "STCG_111A"
        elif at in ("DEBT_MF", "DEBT_MUTUAL_FUND", "MLD"):
            # Post-1-Apr-2023 specified mutual funds taxed at normal slab rates u/s 50AA
            stcg_normal += gain
            bucket = "STCG_NORMAL_50AA"
        else:
            if is_lt:
                ltcg_112 += gain
                bucket = "LTCG_112"
            else:
                stcg_normal += gain
                bucket = "STCG_NORMAL"
        matched_lots.append({"symbol": _safe_text(symbol), "bucket": bucket, "qty": _m(qty), "days": days, "gain": _m(gain)})

    if is_tradebook:
        # FIFO matching per (symbol, asset_type) sorted chronologically
        enriched = []
        for idx, r in enumerate(rows):
            sym = _pick(r, "symbol", "scrip", "stock", "isin", "instrument", default=f"ROW_{idx+1}")
            side = _pick(r, "trade_type", "side", "action", "buy_sell").upper()
            dt = _parse_date(_pick(r, "trade_date", "date", "execution_date"))
            qty = _d(_pick(r, "quantity", "qty", default="0"))
            price = _d(_pick(r, "price", "rate", "avg_price", default="0"))
            val = _d(_pick(r, "value", "amount", "total_value")) or (qty * price)
            if qty < ZERO or price < ZERO or val < ZERO:
                raise ValueError(f"Negative tradebook quantity/price/value rejected for {_safe_text(sym)}")
            at = _pick(r, "asset_type", "segment", "category", default="EQUITY")
            stt_raw = _pick(r, "stt_paid", "stt", default="true").lower()
            stt = stt_raw not in ("false", "0", "no", "n")
            fmv_u = _d(_pick(r, "fmv_2018", "fmv_31jan2018", default="0"))
            if fmv_u < ZERO:
                raise ValueError(f"Negative fmv_2018 rejected for {_safe_text(sym)}")
            if fmv_u == ZERO and qty > ZERO:
                fmv_tot_r = _d(_pick(r, "fmv_2018_total", "fmv_2018_value", default="0"))
                if fmv_tot_r < ZERO:
                    raise ValueError(f"Negative fmv_2018_total rejected for {_safe_text(sym)}")
                if fmv_tot_r > ZERO:
                    fmv_u = fmv_tot_r / qty
            if dt is None:
                warnings.append(f"Missing trade_date for {_safe_text(sym)} — s.112A grandfathering blocked.")
            enriched.append((dt, idx, sym, side, qty, (val / qty if qty > 0 else ZERO), at, stt, fmv_u))
        # Sort chronologically; on the same trade_date process BUY lots before SELL (handles newest-first broker CSVs).
        enriched.sort(key=lambda x: (x[0] is None, x[0] or date.max, 0 if x[3] in ("BUY", "B") else 1, x[1]))

        buy_q: dict[tuple[str, str], deque[list[Any]]] = defaultdict(deque)
        for dt, _idx, sym, side, qty, unit_p, at, stt, fmv_u in enriched:
            if qty <= ZERO:
                continue
            key = (sym.strip().upper(), at.upper())
            if side in ("BUY", "B"):
                buy_q[key].append([dt, qty, unit_p, stt, fmv_u])
            elif side in ("SELL", "S"):
                rem = qty
                while rem > ZERO and buy_q[key]:
                    lot = buy_q[key][0]
                    take = min(rem, lot[1])
                    _classify_lot(sym, at, bool(lot[3] and stt), lot[0], dt, take, take * lot[2], take * unit_p, take * lot[4])
                    lot[1] -= take
                    rem -= take
                    if lot[1] <= ZERO:
                        buy_q[key].popleft()
                if rem > ZERO:
                    warnings.append(f"Unmatched SELL quantity {_m(rem)} for {_safe_text(sym)} (missing prior BUY lot; cost defaulted NOT assumed).")
    else:
        for idx, r in enumerate(rows):
            sym = _pick(r, "symbol", "scrip_name", "scrip", "stock", "security", "isin", "instrument", default=f"LOT_{idx+1}")
            qty = _d(_pick(r, "quantity", "qty", default="1"))
            buy_v = _d(_pick(r, "buy_value", "cost_value", "purchase_value", "cost_of_acquisition", "buy_amount"))
            sell_v = _d(_pick(r, "sell_value", "sale_value", "proceeds", "sell_amount"))
            if buy_v == ZERO and sell_v == ZERO:
                bp = _d(_pick(r, "buy_price", "purchase_price", default="0"))
                sp = _d(_pick(r, "sell_price", "sale_price", default="0"))
                if bp < ZERO or sp < ZERO:
                    raise ValueError(f"Negative buy/sell price rejected for {_safe_text(sym)}")
                buy_v = qty * bp
                sell_v = qty * sp
            if qty < ZERO or buy_v < ZERO or sell_v < ZERO:
                raise ValueError(f"Negative quantity/buy_value/sell_value rejected for {_safe_text(sym)}")
            b_dt = _parse_date(_pick(r, "buy_date", "entry_date", "purchase_date", "acquired_date"))
            s_dt = _parse_date(_pick(r, "sell_date", "exit_date", "sale_date"))
            at = _pick(r, "asset_type", "segment", "category", "type", default="EQUITY")
            if b_dt is None:
                warnings.append(f"Missing buy_date for {_safe_text(sym)} — conservatively classified short-term; s.112A grandfathering blocked.")
            if s_dt is None:
                warnings.append(f"Missing sell_date for {_safe_text(sym)} — holding period unverified.")
            if b_dt is not None and s_dt is not None and s_dt < b_dt:
                warnings.append(f"Reversed dates (sell_date < buy_date) for {_safe_text(sym)} — review short-sale or date typo.")
            stt_raw = _pick(r, "stt_paid", "stt", default="true").lower()
            stt = stt_raw not in ("false", "0", "no", "n")
            fmv_tot = _d(_pick(r, "fmv_2018_total", "fmv_2018_value", default="0"))
            if fmv_tot == ZERO:
                fmv_unit = _d(_pick(r, "fmv_2018", "fmv_31jan2018", default="0"))
                if fmv_unit < ZERO:
                    raise ValueError(f"Negative fmv_2018 rejected for {_safe_text(sym)}")
                fmv_tot = fmv_unit * qty
            if fmv_tot < ZERO:
                raise ValueError(f"Negative fmv_2018_total rejected for {_safe_text(sym)}")
            _classify_lot(sym, at, stt, b_dt, s_dt, qty, buy_v, sell_v, fmv_tot)

    return {
        "mode": "FIFO_TRADEBOOK" if is_tradebook else "REALIZED_PNL",
        "rows_processed": len(rows),
        "lots_matched": len(matched_lots),
        "grandfathered_112a_lots": grandfathered_count,
        "capital_gains": {
            "stcg_normal": _m(stcg_normal),
            "stcg_111a": _m(stcg_111a),
            "ltcg_112a": _m(ltcg_112a),
            "ltcg_112_no_index": _m(ltcg_112),
            "vda_proceeds": _m(vda_proceeds),
            "vda_cost": _m(vda_cost),
        },
        "business": {
            "fno_net_profit": _m(fno_profit),
            "fno_turnover": _m(fno_turnover),
            "speculative_net_profit": _m(intraday_profit),
        },
        "sample_lots": matched_lots[:50],
        "warnings": warnings[:20],
    }


def _parse_bool_strict(raw: Any, default: bool = False) -> bool:
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        s = raw.strip().lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
    raise ValueError(f"Invalid boolean flag: {raw!r}")


def _first_present(doc: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in doc and doc[k] not in (None, ""):
            return doc[k]
    return None


def _d_non_neg(raw: Any, field: str) -> Decimal:
    v = _d(raw)
    if v < ZERO:
        raise ValueError(f"Negative value rejected for {field}: {v}")
    return v


def parse_form16_payload(raw_text: str, fmt: str = "auto") -> dict[str, Any]:
    """Parse synthetic Form 16 Part-B JSON or key-value CSV into AutoCA employer & deduction fields."""
    if raw_text.startswith("\ufeff"):
        raise ValueError("Form 16 UTF-8 BOM not allowed")
    text = raw_text.strip()
    if fmt == "json" or (fmt == "auto" and text.startswith("{")):
        doc = _parse_strict_json_obj(text, "Form 16")
        return {
            "employer": {
                "gross_salary": _m(_d_non_neg(_first_present(doc, "gross_salary", "salary_17_1"), "gross_salary")),
                "perquisites": _m(_d_non_neg(_first_present(doc, "perquisites", "perquisites_17_2"), "perquisites")),
                "basic_plus_da": _m(_d_non_neg(_first_present(doc, "basic_plus_da"), "basic_plus_da")),
                "hra_received": _m(_d_non_neg(_first_present(doc, "hra_received", "hra_exempt_10_13a"), "hra_received")),
                "rent_paid": _m(_d_non_neg(_first_present(doc, "rent_paid"), "rent_paid")),
                "metro_city": _parse_bool_strict(doc.get("metro_city"), False),
                "professional_tax": _m(_d_non_neg(_first_present(doc, "professional_tax", "tax_on_employment_16_iii"), "professional_tax")),
                "employer_nps_80ccd2": _m(_d_non_neg(_first_present(doc, "employer_nps_80ccd2", "sec_80ccd2"), "employer_nps_80ccd2")),
                "employer_type": str(doc.get("employer_type", "PRIVATE")),
            },
            "deductions": {
                "80C": _m(_d_non_neg(_first_present(doc, "80C", "sec_80c"), "80C")),
                "80D": _m(_d_non_neg(_first_present(doc, "80D", "sec_80d"), "80D")),
                "80CCD_1B": _m(_d_non_neg(_first_present(doc, "80CCD_1B", "sec_80ccd1b"), "80CCD_1B")),
                "80E": _m(_d_non_neg(_first_present(doc, "80E", "sec_80e"), "80E")),
            },
            "credits": {"tds": _m(_d_non_neg(_first_present(doc, "tds", "tds_192"), "tds"))},
        }
    rows = _read_csv_rows(text)
    kv: dict[str, str] = {}
    for r in rows:
        k = _pick(r, "field", "key", "line_item", "code").lower().replace(" ", "_")
        v = _pick(r, "amount", "value")
        if k:
            kv[k] = v
    return {
        "employer": {
            "gross_salary": _m(_d_non_neg(_first_present(kv, "gross_salary", "salary_17_1"), "gross_salary")),
            "perquisites": _m(_d_non_neg(_first_present(kv, "perquisites", "perquisites_17_2"), "perquisites")),
            "basic_plus_da": _m(_d_non_neg(_first_present(kv, "basic_plus_da"), "basic_plus_da")),
            "hra_received": _m(_d_non_neg(_first_present(kv, "hra_received"), "hra_received")),
            "rent_paid": _m(_d_non_neg(_first_present(kv, "rent_paid"), "rent_paid")),
            "metro_city": _parse_bool_strict(kv.get("metro_city"), False),
            "professional_tax": _m(_d_non_neg(_first_present(kv, "professional_tax"), "professional_tax")),
            "employer_nps_80ccd2": _m(_d_non_neg(_first_present(kv, "employer_nps_80ccd2"), "employer_nps_80ccd2")),
            "employer_type": kv.get("employer_type", "PRIVATE").upper(),
        },
        "deductions": {
            "80C": _m(_d_non_neg(_first_present(kv, "80c", "sec_80c"), "80C")),
            "80D": _m(_d_non_neg(_first_present(kv, "80d", "sec_80d"), "80D")),
            "80CCD_1B": _m(_d_non_neg(_first_present(kv, "80ccd_1b", "sec_80ccd1b"), "80CCD_1B")),
            "80E": _m(_d_non_neg(_first_present(kv, "80e", "sec_80e"), "80E")),
        },
        "credits": {"tds": _m(_d_non_neg(_first_present(kv, "tds", "tds_192"), "tds"))},
    }


def parse_ais_statement(raw_text: str) -> dict[str, str]:
    """Normalize ITD AIS/26AS JSON (incl. SFT-016/017/018 & TDS-192/194/194A/194S codes) OR CSV."""
    if raw_text.startswith("\ufeff"):
        raise ValueError("AIS UTF-8 BOM not allowed")
    text = raw_text.strip()
    totals = {
        "salary": ZERO,
        "interest_savings": ZERO,
        "interest_deposits": ZERO,
        "dividends": ZERO,
        "stcg_111a": ZERO,
        "ltcg_112a": ZERO,
        "vda_proceeds": ZERO,
        "tds": ZERO,
    }
    code_map = {
        "TDS-192": "salary", "SALARY": "salary",
        "SFT-016": "interest_deposits", "TDS-194A": "interest_deposits", "FD_INTEREST": "interest_deposits",
        "SAVINGS_INTEREST": "interest_savings", "SB_INTEREST": "interest_savings",
        "TDS-194": "dividends", "DIVIDEND": "dividends", "DIVIDENDS": "dividends",
        "SFT-017-STCG": "stcg_111a", "STCG_111A": "stcg_111a",
        "SFT-017-LTCG": "ltcg_112a", "LTCG_112A": "ltcg_112a",
        "SFT-018": "vda_proceeds", "TDS-194S": "vda_proceeds", "VDA": "vda_proceeds",
    }

    if text.startswith("{"):
        doc = _parse_strict_json_obj(text, "AIS")
        raw_entries = doc.get("entries")
        if raw_entries is None:
            raw_entries = []
        if not isinstance(raw_entries, list):
            raise ValueError("AIS JSON 'entries' must be an array")
        entry_seen: set[str] = set()
        for entry in raw_entries:
            if not isinstance(entry, dict):
                continue
            code = str(entry.get("code") or entry.get("category") or "").strip().upper()
            amt = _d_non_neg(entry.get("amount"), f"AIS.entries[{code}].amount")
            tds_amt = _d_non_neg(entry.get("tds"), f"AIS.entries[{code}].tds")
            if code in code_map:
                fld = code_map[code]
                totals[fld] += amt
                entry_seen.add(fld)
            if tds_amt != ZERO:
                totals["tds"] += tds_amt
                entry_seen.add("tds")
        for k in list(totals):
            if k in doc and k not in entry_seen:
                totals[k] += _d_non_neg(doc[k], f"AIS.{k}")
        return {k: _m(v) for k, v in totals.items()}

    rows = _read_csv_rows(text)
    for r in rows:
        code = _pick(r, "code", "category", "info_code", "type").upper()
        amt = _d_non_neg(_pick(r, "amount", "gross_amount", "value"), f"AIS.{code}.amount")
        tds_amt = _d_non_neg(_pick(r, "tds", "tax_deducted"), f"AIS.{code}.tds")
        if code in code_map:
            totals[code_map[code]] += amt
        elif "SAVING" in code:
            totals["interest_savings"] += amt
        elif "FD" in code or "DEPOSIT" in code:
            totals["interest_deposits"] += amt
        elif "DIV" in code:
            totals["dividends"] += amt
        totals["tds"] += tds_amt
    return {k: _m(v) for k, v in totals.items()}


def parse_bank_interest_csv(csv_text: str) -> dict[str, Any]:
    """Scan bank statement CSV to extract savings interest, FD interest, and TDS deducted."""
    rows = _read_csv_rows(csv_text)
    sav = ZERO
    fd = ZERO
    tds = ZERO
    matched = 0
    for r in rows:
        desc = _pick(r, "description", "narration", "particulars", "remarks").upper()
        cr = _d(_pick(r, "credit", "deposit", "cr_amount", "amount"))
        dr = _d(_pick(r, "debit", "withdrawal", "dr_amount"))
        is_int = bool(re.search(r"\b(?:INT|INTEREST)\b", desc))
        if cr > ZERO and is_int:
            matched += 1
            if re.search(r"\b(?:FD|TERM DEPOSIT|RD|TDR)\b", desc):
                fd += cr
            else:
                sav += cr
        elif dr > ZERO and "TDS" in desc and (is_int or "194A" in desc or re.search(r"\bFD\b", desc)):
            tds += dr
    return {
        "rows_scanned": len(rows),
        "interest_lines_matched": matched,
        "interest_savings": _m(sav),
        "interest_deposits": _m(fd),
        "tds_detected": _m(tds),
    }


DEMO_BROKER_CSV = """symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,stt_paid,fmv_2018_total
INFY,EQUITY,2017-03-10,2025-10-12,100,90000.00,185000.00,true,115000.00
TCS,EQUITY,2025-05-01,2025-11-20,25,85000.00,115000.00,true,0.00
NIFTY_FUT,FNO,2025-08-05,2025-08-12,50,120000.00,108000.00,true,0.00
BTC,CRYPTO,2024-06-15,2025-09-01,1,200000.00,320000.00,false,0.00
RELIANCE,INTRADAY,2025-09-10,2025-09-10,40,110000.00,118500.00,true,0.00
"""

DEMO_FIFO_TRADEBOOK_CSV = """trade_date,symbol,side,quantity,price,asset_type,stt_paid,fmv_2018
2017-01-15,HDFCBANK,BUY,100,600.00,EQUITY,true,950.00
2025-01-10,HDFCBANK,BUY,50,1650.00,EQUITY,true,0.00
2025-11-05,HDFCBANK,SELL,120,1850.00,EQUITY,true,0.00
"""


def _prev_month_end(dt: date) -> date:
    """Rule 115 specified date: last day of the month immediately preceding the event month."""
    if dt.month == 1:
        return date(dt.year - 1, 12, 31)
    pm = dt.month - 1
    return date(dt.year, pm, calendar.monthrange(dt.year, pm)[1])


def apply_corporate_actions_to_lots(
    lots: list[dict[str, Any]],
    actions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Adjust equity holding lots for BONUS, SPLIT, RIGHTS & DEMERGER (s.49(2C)/(2D), s.55(2)(aa), s.2(42A)).

    Exact Decimal arithmetic (zero floats). Preserves original buy_date on SPLIT & DEMERGER;
    resets holding period to allotment_date on BONUS & RIGHTS; never invents missing FMV.
    """
    if not isinstance(lots, list) or not isinstance(actions, list):
        raise ValueError("lots and actions must be JSON arrays")
    if len(lots) > 5000 or len(actions) > 500:
        raise ValueError("Corporate-action batch exceeds limit (5000 lots / 500 actions)")

    cur_lots: list[dict[str, Any]] = []
    for idx, row in enumerate(lots):
        if not isinstance(row, dict):
            raise ValueError(f"Lot {idx} must be an object")
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym:
            raise ValueError(f"Lot {idx} missing symbol")
        b_dt = _parse_date(row.get("buy_date"))
        if b_dt is None:
            raise ValueError(f"Lot {idx} ({sym}) missing valid buy_date")
        qty = _d_non_neg(row.get("quantity"), f"lot[{idx}].quantity")
        cost = _d_non_neg(row.get("total_cost"), f"lot[{idx}].total_cost")
        if qty <= ZERO:
            raise ValueError(f"Lot {idx} ({sym}) quantity must be > 0")
        fmv = _d_non_neg(row.get("fmv_2018_total", "0"), f"lot[{idx}].fmv_2018_total")
        cur_lots.append({
            "symbol": _safe_text(sym, 40),
            "buy_date": b_dt,
            "quantity": qty,
            "total_cost": cost,
            "fmv_2018_total": fmv,
            "source_event": str(row.get("source_event") or "ORIGINAL"),
            "rule_section": str(row.get("rule_section") or "s.48"),
        })

    def _ratio_pair(act: dict[str, Any], idx: int) -> tuple[Decimal, Decimal]:
        num = _d_non_neg(act.get("ratio_new"), f"action[{idx}].ratio_new")
        den = _d_non_neg(act.get("ratio_old"), f"action[{idx}].ratio_old")
        if num <= ZERO or den <= ZERO:
            raise ValueError(f"Action {idx} ratio_new and ratio_old must be > 0")
        return num, den

    audit_log: list[dict[str, str]] = []
    for idx, act in enumerate(actions):
        if not isinstance(act, dict):
            raise ValueError(f"Action {idx} must be an object")
        sym = str(act.get("symbol") or "").strip().upper()
        kind = str(act.get("action_type") or "").strip().upper()
        ev_dt = _parse_date(act.get("event_date"))
        if not sym or ev_dt is None:
            raise ValueError(f"Action {idx} requires symbol and valid event_date")
        if kind not in ("BONUS", "SPLIT", "RIGHTS", "DEMERGER"):
            raise ValueError(f"Unsupported corporate action_type {kind!r} (expected BONUS, SPLIT, RIGHTS, or DEMERGER)")

        next_lots: list[dict[str, Any]] = []
        affected = 0
        if kind == "BONUS":
            num, den = _ratio_pair(act, idx)
            bonus_fmv_unit = _d_non_neg(act.get("fmv_2018_per_share", "0"), f"action[{idx}].fmv_2018_per_share")
            eligible_qty = sum((l["quantity"] for l in cur_lots if l["symbol"] == sym and l["buy_date"] <= ev_dt), ZERO)
            bonus_qty = (eligible_qty * num / den).to_integral_value(rounding="ROUND_FLOOR")
            next_lots.extend(cur_lots)
            if bonus_qty > ZERO:
                # Pre-31-Jan-2018 bonus allotment may qualify for s.55(2)(ac) grandfathering FMV; post-Jan-2018 cost is strictly Nil.
                fmv_tot = (bonus_qty * bonus_fmv_unit) if (ev_dt <= GRANDFATHER_DATE and bonus_fmv_unit > ZERO) else ZERO
                next_lots.append({
                    "symbol": _safe_text(sym, 40),
                    "buy_date": ev_dt,
                    "quantity": bonus_qty,
                    "total_cost": ZERO,
                    "fmv_2018_total": fmv_tot,
                    "source_event": "BONUS",
                    "rule_section": "s.55(2)(aa)(iiia)" + ("+55(2)(ac)" if fmv_tot > ZERO else ""),
                })
                affected = 1
            audit_log.append({"action": "BONUS", "symbol": sym, "event_date": ev_dt.isoformat(), "detail": f"Added {_m(bonus_qty)} shares at Nil cost (holding starts {ev_dt.isoformat()})"})
        elif kind == "SPLIT":
            num, den = _ratio_pair(act, idx)
            for l in cur_lots:
                if l["symbol"] == sym and l["buy_date"] <= ev_dt:
                    new_q = l["quantity"] * num / den
                    next_lots.append({
                        **l,
                        "quantity": new_q,
                        "source_event": "SPLIT",
                        "rule_section": "s.2(42A)/s.55(2)(b)",
                    })
                    affected += 1
                else:
                    next_lots.append(l)
            audit_log.append({"action": "SPLIT", "symbol": sym, "event_date": ev_dt.isoformat(), "detail": f"Split {num}:{den} on {affected} lot(s); total cost & original buy_date preserved"})
        elif kind == "RIGHTS":
            sub_qty = _d_non_neg(act.get("subscribed_qty"), f"action[{idx}].subscribed_qty")
            sub_price = _d_non_neg(act.get("subscription_price"), f"action[{idx}].subscription_price")
            if sub_qty <= ZERO:
                raise ValueError(f"RIGHTS action {idx} requires subscribed_qty > 0")
            next_lots.extend(cur_lots)
            next_lots.append({
                "symbol": _safe_text(sym, 40),
                "buy_date": ev_dt,
                "quantity": sub_qty,
                "total_cost": (sub_qty * sub_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "fmv_2018_total": ZERO,
                "source_event": "RIGHTS",
                "rule_section": "s.55(2)(aa)(iii)",
            })
            affected = 1
            audit_log.append({"action": "RIGHTS", "symbol": sym, "event_date": ev_dt.isoformat(), "detail": f"Added {_m(sub_qty)} rights shares at {_m(sub_price)}/sh"})
        elif kind == "DEMERGER":
            res_sym = str(act.get("resulting_symbol") or "").strip().upper()
            ratio_pct = _d_non_neg(act.get("cost_ratio_pct"), f"action[{idx}].cost_ratio_pct")
            share_num, share_den = _ratio_pair(act, idx)
            if not res_sym:
                raise ValueError(f"DEMERGER action {idx} requires resulting_symbol")
            if ratio_pct <= ZERO or ratio_pct >= Decimal("100"):
                raise ValueError(f"DEMERGER cost_ratio_pct must be strictly between 0 and 100 (got {ratio_pct})")
            for l in cur_lots:
                if l["symbol"] == sym and l["buy_date"] <= ev_dt:
                    res_cost = (l["total_cost"] * ratio_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    rem_cost = l["total_cost"] - res_cost
                    res_fmv = (l["fmv_2018_total"] * ratio_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    rem_fmv = l["fmv_2018_total"] - res_fmv
                    res_qty = (l["quantity"] * share_num / share_den).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                    next_lots.append({**l, "total_cost": rem_cost, "fmv_2018_total": rem_fmv, "source_event": "DEMERGER_PARENT", "rule_section": "s.49(2D)"})
                    if res_qty > ZERO:
                        next_lots.append({
                            "symbol": _safe_text(res_sym, 40),
                            "buy_date": l["buy_date"],  # s.2(42A)(g): original holding period preserved!
                            "quantity": res_qty,
                            "total_cost": res_cost,
                            "fmv_2018_total": res_fmv,
                            "source_event": "DEMERGER_RESULTING",
                            "rule_section": "s.49(2C)+s.2(42A)(g)",
                        })
                    affected += 1
                else:
                    next_lots.append(l)
            audit_log.append({"action": "DEMERGER", "symbol": sym, "event_date": ev_dt.isoformat(), "detail": f"Apportioned {ratio_pct}% cost to {res_sym} u/s 49(2C)/(2D); original buy_date preserved"})
        cur_lots = next_lots

    formatted = [
        {
            "symbol": l["symbol"],
            "buy_date": l["buy_date"].isoformat(),
            "quantity": f"{l['quantity']:.4f}".rstrip("0").rstrip(".") or "0",
            "total_cost": _m(l["total_cost"]),
            "fmv_2018_total": _m(l["fmv_2018_total"]),
            "source_event": l["source_event"],
            "rule_section": l["rule_section"],
        }
        for l in cur_lots
    ]
    total_cost = sum((l["total_cost"] for l in cur_lots), ZERO)
    return {
        "status": "COMPUTED_DRAFT_UNAPPROVED",
        "lot_count": len(formatted),
        "total_adjusted_cost": _m(total_cost),
        "lots": formatted,
        "audit_log": audit_log,
        "claims": {"approved": False, "ca_verified": False},
    }


def compute_foreign_rsu_ttbr(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Rule 115 SBI TTBR INR converter for foreign RSU/ESOP vests, dividends & sales (zero fabricated FX rates!)."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty JSON array")
    if len(events) > 500:
        raise ValueError("Foreign RSU event batch exceeds 500 rows")

    perq_inr = div_inr = sale_proceeds_inr = sale_cost_inr = foreign_tax_inr = ZERO
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    requires_form67 = False

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event {idx} must be an object")
        kind = str(ev.get("event_type") or "").strip().upper()
        if kind not in ("SALARY_VEST", "DIVIDEND", "CAPITAL_GAIN_SALE"):
            raise ValueError(f"Unsupported foreign event_type {kind!r} (expected SALARY_VEST, DIVIDEND, or CAPITAL_GAIN_SALE)")
        ev_dt = _parse_date(ev.get("event_date"))
        if ev_dt is None:
            raise ValueError(f"Event {idx} requires valid event_date (YYYY-MM-DD)")
        ccy = str(ev.get("currency") or "USD").strip().upper()[:8]
        gross_fx = _d_non_neg(ev.get("gross_amount_fx"), f"event[{idx}].gross_amount_fx")
        cost_fx = _d_non_neg(ev.get("cost_basis_fx", "0"), f"event[{idx}].cost_basis_fx")
        ftax_fx = _d_non_neg(ev.get("foreign_tax_withheld_fx", "0"), f"event[{idx}].foreign_tax_withheld_fx")
        ttbr_raw = ev.get("sbi_ttbr_rate")
        if ttbr_raw in (None, ""):
            raise ValueError(f"Event {idx}: caller must supply verified SBI TTBR rate (never fabricated)")
        ttbr = _d_non_neg(ttbr_raw, f"event[{idx}].sbi_ttbr_rate")
        if ttbr <= ZERO:
            raise ValueError(f"Event {idx}: sbi_ttbr_rate must be > 0")
        spec_dt = _prev_month_end(ev_dt)
        supplied_rate_dt = _parse_date(ev.get("ttbr_rate_date"))
        if supplied_rate_dt is not None and supplied_rate_dt > spec_dt:
            warnings.append(f"Event {idx}: ttbr_rate_date ({supplied_rate_dt}) is after Rule 115 specified date ({spec_dt}); verify holiday card date.")

        g_inr = (gross_fx * ttbr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        c_inr = (cost_fx * ttbr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        t_inr = (ftax_fx * ttbr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if t_inr > ZERO:
            requires_form67 = True
        if kind == "SALARY_VEST":
            perq_inr += g_inr
        elif kind == "DIVIDEND":
            div_inr += g_inr
        else:
            sale_proceeds_inr += g_inr
            sale_cost_inr += c_inr
        foreign_tax_inr += t_inr
        rows.append({
            "event_type": kind,
            "event_date": ev_dt.isoformat(),
            "rule115_specified_ttbr_date": spec_dt.isoformat(),
            "currency": ccy,
            "sbi_ttbr_rate": f"{ttbr}",
            "gross_inr": _m(g_inr),
            "cost_basis_inr": _m(c_inr),
            "foreign_tax_withheld_inr": _m(t_inr),
        })

    if requires_form67:
        warnings.append("Foreign tax withheld > 0: Form 67 filing & DTAA/FTC verification required (recommend CA check).")
    warnings.append("Schedule FA reporting uses exact-date SBI TTBR for peak/closing balances (separate from Rule 115 income conversion).")
    return {
        "status": "DRAFT_RULE_115_CONVERSION_UNAPPROVED",
        "rule": "Income-tax Rule 115 (SBI TTBR on last day of month immediately preceding event month)",
        "totals_inr": {
            "salary_perquisite_inr": _m(perq_inr),
            "dividend_inr": _m(div_inr),
            "sale_proceeds_inr": _m(sale_proceeds_inr),
            "sale_cost_basis_inr": _m(sale_cost_inr),
            "foreign_gain_inr_raw": _m(sale_proceeds_inr - sale_cost_inr),
            "foreign_tax_withheld_inr": _m(foreign_tax_inr),
        },
        "schedule_fa_required": True,
        "form_67_required_for_ftc": requires_form67,
        "ca_review_recommended": requires_form67,
        "events": rows,
        "warnings": warnings,
        "claims": {"fx_rate_fetched_live": False, "dtaa_verified": False, "approved": False},
    }
