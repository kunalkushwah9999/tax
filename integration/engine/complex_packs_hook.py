"""WP A16 complex-pack orchestrator hook wiring RESIDENCY, OSRC, AGRI, and FOREIGN.

Executes in strict dependency order without altering existing golden G01..G25 outputs:
  RESIDENCY -> OSRC -> AGRI -> FOREIGN
Status is always DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED or SCOPE_BLOCKED.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
RULEPACKS_DIR = REPO_ROOT / "rulepacks"
ALL_CLAIMS_FALSE = {
    "approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False,
    "independent_ca_approved": False, "measured_scale_claim": False, "official_utility_verified": False, "public_release_authorized": False,
}
_CACHE: dict[str, Any] = {}


def _load(pack_id: str) -> Any:
    if pack_id in _CACHE:
        return _CACHE[pack_id]
    name = f"taxdesk_cx_{pack_id.lower()}"
    if name in sys.modules:
        _CACHE[pack_id] = sys.modules[name]
        return _CACHE[pack_id]
    spec = importlib.util.spec_from_file_location(name, RULEPACKS_DIR / pack_id / "reference_model.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    _CACHE[pack_id] = mod
    return mod


def _blocked(pack_id: str, env: dict[str, Any], stages: dict[str, Any], warnings: list[Any]) -> dict[str, Any]:
    return {
        "draft_only": True,
        "status": "SCOPE_BLOCKED",
        "blocked_pack": pack_id,
        "blocking_reasons": list(env.get("errors") or [{"code": "SCOPE_BLOCKED", "message": pack_id}]),
        "stages": stages,
        "warnings": warnings,
        "claims": dict(ALL_CLAIMS_FALSE),
    }


def run_complex_packs(return_input: dict[str, Any], ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    c = ctx or {}
    stages: dict[str, Any] = {}
    warnings: list[Any] = []
    ri_eff = dict(return_input)
    tp = dict(ri_eff.get("taxpayer") or {})
    tp.setdefault("residency", "ROR")
    ri_eff["taxpayer"] = tp

    if c.get("residency_facts") is not None:
        r_res = _load("RESIDENCY_FY2526").from_return_input(ri_eff, c["residency_facts"])
        stages["RESIDENCY_FY2526"] = r_res
        warnings.extend(r_res.get("warnings") or [])
        if r_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked("RESIDENCY_FY2526", r_res, stages, warnings)
        tp["residency"] = r_res["results"]["residency"]
        ri_eff["taxpayer"] = tp

    if c.get("osrc_ext") is not None:
        o_res = _load("OSRC_FY2526").from_return_input(ri_eff, c["osrc_ext"])
        stages["OSRC_FY2526"] = o_res
        warnings.extend(o_res.get("warnings") or [])
        if o_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked("OSRC_FY2526", o_res, stages, warnings)

    if c.get("agri_non_agri_income") is not None:
        a_res = _load("AGRI_FY2526").from_return_input(ri_eff, str(c["agri_non_agri_income"]))
        stages["AGRI_FY2526"] = a_res
        warnings.extend(a_res.get("warnings") or [])
        if a_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked("AGRI_FY2526", a_res, stages, warnings)

    if c.get("foreign_ctx") is not None:
        f_res = _load("FOREIGN_FY2526").from_return_input(ri_eff, c["foreign_ctx"])
        stages["FOREIGN_FY2526"] = f_res
        warnings.extend(f_res.get("warnings") or [])
        if f_res.get("status") != "CALCULATED_UNAPPROVED":
            return _blocked("FOREIGN_FY2526", f_res, stages, warnings)

    return {
        "draft_only": True,
        "status": "CALCULATED_UNAPPROVED",
        "resolved_residency": tp["residency"],
        "stages": stages,
        "warnings": warnings,
        "claims": dict(ALL_CLAIMS_FALSE),
    }
