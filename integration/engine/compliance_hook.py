"""WP A11 terminal post-LIABILITY compliance hook (234A/B/C/F, 140A, 244A).

Pure Python stdlib, Decimal only. Preserves H8 belated-filer savings guard.
Status is always DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED or SCOPE_BLOCKED.
"""
from __future__ import annotations

from datetime import date
import importlib.util
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
COMPLIANCE_PATH = REPO_ROOT / "rulepacks" / "COMPLIANCE_FY2526" / "reference_model.py"

ALL_CLAIMS_FALSE = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "public_release_authorized": False,
}


def _load_pack() -> Any:
    name = "taxdesk_eng_compliance_fy2526"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, COMPLIANCE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _is_belated(filing_date: str | None, due_date: str | None) -> bool:
    if not filing_date or not due_date:
        return False
    try:
        return date.fromisoformat(filing_date) > date.fromisoformat(due_date)
    except ValueError:
        return False


def run_compliance_stage(
    return_input: dict[str, Any],
    tax_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run COMPLIANCE_FY2526 post-LIABILITY; fail closed when tax_summary missing."""
    mod = _load_pack()
    adapted = mod.from_return_input(return_input, tax_summary)
    if adapted.get("missing_tax_details") is True:
        return {
            "draft_only": True,
            "stage": "COMPLIANCE_TERMINAL",
            "status": "SCOPE_BLOCKED",
            "blocking_reasons": [{"code": "MISSING_TAX_SUMMARY", "message": "Assessed tax summary required before running 234A/B/C/F compliance."}],
            "suppress_regime_savings_hint": _is_belated(adapted.get("filing_date"), adapted.get("due_date")),
            "compliance_234": None,
            "claims": dict(ALL_CLAIMS_FALSE),
        }
    if str(adapted.get("regime") or "").upper() == "BOTH":
        adapted["regime"] = "NEW"
    if isinstance(tax_summary, dict):
        for opt_key in ("is_presumptive_44ad_or_44ada", "capital_gains_events", "refund_issue_date", "other_payments", "self_assessment_payments"):
            if opt_key in tax_summary and opt_key not in adapted:
                adapted[opt_key] = tax_summary[opt_key]
    pack_out = mod.run(adapted)
    belated = _is_belated(adapted.get("filing_date"), adapted.get("due_date"))
    if pack_out.get("status") != "CALCULATED_UNAPPROVED":
        return {
            "draft_only": True,
            "stage": "COMPLIANCE_TERMINAL",
            "status": "SCOPE_BLOCKED",
            "blocking_reasons": list(pack_out.get("errors") or pack_out.get("blocking_reasons") or []),
            "suppress_regime_savings_hint": belated,
            "compliance_234": None,
            "claims": dict(ALL_CLAIMS_FALSE),
        }
    r = pack_out["results"]
    return {
        "draft_only": True,
        "stage": "COMPLIANCE_TERMINAL",
        "status": "CALCULATED_UNAPPROVED",
        "belated_return": belated,
        # H8: belated filers must never see "old regime saves you Rs X"
        "suppress_regime_savings_hint": belated,
        "compliance_234": {
            "interest_234a": r.get("interest_234a", "0.00"),
            "interest_234b": r.get("interest_234b", "0.00"),
            "interest_234c": r.get("interest_234c", "0.00"),
            "fee_234f": r.get("fee_234f", "0.00"),
            "interest_244a": r.get("interest_244a", "0.00"),
            "total_interest_and_fee": r.get("total_interest_and_fee", "0.00"),
            "total_payable_with_compliance": r.get("total_payable_with_compliance", "0.00"),
            "net_refund_with_interest": r.get("net_refund_with_interest", "0.00"),
            "months_234a": r.get("months_234a", 0),
            "months_234b": r.get("months_234b", 0),
            "months_244a": r.get("months_244a", 0),
        },
        "warnings": list(pack_out.get("warnings") or []),
        "claims": dict(ALL_CLAIMS_FALSE),
    }
