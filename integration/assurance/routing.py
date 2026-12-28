"""WP A05 assurance routing envelope (ASSURANCE_RESULT_V1, stdlib only, no rulepack imports)."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import json
from typing import Any

from .calc.common import ZERO, fmt_money
from .calc.runner import compute_independent

DISCLAIMER_TEXT = "machine-checked by an independent calculator; not reviewed by a CA; draft"
VALID_ROUTES = ("AUTO_CLEARED", "NEEDS_INFO", "EXPERT_REVIEW", "CA_REQUIRED_BY_LAW")
ROUTE_PRECEDENCE = {
    "AUTO_CLEARED": 0,
    "NEEDS_INFO": 1,
    "EXPERT_REVIEW": 2,
    "CA_REQUIRED_BY_LAW": 3,
}
ALLOWED_WARNING_CODES: frozenset[str] = frozenset()


def _canon_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _reason(code: str, severity: str, message: str, rule_id: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "message": message, "rule_id": rule_id}


def route_assurance(
    return_input: dict[str, Any],
    engine_result: dict[str, Any],
    *,
    engine_bundle_sha256: str,
    independent_result: dict[str, Any] | None = None,
    statutory_ca_triggers: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Classify a computed case into AUTO_CLEARED / NEEDS_INFO / EXPERT_REVIEW / CA_REQUIRED_BY_LAW.

    Precedence: CA_REQUIRED_BY_LAW > EXPERT_REVIEW > NEEDS_INFO > AUTO_CLEARED.
    """
    indep = compute_independent(return_input) if independent_result is None else independent_result
    reasons: list[dict[str, str]] = []
    highest = "AUTO_CLEARED"

    def bump(route: str, code: str, severity: str, message: str, rule_id: str) -> None:
        nonlocal highest
        reasons.append(_reason(code, severity, message, rule_id))
        if ROUTE_PRECEDENCE[route] > ROUTE_PRECEDENCE[highest]:
            highest = route

    # 1. Explicit statutory triggers only (supplied by pack specs; never invented here).
    for trig in (statutory_ca_triggers or []):
        bump(
            "CA_REQUIRED_BY_LAW",
            str(trig.get("code") or "STATUTORY_CA_REQUIRED"),
            "ERROR",
            str(trig.get("message") or "Statutory review required"),
            str(trig.get("rule_id") or "STATUTORY"),
        )

    # 2. Missing facts / completeness -> NEEDS_INFO (or EXPERT_REVIEW if overridden above).
    comp = return_input.get("completeness") or {}
    if comp.get("income_completeness") != "CONFIRMED":
        bump("NEEDS_INFO", "INCOME_INCOMPLETE", "WARNING", "Income completeness is not confirmed", "COMPLETENESS")
    req_regime = str(return_input.get("regime") or "BOTH").upper()
    if req_regime in ("OLD", "BOTH") and not bool(comp.get("deduction_inventory_complete")):
        bump("NEEDS_INFO", "DEDUCTION_INVENTORY_INCOMPLETE", "WARNING", "Deduction inventory is incomplete", "COMPLETENESS")
    fs = return_input.get("fact_status") or {}
    for blk in ("salary", "interest", "house_property", "other_sources", "deductions"):
        if fs.get(blk) == "UNKNOWN":
            bump("NEEDS_INFO", f"FACT_UNKNOWN_{blk.upper()}", "WARNING", f"Required fact block {blk} is UNKNOWN", "FACT_STATUS")

    # 3. Residency, screening flags, engine status & warnings.
    tp = return_input.get("taxpayer") or {}
    if tp.get("residency") != "ROR":
        bump("EXPERT_REVIEW", "NON_ROR_RESIDENCY", "WARNING", "Residency other than ROR requires review", "SCOPE_RESIDENCY")

    scr = return_input.get("screening") or {}
    for flag, val in sorted(scr.items()):
        if val and flag not in ("house_property_income", "family_pension", "salary_exemptions_or_professional_tax", "employer_nps_deduction"):
            bump("EXPERT_REVIEW", f"SCREENING_{flag.upper()}", "WARNING", f"Screening flag {flag} is active", "SCREENING")

    eng_status = str(engine_result.get("status") or "")
    if eng_status != "CALCULATED_UNAPPROVED":
        bump("EXPERT_REVIEW", "ENGINE_NOT_CALCULATED", "WARNING", f"Engine status is {eng_status}", "ENGINE_STATUS")

    for w in (engine_result.get("warnings") or []):
        if isinstance(w, dict):
            sev = str(w.get("severity") or "").upper()
            wcode = str(w.get("code") or "WARNING")
            if sev in ("WARNING", "ERROR", "CRITICAL") and wcode not in ALLOWED_WARNING_CODES:
                bump("EXPERT_REVIEW", f"ENGINE_WARN_{wcode}", "WARNING", str(w.get("message") or wcode), wcode)

    # Order-dependent alternative check if present in engine_result
    if engine_result.get("order_dependent_diff"):
        bump("EXPERT_REVIEW", "ORDER_DEPENDENT_DIFF", "WARNING", "Alternative statutory ordering produced a different figure", "ORDERING")

    # 4. Compare every requested regime to the rupee.
    regs = ["NEW", "OLD"] if req_regime == "BOTH" else [req_regime]
    coverage = {"NEW": "NOT_REQUESTED", "OLD": "NOT_REQUESTED"}
    comparisons: list[dict[str, Any]] = []
    eng_by = engine_result.get("by_regime") or {}
    ind_by = indep.get("by_regime") or {}

    for rg in regs:
        a = ind_by.get(rg) or {"status": "NOT_MODELLED", "reasons": ["MISSING"]}
        coverage[rg] = "MODELLED" if a.get("status") == "MODELLED" else "NOT_MODELLED"
        e = eng_by.get(rg)
        e_tax = str(e["total_tax"]) if (isinstance(e, dict) and e.get("total_tax") is not None) else None
        a_tax = str(a["annual_tax_before_credits"]) if a.get("status") == "MODELLED" else None
        if a.get("status") != "MODELLED":
            missing_prefixes = ("INCOME_INCOMPLETE", "FACT_UNKNOWN_", "DEDUCTION_", "SALARY_AMOUNT_UNKNOWN", "INTEREST_", "OTHER_SOURCES_INTEREST_UNKNOWN")
            for rc in (a.get("reasons") or []):
                if rc.startswith(missing_prefixes):
                    bump("NEEDS_INFO", f"ASR_MISSING_INFO_{rg}_{rc}", "WARNING", f"Missing taxpayer fact ({rg}: {rc})", "ASSURANCE_COMPLETENESS")
                else:
                    bump("EXPERT_REVIEW", f"ASR_NOT_MODELLED_{rg}_{rc}", "WARNING", f"Independent calculator not modelled ({rg}: {rc})", "ASSURANCE_SCOPE")
            comparisons.append({"regime": rg, "engine_total_tax": e_tax, "assurance_total_tax": None, "diff": None, "status": "NOT_MODELLED"})
        elif e_tax is None or eng_status != "CALCULATED_UNAPPROVED":
            bump("EXPERT_REVIEW", f"ENGINE_MISSING_TAX_{rg}", "WARNING", f"Engine did not produce total_tax for {rg}", "ENGINE_RESULT")
            comparisons.append({"regime": rg, "engine_total_tax": e_tax, "assurance_total_tax": a_tax, "diff": None, "status": "ENGINE_NOT_CALCULATED"})
        else:
            diff_dec = Decimal(a_tax) - Decimal(e_tax)
            if diff_dec == ZERO:
                comparisons.append({"regime": rg, "engine_total_tax": e_tax, "assurance_total_tax": a_tax, "diff": "0.00", "status": "MATCH"})
            else:
                bump("EXPERT_REVIEW", f"TAX_MISMATCH_{rg}", "ERROR", f"Independent tax {a_tax} differs from engine {e_tax} ({rg})", "DUAL_ENGINE_MATCH")
                comparisons.append({"regime": rg, "engine_total_tax": e_tax, "assurance_total_tax": a_tax, "diff": fmt_money(diff_dec), "status": "MISMATCH"})

    # H8: Belated filers receive no regime-savings recommendation.
    filing = return_input.get("filing") or {}
    cheaper_safe: str | None = None
    if highest == "AUTO_CLEARED" and filing.get("return_type") != "BELATED" and req_regime == "BOTH":
        t_new = Decimal(ind_by["NEW"]["annual_tax_before_credits"])
        t_old = Decimal(ind_by["OLD"]["annual_tax_before_credits"])
        cheaper_safe = "TIE" if t_new == t_old else ("NEW" if t_new < t_old else "OLD")

    return {
        "assurance_version": "1.0",
        "route": highest,
        "reasons": reasons,
        "calculator_coverage": coverage,
        "comparisons": comparisons,
        "cheaper_regime_safe": cheaper_safe,
        "input_sha256": _canon_sha256(return_input),
        "engine_bundle_sha256": str(engine_bundle_sha256),
        "assurance_params_sha256": str(indep["params_sha256"]),
        "disclaimer": DISCLAIMER_TEXT,
        "claims": {
            "ca_approved": False,
            "filing_ready": False,
            "externally_verified": False,
        },
    }
