"""Top-level entry point for independent FY 2025-26 calculation (WP A04)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .common import PARAMS_PATH, dec, load_params
from .new_regime import compute_new_regime
from .old_regime import compute_old_regime


def params_sha256(path: Path = PARAMS_PATH) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_independent(doc: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run independent calculator over requested regime(s) ('NEW', 'OLD', or 'BOTH')."""
    p = load_params() if params is None else params
    req = str(doc.get("regime") or "BOTH").upper()
    by_regime: dict[str, dict[str, Any]] = {}
    if req in ("NEW", "BOTH"):
        by_regime["NEW"] = compute_new_regime(doc, p)
    if req in ("OLD", "BOTH"):
        by_regime["OLD"] = compute_old_regime(doc, p)

    cheaper: str | None = None
    if (
        "NEW" in by_regime
        and "OLD" in by_regime
        and by_regime["NEW"]["status"] == "MODELLED"
        and by_regime["OLD"]["status"] == "MODELLED"
    ):
        t_new = dec(by_regime["NEW"]["annual_tax_before_credits"])
        t_old = dec(by_regime["OLD"]["annual_tax_before_credits"])
        cheaper = "NEW" if t_new <= t_old else "OLD"

    return {
        "calculator": "taxdesk_independent_assurance_v1",
        "period": "FY2025-26",
        "params_sha256": params_sha256(),
        "requested_regime": req,
        "by_regime": by_regime,
        "cheaper_regime": cheaper,
        "claims": {
            "ca_approved": False,
            "filing_ready": False,
        },
    }
