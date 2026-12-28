"""WP A13 WHATIF_FY2526 engine hook with strict H8 belated-filer savings guard.

Pure stdlib, Decimal only. Status is always DRAFT_UNAPPROVED /
CALCULATED_UNAPPROVED or SCOPE_BLOCKED.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from typing import Any, Callable

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
WHATIF_PATH = REPO_ROOT / "rulepacks" / "WHATIF_FY2526" / "reference_model.py"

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
    name = "taxdesk_eng_whatif_fy2526"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, WHATIF_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_whatif(
    payload: dict[str, Any],
    *,
    compute_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run WHATIF_FY2526 counterfactual deltas while enforcing H8 belated guard."""
    mod = _load_pack()
    res = mod.run(payload, compute_fn=compute_fn) if compute_fn is not None else mod.run(payload)
    timeliness = str(payload.get("filing_timeliness") or "UNKNOWN").upper()
    restricted = timeliness in ("BELATED", "UNKNOWN", "REVISED")
    out = dict(res)
    out["draft_only"] = True
    out["suppress_regime_savings_hint"] = restricted
    if restricted and isinstance(out.get("results"), dict):
        # H8 defense-in-depth: never expose regime switch recommendation for belated/unknown/revised
        r_copy = dict(out["results"])
        r_copy["recommended_regime"] = None
        r_copy["regime_switch_suppressed"] = True
        out["results"] = r_copy
    out["claims"] = dict(ALL_CLAIMS_FALSE)
    return out
