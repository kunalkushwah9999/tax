"""WP A08 post-assembly advisory ITR form selection hook (never alters tax figures)."""
from __future__ import annotations

from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
ITR_PACK_PATH = REPO_ROOT / "rulepacks" / "ITRFORM_SELECT_FY2526" / "reference_model.py"
LIMIT_50L = Decimal("5000000.00")


def _load_itr_pack() -> Any:
    name = "taxdesk_eng_itrform_select"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, ITR_PACK_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _max_total_income(engine_result: dict[str, Any]) -> Decimal | None:
    by_reg = engine_result.get("by_regime") or {}
    vals: list[Decimal] = []
    for _rg, rec in by_reg.items():
        if isinstance(rec, dict):
            raw = rec.get("total_income_rounded") or rec.get("total_income_before_rounding")
            if raw is not None:
                vals.append(Decimal(str(raw)))
    return max(vals) if vals else None


def suggest_itr_form(
    return_input: dict[str, Any],
    engine_result: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return draft-only ITR form advisory without altering any tax figure."""
    ctx = dict(context or {})
    if "total_income" not in ctx:
        ti = _max_total_income(engine_result)
        if ti is not None:
            ctx["total_income"] = f"{ti:.2f}"
    # Conservatively reject ITR-1 above Rs 50,00,000.00 even when invoked directly
    raw_ti = Decimal(str(ctx["total_income"])) if "total_income" in ctx else None
    ri_eff = dict(return_input)
    if str(ri_eff.get("regime") or "").upper() == "BOTH":
        ri_eff["regime"] = "NEW"
    mod = _load_itr_pack()
    pack_out = mod.from_return_input(ri_eff, ctx)
    results = pack_out.get("results") or {}
    suggested = results.get("recommended_form")
    excl = results.get("excluded_forms") or {}
    disqualifiers = list(excl.get("ITR-1") or [])
    if raw_ti is not None and raw_ti > LIMIT_50L and suggested == "ITR-1":
        suggested = "ITR-2"
        disqualifiers.append("TOTAL_INCOME_ABOVE_50L")
    return {
        "draft_only": True,
        "label": "suggested form (draft)",
        "pack_status": pack_out.get("status"),
        "suggested_form": suggested,
        "disqualifiers": disqualifiers,
        "eligible_forms": list(results.get("eligible_forms") or []),
        "order_dependent": bool(results.get("order_dependent", False)),
        "alternative_recommended_form": results.get("alternative_recommended_form"),
        "warnings": list(pack_out.get("warnings") or []),
        "claims": {"ca_approved": False, "filing_ready": False},
    }
