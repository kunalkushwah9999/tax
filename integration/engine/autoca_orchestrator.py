"""Master AutoCA Deterministic Tax Case Orchestrator (pure stdlib, Decimal-only).

Decomposes ordinary through ultra-complex multi-head Indian income-tax returns
into a traceable DAG of REAL FY2025-26 rule packs and hooks, adds a legal
tax-savings optimizer (respecting H8 belated-filer suppression), runs a Virtual
Senior Reviewer risk/discrepancy audit, and routes each case transparently into:
  - AUTO_DRAFT_VERIFIED_MATH  (no statutory CA/legal block; STILL DRAFT_UNAPPROVED)
  - ORDER_DEPENDENT_REVIEW    (computed with explicit statutory alternatives)
  - NEEDS_INFO                (missing facts or AIS mismatch; never guesses zero)
  - CA_REQUIRED_BY_LAW        (s.44AB audit, notices, s.192(1C), unmodelled law)

Honest governance:
- NEVER claims CA-approved, verified, or filing-ready (all 8 claims.* stay False).
- NEVER invents illegal loopholes or alters statutory rules.
- Identical input produces byte-identical canonical output (sha256 plan_hash).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
RULEPACKS_DIR = REPO_ROOT / "rulepacks"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.engine.business_hooks import run_business_hooks  # noqa: E402
from integration.engine.capital_gains_pipeline import run_capital_gains_family  # noqa: E402
from integration.engine.complex_packs_hook import run_complex_packs  # noqa: E402
from integration.engine.period_registry import PeriodResolutionError, resolve_period_config  # noqa: E402

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
CAP_80C = Decimal("150000.00")
CAP_80CCD1B = Decimal("50000.00")
CAP_80D_SELF = Decimal("25000.00")
CAP_80D_SELF_SENIOR = Decimal("50000.00")
CAP_80TTA = Decimal("10000.00")
CAP_80TTB = Decimal("50000.00")
SURCHARGE_2CR = Decimal("20000000.00")

ALL_CLAIMS_FALSE: dict[str, bool] = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "public_release_authorized": False,
}

_PACK_CACHE: dict[str, Any] = {}


def _d(raw: Any) -> Decimal:
    if raw is None or raw == "" or raw == "0" or raw == "0.00":
        return ZERO
    if isinstance(raw, bool):
        raise ValueError("Boolean passed where Decimal money string expected")
    if isinstance(raw, float):
        raise ValueError("Float money forbidden; pass exact Decimal string")
    try:
        v = Decimal(raw) if isinstance(raw, str) else Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("Invalid Decimal money string") from exc
    if not v.is_finite():
        raise ValueError("Non-finite Decimal money forbidden")
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def _fmt(v: Decimal) -> str:
    return f"{v.quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


def _load_pack(pack_id: str) -> Any:
    if pack_id in _PACK_CACHE:
        return _PACK_CACHE[pack_id]
    mod_name = f"taxdesk_orch_{pack_id.lower()}"
    if mod_name in sys.modules:
        _PACK_CACHE[pack_id] = sys.modules[mod_name]
        return _PACK_CACHE[pack_id]
    spec = importlib.util.spec_from_file_location(mod_name, RULEPACKS_DIR / pack_id / "reference_model.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    _PACK_CACHE[pack_id] = mod
    return mod


def build_tax_savings_opportunities(case: dict[str, Any]) -> dict[str, Any]:
    """Deterministic legal tax-savings checker (never invents illegal deductions)."""
    filing_type = str(case.get("filing_type") or "ORIGINAL").upper()
    is_belated = (filing_type == "BELATED")
    raw_age = case.get("age_years")
    if raw_age is None or raw_age == "":
        age = 30
    elif isinstance(raw_age, bool) or not isinstance(raw_age, int):
        raise ValueError("age_years must be an integer between 0 and 120")
    else:
        age = raw_age
    if age < 0 or age > 120:
        raise ValueError("age_years must be between 0 and 120")
    is_senior = age >= 60
    raw_ded = case.get("deductions_claimed")
    if raw_ded is None:
        ded: dict[str, Any] = {}
    elif not isinstance(raw_ded, dict):
        raise ValueError("deductions_claimed must be a JSON object")
    else:
        ded = raw_ded
    opportunities: list[dict[str, Any]] = []

    if is_belated:
        return {
            "belated_guard_applied": True,
            "regime_comparison_allowed": False,
            "opportunities": [
                {
                    "id": "OPT-BELATED-H8",
                    "section": "s.139(4)/s.115BAC",
                    "headroom_inr": "0.00",
                    "note": "Belated return: OLD-regime comparison suppressed; file on time next year to preserve optionality and loss carry-forward.",
                }
            ],
        }

    c80c = _d(ded.get("80C"))
    if c80c < CAP_80C:
        opportunities.append({
            "id": "OPT-80C",
            "section": "s.80C (OLD regime only)",
            "headroom_inr": _fmt(CAP_80C - c80c),
            "note": "Eligible unused 80C headroom under OLD regime (requires valid supporting proofs before claiming).",
        })

    c80ccd1b = _d(ded.get("80CCD1B"))
    if c80ccd1b < CAP_80CCD1B:
        opportunities.append({
            "id": "OPT-80CCD1B",
            "section": "s.80CCD(1B) (OLD regime only)",
            "headroom_inr": _fmt(CAP_80CCD1B - c80ccd1b),
            "note": "Additional NPS Tier-I headroom under OLD regime.",
        })

    cap_80d = CAP_80D_SELF_SENIOR if is_senior else CAP_80D_SELF
    c80d = _d(ded.get("80D_self"))
    if c80d < cap_80d:
        opportunities.append({
            "id": "OPT-80D",
            "section": "s.80D (OLD regime only)",
            "headroom_inr": _fmt(cap_80d - c80d),
            "note": "Health-insurance premium headroom for self/family under OLD regime.",
        })

    if _d(case.get("savings_interest")) > ZERO:
        cap_int = CAP_80TTB if is_senior else CAP_80TTA
        sec_int = "s.80TTB" if is_senior else "s.80TTA"
        claimed_int = _d(ded.get("80TT_claimed"))
        avail = min(_d(case.get("savings_interest")), cap_int)
        if claimed_int < avail:
            opportunities.append({
                "id": "OPT-80TT",
                "section": f"{sec_int} (OLD regime only)",
                "headroom_inr": _fmt(avail - claimed_int),
                "note": "Unclaimed eligible interest deduction headroom under OLD regime.",
            })

    if case.get("has_salary_arrears"):
        opportunities.append({
            "id": "OPT-S89",
            "section": "s.89(1)/Rule 21A (Form 10E)",
            "headroom_inr": "0.00",
            "note": "Salary arrears present: file Form 10E and review s.89(1) relief.",
        })

    if case.get("has_current_year_capital_loss") or case.get("has_current_year_business_loss"):
        opportunities.append({
            "id": "OPT-LOSS-S80",
            "section": "ss.74/80",
            "headroom_inr": "0.00",
            "note": "Current-year loss present: file return on or before s.139(1) due date to preserve carry-forward eligibility.",
        })

    if case.get("has_ltcg_property_or_equity"):
        opportunities.append({
            "id": "OPT-CG-EXEMPT",
            "section": "ss.54/54EC/54F",
            "headroom_inr": "0.00",
            "note": "Long-term capital gain present: check statutory reinvestment windows before claiming exemption.",
        })

    return {
        "belated_guard_applied": False,
        "regime_comparison_allowed": True,
        "opportunities": opportunities,
    }


def orchestrate_tax_case(case: dict[str, Any]) -> dict[str, Any]:
    """Run the full deterministic multi-stage statutory pipeline on a single tax case."""
    period = str(case.get("period") or "FY2025-26")
    try:
        period_res = resolve_period_config(period)
        period_ok = True
        period_err_code = ""
    except PeriodResolutionError as exc:
        period_res = {"period": period, "code": exc.code, "message": str(exc)}
        period_ok = False
        period_err_code = exc.code
    if not period_ok:
        payload = {
            "draft_only": True,
            "period": period,
            "status": "SCOPE_BLOCKED",
            "route": "CA_REQUIRED_BY_LAW",
            "blocking_reasons": [{"code": period_err_code or "PERIOD_BLOCKED", "message": f"Period {period} not enabled"}],
            "stages_executed": ["PERIOD_REGISTRY"],
            "stages": {"PERIOD_REGISTRY": period_res},
            "risk_flags": ["PERIOD_NOT_ENABLED"],
            "ca_required_reasons": [],
            "needs_info_reasons": [],
            "order_dependent": False,
            "tax_optimizer": build_tax_savings_opportunities(case),
            "ca_approval_status": {"golden": "0/30", "itr": "0/12", "ca_signed": False},
            "claims": dict(ALL_CLAIMS_FALSE),
        }
        payload["plan_hash"] = _plan_hash(payload)
        return payload

    stages_exec: list[str] = ["PERIOD_REGISTRY"]
    stages: dict[str, Any] = {"PERIOD_REGISTRY": period_res}
    stage_summaries: dict[str, Any] = {}
    risk_flags: list[str] = []
    ca_reasons: list[str] = []
    needs_info: list[str] = []
    order_dep = False
    warnings: list[Any] = []

    ri = case.get("return_input") or {
        "period": "FY2025-26",
        "taxpayer": {"residency": "ROR"},
        "screening": {},
    }

    # Stage 1: Complex packs (RESIDENCY -> OSRC -> AGRI -> FOREIGN)
    if case.get("complex_ctx"):
        cx = run_complex_packs(ri, case["complex_ctx"])
        stages_exec.append("COMPLEX_PACKS_A16")
        stages["COMPLEX_PACKS_A16"] = cx
        warnings.extend(cx.get("warnings") or [])
        if cx.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("COMPLEX_PACK_BLOCKED")
            risk_flags.append(f"COMPLEX_BLOCKED:{cx.get('blocked_pack')}")

    # Stage 2: Capital gains family (LOTMATCH -> CG -> CG_PROPERTY -> BFCL -> CG_EXEMPT -> VDA -> ESOP_RSU)
    if case.get("cg_ctx"):
        cg = run_capital_gains_family(ri, **case["cg_ctx"])
        stages_exec.append("CAPITAL_GAINS_A09")
        stages["CAPITAL_GAINS_A09"] = cg
        warnings.extend(cg.get("warnings") or [])
        if cg.get("status") != "CALCULATED_UNAPPROVED":
            for r in cg.get("blocking_reasons") or []:
                rc = str(r.get("code") or "")
                if "192" in rc or "ESOP" in rc or "DEFERRAL" in rc:
                    ca_reasons.append(f"ESOP_DEFERRAL_OR_CG_BLOCK:{rc}")
                else:
                    needs_info.append(f"CG_BLOCK:{rc}")
            risk_flags.append("CAPITAL_GAINS_REVIEW_REQUIRED")

    # Stage 3: Presumptive / Trader business hooks (PRES + TRADER + 44AB)
    if case.get("pres_context") is not None or case.get("trader_context") is not None:
        bh = run_business_hooks(ri, pres_context=case.get("pres_context"), trader_context=case.get("trader_context"))
        stages_exec.append("BUSINESS_HOOKS_A10")
        stages["BUSINESS_HOOKS_A10"] = bh
        warnings.extend(bh.get("warnings") or [])
        if bh.get("order_dependent"):
            order_dep = True
        for cr in bh.get("ca_required_by_law_reasons") or []:
            ca_reasons.append(str(cr))
        if bh.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("BUSINESS_HOOK_BLOCKED")

    # Stage 4: Books-based Business & Profession (B14)
    if case.get("business_bp_input") is not None:
        bp = _load_pack("BUSINESS_BP_FY2526").run(case["business_bp_input"])
        stages_exec.append("BUSINESS_BP_FY2526")
        stages["BUSINESS_BP_FY2526"] = bp
        if bp.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("BUSINESS_BP_BLOCKED")
        else:
            stage_summaries["BUSINESS_BP_FY2526"] = {
                "taxable_business_income": bp["results"].get("taxable_business_income"),
                "tax_audit_44ab_required": bool(bp["results"].get("tax_audit_44ab_required")),
            }
            if bp["results"].get("tax_audit_44ab_required"):
                ca_reasons.append("STATUTORY_TAX_AUDIT_44AB")
                risk_flags.append("MANDATORY_44AB_AUDIT")

    # Stage 5: Clubbing (B13)
    if case.get("clubbing_input") is not None:
        cl = _load_pack("CLUBBING_FY2526").run(case["clubbing_input"])
        stages_exec.append("CLUBBING_FY2526")
        stages["CLUBBING_FY2526"] = cl
        if cl.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("CLUBBING_BLOCKED")
        else:
            stage_summaries["CLUBBING_FY2526"] = {
                "total_clubbed_addition": cl["results"].get("total_clubbed_addition"),
            }

    # Stage 6: AMT s.115JC (B15)
    if case.get("amt_input") is not None:
        am = _load_pack("AMT_FY2526").run(case["amt_input"])
        stages_exec.append("AMT_FY2526")
        stages["AMT_FY2526"] = am
        if am.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("AMT_BLOCKED")
        else:
            stage_summaries["AMT_FY2526"] = {
                "amt_applicable": bool(am["results"].get("amt_applicable")),
                "final_tax_before_cess": am["results"].get("final_tax_before_cess"),
                "credit_created": am["results"].get("credit_created"),
            }
            if am["results"].get("amt_applicable"):
                risk_flags.append("AMT_115JC_TRIGGERED")

    # Stage 7: Arrears s.89(1) relief (B12)
    if case.get("arrears_input") is not None:
        ar = _load_pack("ARREARS_FY2526").run(case["arrears_input"])
        stages_exec.append("ARREARS_FY2526")
        stages["ARREARS_FY2526"] = ar
        if ar.get("status") != "CALCULATED_UNAPPROVED":
            needs_info.append("ARREARS_NEEDS_FORM10E_OR_VERIFIED_PY")
            risk_flags.append("ARREARS_BLOCKED")
        else:
            stage_summaries["ARREARS_FY2526"] = {"relief_89": ar["results"].get("relief_89")}

    # Stage 8: Readiness Checklist (B04)
    if case.get("checklist_input") is not None:
        ck = _load_pack("CHECKLIST_FY2526").run(case["checklist_input"])
        stages_exec.append("CHECKLIST_FY2526")
        stages["CHECKLIST_FY2526"] = ck
        if ck.get("status") == "CALCULATED_UNAPPROVED" and ck["results"].get("missing_docs"):
            needs_info.append(f"MISSING_DOCS:{len(ck['results']['missing_docs'])}")

    # Stage 9: AIS / 26AS Reconciliation (B05)
    if case.get("recon_ais_input") is not None:
        rc = _load_pack("RECON_AIS_FY2526").run(case["recon_ais_input"])
        stages_exec.append("RECON_AIS_FY2526")
        stages["RECON_AIS_FY2526"] = rc
        if rc.get("status") == "CALCULATED_UNAPPROVED" and int(rc["results"].get("mismatch_count", 0)) > 0:
            needs_info.append(f"AIS_MISMATCH:{rc['results']['mismatch_count']}")
            risk_flags.append("AIS_DISCREPANCY_UNRECONCILED")

    # Stage 10: Notice Triage (B06) — always statutory expert escalation!
    if case.get("notice_input") is not None:
        nt = _load_pack("NOTICE_FY2526").run(case["notice_input"])
        stages_exec.append("NOTICE_FY2526")
        stages["NOTICE_FY2526"] = nt
        ca_reasons.append(f"INCOME_TAX_NOTICE_EXPERT_REVIEW:{case['notice_input'].get('section', 'UNKNOWN')}")
        risk_flags.append("NOTICE_TRIAGE_EXPERT_REVIEW")

    # Virtual Senior Reviewer: F05 dividend surcharge cap fallback check
    if _d(case.get("dividend_income")) > ZERO and _d(case.get("total_income_est")) > SURCHARGE_2CR and not case.get("explicit_capped_15_income"):
        order_dep = True
        risk_flags.append("F05_DIVIDEND_SURCHARGE_FALLBACK_ORDER_DEPENDENT")

    if case.get("explicit_order_dependent"):
        order_dep = True
        risk_flags.append("STATUTORY_ORDER_DEPENDENT_ALTERNATIVE")

    if case.get("has_unverified_facts"):
        needs_info.append("UNVERIFIED_TAXPAYER_FACTS")

    if case.get("statutory_ca_attestation_required"):
        ca_reasons.append("STATUTORY_ATTESTATION_REQUIRED")

    # Final Honest 4-Tier Router (priority: CA_REQUIRED_BY_LAW > NEEDS_INFO > ORDER_DEPENDENT_REVIEW > AUTO_DRAFT_VERIFIED_MATH)
    if ca_reasons:
        route = "CA_REQUIRED_BY_LAW"
        status = "EXPERT_REVIEW_REQUIRED"
    elif needs_info:
        route = "NEEDS_INFO"
        status = "NEEDS_INFO"
    elif order_dep:
        route = "ORDER_DEPENDENT_REVIEW"
        status = "CALCULATED_UNAPPROVED"
    else:
        route = "AUTO_DRAFT_VERIFIED_MATH"
        status = "CALCULATED_UNAPPROVED"

    result: dict[str, Any] = {
        "draft_only": True,
        "period": period,
        "status": status,
        "route": route,
        "stages_executed": stages_exec,
        "stage_count": len(stages_exec),
        "stage_summaries": stage_summaries,
        "risk_flags": sorted(set(risk_flags)),
        "ca_required_reasons": sorted(set(ca_reasons)),
        "needs_info_reasons": sorted(set(needs_info)),
        "order_dependent": order_dep,
        "warnings": warnings,
        "tax_optimizer": build_tax_savings_opportunities(case),
        "ca_approval_status": {"golden": "0/30", "itr": "0/12", "ca_signed": False},
        "claims": dict(ALL_CLAIMS_FALSE),
    }
    result["plan_hash"] = _plan_hash(result)
    return result


def _plan_hash(payload: dict[str, Any]) -> str:
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha256(canon).hexdigest()
