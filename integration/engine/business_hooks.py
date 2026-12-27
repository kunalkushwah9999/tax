"""WP A10 presumptive (PRES_FY2526) and trader (TRADER_FY2526) orchestrator hook.

Pure Python stdlib, Decimal only. Status is always DRAFT_UNAPPROVED /
CALCULATED_UNAPPROVED or SCOPE_BLOCKED. Tax-audit s.44AB triggers feed
ca_required_by_law_reasons for WP A05 assurance routing.
"""
from __future__ import annotations

from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
RULEPACKS_DIR = REPO_ROOT / "rulepacks"

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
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
_MOD_CACHE: dict[str, Any] = {}


def _load_pack(pack_id: str) -> Any:
    cached = _MOD_CACHE.get(pack_id)
    if cached is not None:
        return cached
    mod_name = f"taxdesk_biz_hook_{pack_id.lower()}"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        _MOD_CACHE[pack_id] = existing
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, RULEPACKS_DIR / pack_id / "reference_model.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    _MOD_CACHE[pack_id] = mod
    return mod


def _d(val: Any) -> Decimal:
    return Decimal(str(val or "0.00"))


def _fmt(val: Decimal) -> str:
    return f"{val.quantize(CENT):.2f}"


def _extract_errors(env: dict[str, Any], pack_id: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for err in env.get("errors") or env.get("blocking_reasons") or []:
        if isinstance(err, dict):
            out.append({"pack": pack_id, "code": str(err.get("code") or "SCOPE_BLOCKED"), "message": str(err.get("message") or "")})
        else:
            out.append({"pack": pack_id, "code": str(err), "message": ""})
    return out or [{"pack": pack_id, "code": "SCOPE_BLOCKED", "message": f"{pack_id} blocked"}]


def _blocked(reasons: list[dict[str, str]], stages: dict[str, Any], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "draft_only": True,
        "status": "SCOPE_BLOCKED",
        "pack_family": "BUSINESS_PRES_TRADER_FY2526",
        "blocking_reasons": reasons,
        "stages": stages,
        "warnings": warnings,
        "business_net": "0.00",
        "speculative_net": "0.00",
        "flags": [],
        "itr_form_hints": [],
        "ca_required_by_law_reasons": [],
        "order_dependent": False,
        "claims": dict(ALL_CLAIMS_FALSE),
    }


def run_business_hooks(
    return_input: dict[str, Any],
    *,
    pres_context: dict[str, Any] | None = None,
    trader_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run PRES_FY2526 and/or TRADER_FY2526 via from_return_input; fail closed if missing."""
    screening = return_input.get("screening") or {}
    if screening.get("business_income") is True and pres_context is None and trader_context is None:
        return _blocked(
            [{"pack": "BUSINESS_PRES_TRADER_FY2526", "code": "BUSINESS_DETAILS_MISSING", "message": "screening.business_income is true without presumptive or trader context."}],
            {},
            [],
        )

    stages: dict[str, Any] = {}
    warnings: list[dict[str, Any]] = []
    biz_net = ZERO
    spec_net = ZERO
    flags: list[str] = []
    hints: list[str] = []
    ca_reasons: list[str] = []
    order_dep = False

    if pres_context is not None:
        pres_mod = _load_pack("PRES_FY2526")
        p_res = pres_mod.from_return_input(return_input, pres_context)
        stages["PRES_FY2526"] = p_res
        for w in p_res.get("warnings") or []:
            warnings.append({"pack": "PRES_FY2526", **(w if isinstance(w, dict) else {"code": str(w), "message": ""})})
        if p_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_errors(p_res, "PRES_FY2526"), stages, warnings)
        r = p_res["results"]
        biz_net += _d(r.get("business_net"))
        spec_net += _d(r.get("speculative_net"))
        if r.get("ici_business_flag"):
            flags.append(str(r["ici_business_flag"]))
        if r.get("itr_form_hint"):
            hints.append(str(r["itr_form_hint"]))
        if r.get("order_dependent"):
            order_dep = True

    if trader_context is not None:
        tr_mod = _load_pack("TRADER_FY2526")
        t_res = tr_mod.from_return_input(return_input, trader_context)
        stages["TRADER_FY2526"] = t_res
        for w in t_res.get("warnings") or []:
            warnings.append({"pack": "TRADER_FY2526", **(w if isinstance(w, dict) else {"code": str(w), "message": ""})})
        if t_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked(_extract_errors(t_res, "TRADER_FY2526"), stages, warnings)
        r = t_res["results"]
        biz_net += _d(r.get("business_net"))
        spec_net += _d(r.get("speculative_net"))
        if r.get("itr_form_hint"):
            hints.append(str(r["itr_form_hint"]))
        if r.get("tax_audit_44ab_required") is True:
            ca_reasons.append("TAX_AUDIT_44AB_REQUIRED")
        if r.get("order_dependent"):
            order_dep = True

    return {
        "draft_only": True,
        "status": "CALCULATED_UNAPPROVED",
        "pack_family": "BUSINESS_PRES_TRADER_FY2526",
        "stages": stages,
        "warnings": warnings,
        "business_net": _fmt(biz_net),
        "speculative_net": _fmt(spec_net),
        "flags": sorted(set(flags)),
        "itr_form_hints": sorted(set(hints)),
        "ca_required_by_law_reasons": sorted(set(ca_reasons)),
        "order_dependent": order_dep,
        "claims": dict(ALL_CLAIMS_FALSE),
    }
