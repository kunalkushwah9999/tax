"""Additive ICI 0.1.1 -> v1.1 (0.1.2) contract extension proposal validator."""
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
RE_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

CG_EXT = ("pre_post_cutoff_20240723", "bf_loss_schedule", "exemptions_54_series", "esop_deferral_s192_1C")
BP_EXT = ("opt_out_10iea", "speculative_bf_loss", "audit_required_44ab")
SAL_EXT = ("perquisites_17_2_total",)


def _core_mod() -> Any:
    name = "ici11_core_for_v1_1_proposal"
    spec = importlib.util.spec_from_file_location(name, CORE_MODEL_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _err(findings: list[dict[str, Any]], code: str, path: str, message: str) -> None:
    findings.append({"severity": "ERROR", "code": code, "path": path, "message": message})


def _check_money(val: Any, path: str, errors: list[dict[str, str]]) -> None:
    if isinstance(val, (float, bool, int)) or not isinstance(val, str) or not RE_MONEY.fullmatch(val):
        _err(errors, "BAD_MONEY", path, f"Invalid 2-decimal money string {val!r}")
        return
    try:
        Decimal(val)
    except InvalidOperation:
        _err(errors, "BAD_MONEY", path, "Invalid Decimal")


def _extract_regime_ext(reg_body: Any, prefix: str, out: dict[str, Any]) -> None:
    if not isinstance(reg_body, dict) or not isinstance(reg_body.get("heads"), dict):
        return
    heads = reg_body["heads"]
    for head_key, allowed in (("capital_gains", CG_EXT), ("business_profession", BP_EXT), ("salary", SAL_EXT)):
        h = heads.get(head_key)
        if not isinstance(h, dict):
            continue
        for k in allowed:
            if k in h:
                out[f"{prefix}.heads.{head_key}.{k}"] = h.pop(k)


def validate_v1_1(doc: Any) -> tuple[bool, list[dict[str, str]], list[dict[str, str]]]:
    """Validate ICI 0.1.1 or additive 0.1.2 payload backwards-compatibly returning (ok, errors, warnings)."""
    core = _core_mod()
    if not isinstance(doc, dict):
        return core.validate(doc)

    ver = doc.get("ici_version")
    if ver not in ("0.1.1", "0.1.2"):
        return core.validate(doc)

    clean = copy.deepcopy(doc)
    clean["ici_version"] = "0.1.1"
    extras: dict[str, Any] = {}
    if "compliance_context" in clean:
        extras["compliance_context"] = clean.pop("compliance_context")
    if "by_regime" in clean and isinstance(clean["by_regime"], dict):
        for reg in ("NEW", "OLD"):
            if reg in clean["by_regime"]:
                _extract_regime_ext(clean["by_regime"][reg], f"by_regime.{reg}", extras)
    else:
        _extract_regime_ext(clean, "$", extras)

    _ok, base_findings, summary_out = core.validate(clean)
    errors = list(base_findings)
    if ver == "0.1.1" and extras:
        fk = sorted(extras)[0]
        _err(errors, "UNKNOWN_FIELD", fk, "Additive v1.1 fields require ici_version='0.1.2'")
        return False, errors, summary_out

    for fpath, val in extras.items():
        if fpath == "compliance_context":
            if not isinstance(val, dict):
                _err(errors, "BAD_TYPE", fpath, "Expected object")
                continue
            unk = sorted(set(val) - {"installment_quarters", "filing_date", "due_date"})
            if unk:
                _err(errors, "UNKNOWN_FIELD", f"{fpath}.{unk[0]}", "Unknown compliance_context key")
                continue
            for df in ("filing_date", "due_date"):
                if df in val and (not isinstance(val[df], str) or not RE_DATE.fullmatch(val[df])):
                    _err(errors, "BAD_DATE", f"{fpath}.{df}", "Expected YYYY-MM-DD")
            if "installment_quarters" in val:
                iq = val["installment_quarters"]
                if not isinstance(iq, dict) or set(iq) - {"q1", "q2", "q3", "q4"}:
                    _err(errors, "BAD_QUARTERS", f"{fpath}.installment_quarters", "Expected object of q1..q4")
                else:
                    for qk, qv in iq.items():
                        _check_money(qv, f"{fpath}.installment_quarters.{qk}", errors)
        elif fpath.endswith(".pre_post_cutoff_20240723"):
            if not isinstance(val, dict) or set(val) - {"pre", "post"}:
                _err(errors, "BAD_CG_CUTOFF", fpath, "Expected object with pre/post")
            else:
                for ck, cv in val.items():
                    _check_money(cv, f"{fpath}.{ck}", errors)
        elif fpath.endswith((".bf_loss_schedule", ".exemptions_54_series")):
            if not isinstance(val, list) or len(val) > 50:
                _err(errors, "BAD_TYPE", fpath, "Expected list <= 50")
            else:
                for idx, item in enumerate(val):
                    if not isinstance(item, dict) or "amount" not in item:
                        _err(errors, "BAD_ITEM", f"{fpath}[{idx}]", "Expected object with amount")
                    else:
                        _check_money(item["amount"], f"{fpath}[{idx}].amount", errors)
        elif fpath.endswith((".opt_out_10iea", ".audit_required_44ab")):
            if not isinstance(val, bool):
                _err(errors, "BAD_BOOL", fpath, "Expected boolean")
        else:
            _check_money(val, fpath, errors)

    has_error = any(f.get("severity", "ERROR") == "ERROR" for f in errors)
    return not has_error, errors, summary_out
