"""Commercial SaaS plan catalog, entitlements, draft GST invoicing, proration & honest metrics.

Modular monolith billing domain for ReduceTaxPe:
- Pure Python stdlib, exact Decimal money only (zero floats).
- Live payments are STRICTLY OFF (`LIVE_PAYMENTS_ENABLED = False`).
- GST rate/SAC status is explicitly marked `NEEDS_VERIFICATION` until CA/counsel sign-off.
- Zero fake MRR/revenue/customers: live metrics report actual ledger counts only (0 until launched).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import hmac
import json
from typing import Any

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
LIVE_PAYMENTS_ENABLED = False
PRICING_STATUS = "PLANNED_DRAFT_NOT_LIVE_PRICING"
GST_RATE_STATUS = "NEEDS_VERIFICATION"

SAAS_PLANS: dict[str, dict[str, Any]] = {
    "FREE": {
        "name": "Free Forever",
        "segment": "INDIVIDUAL",
        "annual_price_inr": "0.00",
        "monthly_price_inr": "0.00",
        "max_returns": 2,
        "max_clients": 0,
        "max_staff": 0,
        "features": ["OLD_VS_NEW", "SMART_IMPORT_CSV", "OPTIMIZER", "ADVANCE_TAX", "CTC_PLANNER"],
    },
    "PRO_ANNUAL": {
        "name": "ReduceTaxPe Pro",
        "segment": "INDIVIDUAL_INVESTOR",
        "annual_price_inr": "999.00",
        "monthly_price_inr": "129.00",
        "max_returns": 5,
        "max_clients": 0,
        "max_staff": 0,
        "features": ["OLD_VS_NEW", "SMART_IMPORT_CSV", "OPTIMIZER", "ADVANCE_TAX", "CTC_PLANNER", "CG_FIFO_CORP_ACTIONS", "FOREIGN_RSU_TTBR", "LOSS_LEDGER", "ITR_DRAFT_JSON"],
    },
    "ELITE_ANNUAL": {
        "name": "ReduceTaxPe Elite",
        "segment": "COMPLEX_INDIVIDUAL",
        "annual_price_inr": "1999.00",
        "monthly_price_inr": "229.00",
        "max_returns": 25,
        "max_clients": 0,
        "max_staff": 0,
        "features": ["OLD_VS_NEW", "SMART_IMPORT_CSV", "OPTIMIZER", "ADVANCE_TAX", "CTC_PLANNER", "CG_FIFO_CORP_ACTIONS", "FOREIGN_RSU_TTBR", "LOSS_LEDGER", "ITR_DRAFT_JSON", "DAG_TRACE", "CRITICAL_ADVISOR", "NOTICE_DOCTOR"],
    },
    "DUKAAN_GST_ANNUAL": {
        "name": "Dukaan GST + ITR",
        "segment": "SMB_DUKAAN",
        "annual_price_inr": "2999.00",
        "monthly_price_inr": "299.00",
        "max_returns": 12,
        "max_clients": 1,
        "max_staff": 1,
        "features": ["OLD_VS_NEW", "DUKAAN_GST_MONTHLY", "GSTR1_2B_3B_88A", "GSTR9_DRAFT", "EINVOICE_INV01_CHECK", "TDS_QUARTERLY_DRAFT", "TDS_WORKPAPER_TXT", "LOSS_LEDGER"],
    },
    "CA_STARTER_ANNUAL": {
        "name": "CA Firm Starter",
        "segment": "CA_FIRM",
        "annual_price_inr": "14999.00",
        "monthly_price_inr": "1499.00",
        "max_returns": 150,
        "max_clients": 25,
        "max_staff": 2,
        "features": ["OLD_VS_NEW", "DUKAAN_GST_MONTHLY", "GSTR1_2B_3B_88A", "GSTR9_DRAFT", "EINVOICE_INV01_CHECK", "TDS_QUARTERLY_DRAFT", "TDS_WORKPAPER_TXT", "BULK_TRIAGE", "AUDIT_CHAIN", "CG_FIFO_CORP_ACTIONS", "FOREIGN_RSU_TTBR", "LOSS_LEDGER", "DAG_TRACE"],
    },
    "CA_FIRM_ANNUAL": {
        "name": "CA Firm Scale",
        "segment": "CA_FIRM",
        "annual_price_inr": "35999.00",
        "monthly_price_inr": "3499.00",
        "max_returns": 1000,
        "max_clients": 200,
        "max_staff": 10,
        "features": ["OLD_VS_NEW", "DUKAAN_GST_MONTHLY", "GSTR1_2B_3B_88A", "GSTR9_DRAFT", "EINVOICE_INV01_CHECK", "TDS_QUARTERLY_DRAFT", "TDS_WORKPAPER_TXT", "BULK_TRIAGE", "AUDIT_CHAIN", "BULK_JOBS", "CG_FIFO_CORP_ACTIONS", "FOREIGN_RSU_TTBR", "LOSS_LEDGER", "DAG_TRACE", "CRITICAL_ADVISOR", "NOTICE_DOCTOR"],
    },
}

_PLAN_ORDER = ("FREE", "PRO_ANNUAL", "ELITE_ANNUAL", "DUKAAN_GST_ANNUAL", "CA_STARTER_ANNUAL", "CA_FIRM_ANNUAL")


def _m(val: Decimal) -> str:
    q = val.quantize(CENT, rounding=ROUND_HALF_UP)
    return f"{ZERO if q == ZERO else q:.2f}"


def list_public_plans() -> dict[str, Any]:
    return {
        "pricing_status": PRICING_STATUS,
        "live_payments_enabled": LIVE_PAYMENTS_ENABLED,
        "gst_rate_status": GST_RATE_STATUS,
        "currency": "INR",
        "plans": [{"plan_id": pid, **SAAS_PLANS[pid]} for pid in _PLAN_ORDER],
        "claims": {"live_payments_released": False, "approved_pricing": False, "gst_rate_verified": False},
    }


def compute_plan_invoice(
    plan_id: str,
    billing_cycle: str = "ANNUAL",
    *,
    gst_rate: Decimal = Decimal("0.18"),
    sac: str = "998314",
) -> dict[str, Any]:
    pid = str(plan_id or "").strip().upper()
    if pid not in SAAS_PLANS:
        raise ValueError(f"Unknown plan_id: {plan_id!r}")
    cyc = str(billing_cycle or "ANNUAL").strip().upper()
    if cyc not in ("ANNUAL", "MONTHLY"):
        raise ValueError("billing_cycle must be ANNUAL or MONTHLY")
    if isinstance(gst_rate, bool) or not isinstance(gst_rate, Decimal) or not gst_rate.is_finite() or gst_rate < ZERO or gst_rate > Decimal("1"):
        raise ValueError("gst_rate must be a finite Decimal in [0, 1]")
    if not isinstance(sac, str) or not (sac.isascii() and sac.isdigit() and 4 <= len(sac) <= 8):
        raise ValueError("sac must be 4..8 ASCII digits")

    plan = SAAS_PLANS[pid]
    key = "annual_price_inr" if cyc == "ANNUAL" else "monthly_price_inr"
    base = Decimal(plan[key])
    tax = (base * gst_rate).quantize(CENT, rounding=ROUND_HALF_UP)
    total = base + tax
    return {
        "draft_only": True,
        "pricing_status": PRICING_STATUS,
        "live_payments_enabled": LIVE_PAYMENTS_ENABLED,
        "plan_id": pid,
        "plan_name": plan["name"],
        "billing_cycle": cyc,
        "sac": sac,
        "gst_rate_pct": _m(gst_rate * Decimal("100")),
        "gst_rate_status": GST_RATE_STATUS,
        "taxable_value": _m(base),
        "gst_amount": _m(tax),
        "total_inr": _m(total),
        "card_data_stored": False,
        "claims": {"live_payment_released": False, "gst_invoice_issued": False, "gst_rate_verified": False},
    }


def check_entitlement(plan_id: str, feature: str, current_usage: int = 0) -> dict[str, Any]:
    pid = str(plan_id or "").strip().upper()
    if pid not in SAAS_PLANS:
        raise ValueError(f"Unknown plan_id: {plan_id!r}")
    feat = str(feature or "").strip().upper()
    if not feat:
        raise ValueError("feature is required")
    if isinstance(current_usage, bool) or not isinstance(current_usage, int) or current_usage < 0:
        raise ValueError("current_usage must be a non-negative integer")

    plan = SAAS_PLANS[pid]
    quota_map = {
        "RETURNS_QUOTA": plan["max_returns"],
        "CLIENTS_QUOTA": plan["max_clients"],
        "STAFF_QUOTA": plan["max_staff"],
    }
    if feat in quota_map:
        limit = int(quota_map[feat])
        allowed = current_usage < limit
        upgrade = _next_plan_for_quota(pid, feat, current_usage) if not allowed else None
        return {
            "plan_id": pid,
            "feature": feat,
            "allowed": allowed,
            "limit": limit,
            "current_usage": current_usage,
            "remaining": max(0, limit - current_usage),
            "upgrade_to": upgrade,
            "reason": "OK" if allowed else f"QUOTA_EXCEEDED ({current_usage}/{limit})",
        }

    allowed = feat in plan["features"]
    upgrade = _next_plan_for_feature(pid, feat) if not allowed else None
    return {
        "plan_id": pid,
        "feature": feat,
        "allowed": allowed,
        "limit": None,
        "current_usage": current_usage,
        "remaining": None,
        "upgrade_to": upgrade,
        "reason": "OK" if allowed else f"FEATURE_LOCKED_ON_{pid}",
    }


def _next_plan_for_feature(cur: str, feat: str) -> str | None:
    start = _PLAN_ORDER.index(cur) + 1
    for pid in _PLAN_ORDER[start:]:
        if feat in SAAS_PLANS[pid]["features"]:
            return pid
    return None


def _next_plan_for_quota(cur: str, feat: str, usage: int) -> str | None:
    field = {"RETURNS_QUOTA": "max_returns", "CLIENTS_QUOTA": "max_clients", "STAFF_QUOTA": "max_staff"}[feat]
    start = _PLAN_ORDER.index(cur) + 1
    for pid in _PLAN_ORDER[start:]:
        if int(SAAS_PLANS[pid][field]) > usage:
            return pid
    return None


def compute_proration_credit(from_plan: str, to_plan: str, days_remaining: int, total_days: int = 365) -> dict[str, Any]:
    fp = str(from_plan or "").strip().upper()
    tp = str(to_plan or "").strip().upper()
    if fp not in SAAS_PLANS or tp not in SAAS_PLANS:
        raise ValueError("Unknown from_plan or to_plan")
    if isinstance(days_remaining, bool) or not isinstance(days_remaining, int) or isinstance(total_days, bool) or not isinstance(total_days, int):
        raise ValueError("days_remaining and total_days must be integers")
    if total_days < 1 or days_remaining < 0 or days_remaining > total_days:
        raise ValueError("days_remaining must be in [0, total_days]")

    old_p = Decimal(SAAS_PLANS[fp]["annual_price_inr"])
    new_p = Decimal(SAAS_PLANS[tp]["annual_price_inr"])
    ratio = Decimal(days_remaining) / Decimal(total_days)
    unused_credit = (old_p * ratio).quantize(CENT, rounding=ROUND_HALF_UP)
    new_cost = (new_p * ratio).quantize(CENT, rounding=ROUND_HALF_UP)
    net_due = new_cost - unused_credit
    return {
        "from_plan": fp,
        "to_plan": tp,
        "days_remaining": days_remaining,
        "total_days": total_days,
        "unused_credit_inr": _m(unused_credit),
        "new_prorated_cost_inr": _m(new_cost),
        "net_payable_inr": _m(max(ZERO, net_due)),
        "account_credit_inr": _m(max(ZERO, -net_due)),
        "draft_only": True,
    }


def verify_webhook_event(secret: bytes, payload: bytes, signature_hex: str, seen_events: set[str]) -> dict[str, Any]:
    if not isinstance(secret, (bytes, bytearray)) or not secret or not isinstance(payload, (bytes, bytearray)) or not isinstance(signature_hex, str):
        return {"ok": False, "code": "INVALID_SIGNATURE"}
    sig_norm = signature_hex.strip().lower()
    if not sig_norm:
        return {"ok": False, "code": "INVALID_SIGNATURE"}
    expected = hmac.new(bytes(secret), bytes(payload), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig_norm):
        return {"ok": False, "code": "INVALID_SIGNATURE"}
    try:
        evt = json.loads(bytes(payload).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {"ok": False, "code": "INVALID_PAYLOAD"}
    if not isinstance(evt, dict):
        return {"ok": False, "code": "INVALID_PAYLOAD"}
    eid = evt.get("event_id")
    if not isinstance(eid, str) or not eid.strip():
        return {"ok": False, "code": "INVALID_PAYLOAD"}
    if eid in seen_events:
        return {"ok": True, "code": "DUPLICATE_IGNORED", "event_id": eid}
    seen_events.add(eid)
    return {"ok": True, "code": "VERIFIED", "event_id": eid, "event_type": str(evt.get("type") or "")}


def compute_saas_metrics(subscriptions: list[dict[str, Any]], *, data_source: str = "LIVE_LEDGER") -> dict[str, Any]:
    """Compute honest observed SaaS metrics (never invents customers, MRR, or projections)."""
    if data_source not in ("LIVE_LEDGER", "SYNTHETIC_DEMO"):
        raise ValueError("data_source must be LIVE_LEDGER or SYNTHETIC_DEMO")
    mrr = ZERO
    active = trial = churned = failed_payments = 0
    refunded_total = ZERO
    by_plan: dict[str, int] = {}

    for row in subscriptions:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").upper()
        pid = str(row.get("plan_id") or "FREE").upper()
        if pid not in SAAS_PLANS:
            continue
        if status == "ACTIVE":
            active += 1
            by_plan[pid] = by_plan.get(pid, 0) + 1
            cyc = str(row.get("billing_cycle") or "ANNUAL").upper()
            if cyc == "MONTHLY":
                mrr += Decimal(SAAS_PLANS[pid]["monthly_price_inr"])
            else:
                mrr += (Decimal(SAAS_PLANS[pid]["annual_price_inr"]) / Decimal("12")).quantize(CENT, rounding=ROUND_HALF_UP)
        elif status == "TRIAL":
            trial += 1
        elif status == "CHURNED":
            churned += 1
        if row.get("payment_failed") is True:
            failed_payments += 1
        ref_raw = row.get("refunded_inr")
        if ref_raw not in (None, "", "0", "0.00"):
            if not isinstance(ref_raw, (bool, float)):
                try:
                    ref_dec = Decimal(str(ref_raw).strip())
                    if ref_dec.is_finite() and ref_dec > ZERO:
                        refunded_total += ref_dec
                except (InvalidOperation, ValueError):
                    pass

    arr = (mrr * Decimal("12")).quantize(CENT, rounding=ROUND_HALF_UP)
    arpa = (mrr / Decimal(active)).quantize(CENT, rounding=ROUND_HALF_UP) if active > 0 else ZERO
    return {
        "data_source": data_source,
        "projected": False,
        "live_payments_enabled": LIVE_PAYMENTS_ENABLED,
        "active_accounts": active,
        "trial_accounts": trial,
        "churned_accounts": churned,
        "failed_payments": failed_payments,
        "mrr_inr": _m(mrr),
        "arr_inr": _m(arr),
        "arpa_monthly_inr": _m(arpa),
        "refunded_inr": _m(refunded_total),
        "plan_distribution": by_plan,
        "claims": {"audited_financials": False, "live_revenue_verified": False},
    }
