"""O(N) Multi-Source TDS/TCS Tax Credit Reconciliation Engine (Phase D)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Any

PAISE = 100
RE_PAN = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z]$")
RE_TAN = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")


def _to_paise_pos(val: Any) -> int:
    if isinstance(val, bool) or val in (None, ""):
        raise ValueError(f"Invalid TDS/TCS amount: {val!r}")
    s = str(val).replace(",", "").strip()
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid TDS/TCS decimal: {val!r}") from exc
    if not d.is_finite() or d < 0:
        raise ValueError(f"TDS/TCS amount must be finite and >= 0: {val!r}")
    return int((d * Decimal(PAISE)).to_integral_exact()) if d.as_tuple().exponent >= -2 else int((d * Decimal(PAISE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _fmt(paise: int) -> str:
    return f"{paise // PAISE}.{paise % PAISE:02d}"


def _dedup_rows(rows: list[dict[str, Any]], *, expected_pan: str, expected_period: str) -> tuple[dict[tuple[str, str, str], int], list[dict[str, str]], int]:
    """Normalize, deduplicate exact certificate rows, and flag PAN/period mismatches."""
    seen_exact: set[tuple[str, str, str, str, int]] = set()
    agg: dict[tuple[str, str, str], int] = {}
    anomalies: list[dict[str, str]] = []
    dups_dropped = 0
    exp_pan = expected_pan.strip().upper()
    exp_per = expected_period.strip().upper()

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            anomalies.append({"code": "MALFORMED_ROW", "detail": f"Row {idx} is not an object"})
            continue
        tan = str(row.get("deductor_tan") or "").strip().upper()
        pan = str(row.get("pan") or exp_pan).strip().upper()
        sec = str(row.get("section") or "").strip().upper()
        per = str(row.get("period") or exp_per).strip().upper()
        cert = str(row.get("cert_no") or "").strip().upper()
        amt_p = _to_paise_pos(row.get("amount"))

        if not RE_TAN.fullmatch(tan):
            anomalies.append({"code": "INVALID_TAN", "detail": f"Row {idx}: TAN {tan!r} malformed"})
            continue
        if exp_pan and pan != exp_pan:
            anomalies.append({"code": "PAN_MISMATCH", "detail": f"Row {idx}: TAN {tan} sec {sec} PAN mismatch"})
            continue
        if exp_per and per != exp_per:
            anomalies.append({"code": "PERIOD_MISMATCH", "detail": f"Row {idx}: TAN {tan} period {per} != {exp_per}"})
            continue
        if not sec:
            anomalies.append({"code": "MISSING_SECTION", "detail": f"Row {idx}: TAN {tan} missing section"})
            continue

        dedup_sig = (tan, sec, per, cert, amt_p)
        if cert and dedup_sig in seen_exact:
            dups_dropped += 1
            continue
        if cert:
            seen_exact.add(dedup_sig)
        key = (tan, sec, per)
        agg[key] = agg.get(key, 0) + amt_p
    return agg, anomalies, dups_dropped


def reconcile_tax_credits(
    *,
    taxpayer_pan: str,
    period: str,
    claimed_records: list[dict[str, Any]],
    authoritative_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reconcile claimed Form 16/16A/Challan rows against authoritative 26AS/AIS rows.

    Unmatched claimed credits are NEVER auto-confirmed as eligible tax credit.
    """
    if not isinstance(claimed_records, list) or not isinstance(authoritative_records, list):
        raise ValueError("claimed_records and authoritative_records must be lists")
    pan_norm = str(taxpayer_pan or "").strip().upper()
    if pan_norm and not RE_PAN.fullmatch(pan_norm):
        raise ValueError(f"Invalid taxpayer PAN format: {pan_norm!r}")

    claimed_agg, c_anom, c_dups = _dedup_rows(claimed_records, expected_pan=pan_norm, expected_period=period)
    auth_agg, a_anom, a_dups = _dedup_rows(authoritative_records, expected_pan=pan_norm, expected_period=period)

    all_keys = sorted(set(claimed_agg.keys()) | set(auth_agg.keys()))
    confirmed_p = 0
    unmatched_claimed_p = 0
    unclaimed_source_p = 0
    discrepancy_rows: list[dict[str, Any]] = []
    counts = {
        "MATCHED_CONFIRMED": 0,
        "AMOUNT_MISMATCH": 0,
        "CLAIMED_UNMATCHED": 0,
        "SOURCE_UNCLAIMED_CHECK": 0,
    }

    for key in all_keys:
        tan, sec, per = key
        c_amt = claimed_agg.get(key, 0)
        a_amt = auth_agg.get(key, 0)
        if key in claimed_agg and key in auth_agg:
            if c_amt == a_amt:
                counts["MATCHED_CONFIRMED"] += 1
                confirmed_p += a_amt
            else:
                counts["AMOUNT_MISMATCH"] += 1
                confirmed_p += min(c_amt, a_amt)
                diff = c_amt - a_amt
                if diff > 0:
                    unmatched_claimed_p += diff
                else:
                    unclaimed_source_p += -diff
                discrepancy_rows.append({
                    "deductor_tan": tan,
                    "section": sec,
                    "period": per,
                    "status": "AMOUNT_MISMATCH",
                    "claimed": _fmt(c_amt),
                    "authoritative_26as_ais": _fmt(a_amt),
                    "delta": f"{'-' if diff < 0 else ''}{_fmt(abs(diff))}",
                })
        elif key in claimed_agg:
            counts["CLAIMED_UNMATCHED"] += 1
            unmatched_claimed_p += c_amt
            discrepancy_rows.append({
                "deductor_tan": tan,
                "section": sec,
                "period": per,
                "status": "CLAIMED_UNMATCHED",
                "claimed": _fmt(c_amt),
                "authoritative_26as_ais": "0.00",
                "delta": _fmt(c_amt),
            })
        else:
            counts["SOURCE_UNCLAIMED_CHECK"] += 1
            unclaimed_source_p += a_amt
            discrepancy_rows.append({
                "deductor_tan": tan,
                "section": sec,
                "period": per,
                "status": "SOURCE_UNCLAIMED_CHECK",
                "claimed": "0.00",
                "authoritative_26as_ais": _fmt(a_amt),
                "delta": f"-{_fmt(a_amt)}",
            })

    has_issues = bool(discrepancy_rows or c_anom or a_anom)
    return {
        "period": period,
        "overall_status": "RECONCILED_CLEAN" if not has_issues else "DISCREPANCY_REVIEW_REQUIRED",
        "counts": counts,
        "duplicates_dropped": {"claimed": c_dups, "authoritative": a_dups},
        "confirmed_credit_total": _fmt(confirmed_p),
        "held_unmatched_claimed_total": _fmt(unmatched_claimed_p),
        "unclaimed_source_total": _fmt(unclaimed_source_p),
        "anomalies": c_anom + a_anom,
        "discrepancies": discrepancy_rows[:200],
        "claims": {
            "unmatched_credits_auto_confirmed": False,
            "official_traces_connected": False,
        },
    }
