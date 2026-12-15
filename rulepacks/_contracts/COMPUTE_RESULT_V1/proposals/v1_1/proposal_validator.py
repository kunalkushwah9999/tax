"""Additive COMPUTE_RESULT v1.1 proposal validator (backward-compatible with COMPUTE_RESULT_V1 1.0)."""
from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation
import importlib.util
from pathlib import Path
import re
from typing import Any

PROPOSAL_DIR = Path(__file__).resolve().parent
CONTRACT_DIR = PROPOSAL_DIR.parent.parent
CORE_MODEL_PATH = CONTRACT_DIR / "reference_model.py"

RE_MONEY = re.compile(r"^(?:0|[1-9][0-9]*)\.[0-9]{2}$")
RE_RATE = re.compile(r"^(?:0|1)\.[0-9]{2,4}$")


def _core_mod() -> Any:
    name = "cr_core_for_v1_1_proposal"
    spec = importlib.util.spec_from_file_location(name, CORE_MODEL_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _err(errors: list[dict[str, str]], code: str, path: str, msg: str) -> None:
    errors.append({"code": code, "path": path, "message": msg})


def _check_money(val: Any, path: str, errors: list[dict[str, str]]) -> None:
    if isinstance(val, (float, bool, int)) or not isinstance(val, str) or not RE_MONEY.fullmatch(val):
        _err(errors, "BAD_MONEY", path, f"Invalid 2-decimal money string {val!r}")
        return
    try:
        Decimal(val)
    except InvalidOperation:
        _err(errors, "BAD_MONEY", path, "Invalid Decimal")


def validate_v1_1(doc: Any) -> tuple[bool, list[dict[str, str]], dict[str, Any]]:
    """Validate COMPUTE_RESULT 1.0 or additive 1.1 document without breaking existing fixtures."""
    core = _core_mod()
    if not isinstance(doc, dict):
        return core.validate(doc)

    ver = doc.get("compute_result_version")
    if ver not in ("1.0", "1.1"):
        return core.validate(doc)

    clean = copy.deepcopy(doc)
    clean["compute_result_version"] = "1.0"
    extras: dict[str, Any] = {}

    for top_k in ("form_selection", "side_checks"):
        if top_k in clean:
            extras[top_k] = clean.pop(top_k)

    if isinstance(clean.get("by_regime"), dict):
        for reg in ("NEW", "OLD"):
            rb = clean["by_regime"].get(reg)
            if isinstance(rb, dict):
                for rk in ("surcharge_detail", "compliance_234"):
                    if rk in rb:
                        extras[f"by_regime.{reg}.{rk}"] = rb.pop(rk)

    ok, errors, summary = core.validate(clean)
    errs = list(errors)
    if ver == "1.0" and extras:
        fk = sorted(extras)[0]
        _err(errs, "UNKNOWN_FIELD", f"$.{fk}", "Additive v1.1 fields require compute_result_version='1.1'")
        return False, errs, {}

    for path_k, val in extras.items():
        if path_k == "form_selection":
            if not isinstance(val, dict):
                _err(errs, "BAD_TYPE", "$.form_selection", "Expected object")
                continue
            unk = sorted(set(val) - {"recommended_form", "disqualifiers", "draft_only"})
            if unk:
                _err(errs, "UNKNOWN_FIELD", f"$.form_selection.{unk[0]}", "Unknown field")
                continue
            if val.get("recommended_form") not in ("ITR-1", "ITR-2", "ITR-3", "ITR-4", "NEEDS_CA"):
                _err(errs, "BAD_ENUM", "$.form_selection.recommended_form", "Invalid ITR form")
            if not isinstance(val.get("disqualifiers"), list):
                _err(errs, "BAD_TYPE", "$.form_selection.disqualifiers", "Expected array")
            if val.get("draft_only") is not True:
                _err(errs, "BAD_FLAG", "$.form_selection.draft_only", "draft_only must remain true")
        elif path_k == "side_checks":
            if not isinstance(val, dict):
                _err(errs, "BAD_TYPE", "$.side_checks", "Expected object")
                continue
            unk = sorted(set(val) - {"docchk", "checklist", "recon_ais", "notice_triage"})
            if unk:
                _err(errs, "UNKNOWN_FIELD", f"$.side_checks.{unk[0]}", "Unknown side check")
        elif path_k.endswith(".surcharge_detail"):
            if not isinstance(val, dict) or set(val) - {"slab_rate", "cap_111a_112_applied", "marginal_relief_surcharge"}:
                _err(errs, "BAD_SURCHARGE_DETAIL", f"$.{path_k}", "Invalid surcharge_detail object")
                continue
            if "slab_rate" in val and (not isinstance(val["slab_rate"], str) or not RE_RATE.fullmatch(val["slab_rate"])):
                _err(errs, "BAD_RATE", f"$.{path_k}.slab_rate", "Invalid rate")
            if "cap_111a_112_applied" in val and not isinstance(val["cap_111a_112_applied"], bool):
                _err(errs, "BAD_BOOL", f"$.{path_k}.cap_111a_112_applied", "Expected boolean")
            if "marginal_relief_surcharge" in val:
                _check_money(val["marginal_relief_surcharge"], f"$.{path_k}.marginal_relief_surcharge", errs)
        elif path_k.endswith(".compliance_234"):
            if not isinstance(val, dict) or set(val) - {"interest_234a", "interest_234b", "interest_234c", "fee_234f", "refund_interest_244a"}:
                _err(errs, "BAD_COMPLIANCE_234", f"$.{path_k}", "Invalid compliance_234 object")
                continue
            for ck, cv in val.items():
                _check_money(cv, f"$.{path_k}.{ck}", errs)

    return len(errs) == 0, errs, summary
