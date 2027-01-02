"""AutoCA / TaxDesk Dual-Engine Differential Verifier, Formal Case-State Machine & Escalation Telemetry.

Cross-checks TWO genuinely independent computation engines written in different languages:
  - Path A: C++20 __int128 exact-paise engine (autoca/cpp_engine/tax_engine)
  - Path B: Python Decimal modular rulepack pipeline (integration/engine/orchestrator.py)

Honesty guarantee:
  - Internal dual-engine mathematical verification NEVER implies independent practicing CA approval.
  - claims.independent_ca_approved, claims.approved, claims.filing_ready, claims.production_ready
    are ALWAYS False until qualified practicing CAs sign off and official launch gates pass.
  - 0.001% CA escalation is an aspirational target to measure honestly — NEVER a fabricated metric
    or a reason to suppress genuine escalation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import secrets
import threading
from typing import Any

from .engine_pool import CPP_DIR, CppEngineRegistry, discover_params_by_period, from_return_input_v1
from .intelligence import route_ca_escalation
from .py_verifier_v2 import EXTENDED_VERIFIED_FIELDS, compute_independent_py_v2

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# --- Section 6: Formal Case Decision State Machine ---
CASE_STATES: tuple[str, ...] = (
    "INTAKE_PENDING",
    "DATA_INCOMPLETE",
    "DOCUMENT_VALIDATION_FAILED",
    "USER_CONFIRMATION_REQUIRED",
    "RULE_COVERAGE_INCOMPLETE",
    "CALCULATION_READY",
    "CALCULATING",
    "INDEPENDENT_VERIFICATION_PENDING",
    "VERIFICATION_FAILED",
    "CALCULATED_UNAPPROVED",
    "DRAFT_UNAPPROVED",
    "CA_REVIEW_REQUIRED",
    "VERIFIED_AUTOMATED",
    "READY_FOR_NEXT_AUTHORIZED_STEP",
    "BLOCKED",
)

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "INTAKE_PENDING": frozenset({"DATA_INCOMPLETE", "DOCUMENT_VALIDATION_FAILED", "USER_CONFIRMATION_REQUIRED", "RULE_COVERAGE_INCOMPLETE", "CALCULATION_READY", "BLOCKED"}),
    "DATA_INCOMPLETE": frozenset({"INTAKE_PENDING", "CA_REVIEW_REQUIRED", "BLOCKED"}),
    "DOCUMENT_VALIDATION_FAILED": frozenset({"INTAKE_PENDING", "CA_REVIEW_REQUIRED", "BLOCKED"}),
    "USER_CONFIRMATION_REQUIRED": frozenset({"INTAKE_PENDING", "CALCULATION_READY", "CA_REVIEW_REQUIRED", "BLOCKED"}),
    "RULE_COVERAGE_INCOMPLETE": frozenset({"CA_REVIEW_REQUIRED", "CALCULATED_UNAPPROVED", "BLOCKED"}),
    "CALCULATION_READY": frozenset({"CALCULATING", "DATA_INCOMPLETE", "RULE_COVERAGE_INCOMPLETE", "BLOCKED"}),
    "CALCULATING": frozenset({"INDEPENDENT_VERIFICATION_PENDING", "CALCULATED_UNAPPROVED", "DRAFT_UNAPPROVED", "VERIFICATION_FAILED", "BLOCKED"}),
    "INDEPENDENT_VERIFICATION_PENDING": frozenset({"VERIFIED_AUTOMATED", "CALCULATED_UNAPPROVED", "VERIFICATION_FAILED", "CA_REVIEW_REQUIRED", "BLOCKED"}),
    "VERIFICATION_FAILED": frozenset({"CA_REVIEW_REQUIRED", "BLOCKED"}),
    "CALCULATED_UNAPPROVED": frozenset({"CA_REVIEW_REQUIRED", "DRAFT_UNAPPROVED", "VERIFIED_AUTOMATED", "BLOCKED"}),
    "DRAFT_UNAPPROVED": frozenset({"CA_REVIEW_REQUIRED", "BLOCKED"}),
    "CA_REVIEW_REQUIRED": frozenset({"READY_FOR_NEXT_AUTHORIZED_STEP", "BLOCKED"}),
    "VERIFIED_AUTOMATED": frozenset({"READY_FOR_NEXT_AUTHORIZED_STEP", "CA_REVIEW_REQUIRED", "BLOCKED"}),
    "READY_FOR_NEXT_AUTHORIZED_STEP": frozenset({"BLOCKED"}),
    "BLOCKED": frozenset(),
}

VERIFIED_FIELDS: tuple[str, ...] = (
    "gross_total_income",
    "chapter_via_deductions",
    "total_income_rounded",
    "slab_tax",
    "rebate_87a",
    "surcharge",
    "cess",
    "total_tax",
)

MAX_REASON_BUCKETS = 64


def transition_case_state(history: list[str], target: str) -> str:
    """Enforce explicit case-state transition graph (fails closed on illegal jumps)."""
    if target not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown case state: {target!r}")
    if not history:
        history.append(target)
        return target
    current = history[-1]
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"Illegal case-state transition: {current} -> {target}")
    history.append(target)
    return target


def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _dec_or_zero(val: Any) -> Decimal:
    if val in (None, ""):
        return Decimal("0.00")
    try:
        d = Decimal(str(val))
        return d if d.is_finite() else Decimal("0.00")
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def _locked_claims(*, dual_engine_matched: bool, mathematically_cross_checked: bool) -> dict[str, bool]:
    """Always preserve independent human CA approval & launch gates as False."""
    return {
        "mathematically_cross_checked": mathematically_cross_checked,
        "dual_engine_matched": dual_engine_matched,
        "independent_ca_approved": False,
        "approved": False,
        "ca_reviewed": False,
        "filing_ready": False,
        "production_ready": False,
        "official_utility_verified": False,
        "human_signoff_required": True,
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class EscalationLedger:
    """Thread-safe zero-PII telemetry measuring real dual-engine verification and CA escalation rates."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = _now_iso()
        self._total_eligible = 0
        self._dual_verified = 0
        self._single_engine = 0
        self._verification_failed = 0
        self._ca_escalated = 0
        self._blocked = 0
        self._reasons: dict[str, int] = {}

    def record(self, *, case_state: str, dual_matched: bool, ca_required: bool, reason_codes: list[str]) -> None:
        with self._lock:
            self._total_eligible += 1
            if case_state == "VERIFIED_AUTOMATED" and dual_matched:
                self._dual_verified += 1
            elif case_state == "VERIFICATION_FAILED":
                self._verification_failed += 1
            elif case_state in ("DATA_INCOMPLETE", "BLOCKED"):
                self._blocked += 1
            else:
                self._single_engine += 1
            if ca_required:
                self._ca_escalated += 1
            for code in reason_codes:
                clean = str(code)[:64]
                if clean in self._reasons:
                    self._reasons[clean] += 1
                elif len(self._reasons) < MAX_REASON_BUCKETS:
                    self._reasons[clean] = 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            denom = self._total_eligible
            num = self._ca_escalated
            rate_str = None
            if denom > 0:
                pct = (Decimal(num) * Decimal("100")) / Decimal(denom)
                rate_str = f"{pct.quantize(Decimal('0.001'))}"
            return {
                "measurement_label": "MEASURED_FROM_LIVE_REQUESTS_NOT_A_MARKETING_CLAIM",
                "aspirational_target_pct": "0.001",
                "started_at": self._started_at,
                "total_eligible_processed_cases": denom,
                "dual_engine_verified_count": self._dual_verified,
                "single_engine_calculated_unapproved_count": self._single_engine,
                "verification_failed_count": self._verification_failed,
                "blocked_or_incomplete_count": self._blocked,
                "cases_requiring_ca_review": num,
                "ca_escalation_rate_pct": rate_str,
                "escalation_reasons": dict(sorted(self._reasons.items())),
                "claims": _locked_claims(dual_engine_matched=False, mathematically_cross_checked=False),
            }


def classify_tax_case(req: dict[str, Any], period: str = "FY2025-26") -> dict[str, Any]:
    """Deterministically classify taxpayer income heads, complexity flags, and legal framework."""
    raw_p = period if period is not None else req.get("period")
    if isinstance(raw_p, dict):
        raw_p = raw_p.get("income_fy") or raw_p.get("tax_year") or raw_p.get("act")
    norm_p = str(raw_p if raw_p is not None else "FY2025-26").strip().upper()
    canon_period: str
    if norm_p in ("FY2025-26", "FY 2025-26", "2025-26", "FY2526", "AY2026-27", "ITA_1961"):
        canon_period = "FY2025-26"
        act = "ITA_1961"
    elif norm_p in ("TY2026-27", "TY 2026-27", "2026-27", "TY2627", "ITA_2025"):
        canon_period = "TY2026-27"
        act = "ITA_2025"
    else:
        matched_p: str | None = None
        matched_act: str | None = None
        for per, fp in discover_params_by_period(CPP_DIR).items():
            p_up = per.upper()
            compact = p_up[:2] + p_up[4:6] + p_up[7:9]
            short = p_up[2:]
            spaced = p_up[:2] + " " + short
            if norm_p in (p_up, compact, short, spaced):
                meta = json.loads(fp.read_text(encoding="utf-8"))
                matched_p = per
                matched_act = str(meta.get("act") or "ITA_2025")
                break
        if matched_p is None or matched_act is None:
            raise ValueError(f"Unsupported tax period: {raw_p!r}")
        canon_period = matched_p
        act = matched_act
    emps = req.get("employers") or []
    hps = req.get("house_properties") or []
    cg = req.get("capital_gains") or {}
    biz = req.get("business") or {}
    os_in = req.get("other_sources") or {}
    ded = req.get("deductions") or {}
    cplx = req.get("complexity") or {}
    scr = req.get("screening") or {}
    tp = req.get("taxpayer") or {}

    heads: list[str] = []
    if emps:
        heads.append("SALARY")
    if hps:
        heads.append("HOUSE_PROPERTY")
    if any(_dec_or_zero(os_in.get(k)) != 0 for k in ("interest_savings", "interest_deposits", "interest_refund", "dividends", "family_pension", "gifts_non_relative", "winnings_115bb", "online_games_115bbj")):
        heads.append("OTHER_SOURCES")
    if any(_dec_or_zero(cg.get(k)) != 0 for k in ("stcg_normal", "stcg_111a", "ltcg_112a", "ltcg_112_no_index")) or cg.get("pre_2024_properties"):
        heads.append("CAPITAL_GAINS")
    if _dec_or_zero(cg.get("vda_proceeds")) > 0 or _dec_or_zero(cg.get("vda_cost")) > 0:
        heads.append("VDA_CRYPTO")
    if any(_dec_or_zero(biz.get(k)) != 0 for k in ("ad_digital_turnover", "ad_cash_turnover", "ada_gross_receipts", "fno_net_profit", "regular_net_profit", "speculative_net_profit")):
        heads.append("BUSINESS_PROFESSION")

    flags: list[str] = []
    if len(emps) > 1:
        flags.append("MULTIPLE_EMPLOYERS")
    if str(tp.get("residency") or "ROR").upper() != "ROR":
        flags.append("NON_ROR_RESIDENCY")
    if cplx.get("foreign_assets_or_income") or scr.get("foreign_assets_or_income"):
        flags.append("FOREIGN_ASSETS_OR_INCOME")
    if cplx.get("company_director") or scr.get("company_director"):
        flags.append("COMPANY_DIRECTOR")
    if cplx.get("unlisted_equity_shares") or scr.get("unlisted_equity_shares"):
        flags.append("UNLISTED_EQUITY")
    if any(_dec_or_zero(ded.get(k)) > 0 for k in ("80C", "80D", "80CCD_1B", "80D_parents", "80E", "80G", "80EEB", "80U")):
        flags.append("CHAPTER_VIA_CLAIMS")

    incomplete_reason = None
    top_ic = str(req.get("income_completeness") or scr.get("income_completeness") or "").upper()
    if top_ic == "UNKNOWN":
        incomplete_reason = "CORE_INCOME_COMPLETENESS_UNKNOWN"
    fs = req.get("fact_status")
    if incomplete_reason is None and isinstance(fs, dict):
        if any(str(fs.get(k) or "").upper() == "UNKNOWN" for k in ("salary", "interest")):
            incomplete_reason = "CORE_FACT_STATUS_UNKNOWN"

    # BUG-P29-01 (G30): Incomplete OLD deduction inventory must suppress best-regime comparison.
    ded_incomplete = False
    comp_meta = req.get("completeness") if isinstance(req.get("completeness"), dict) else {}
    if req.get("deduction_inventory_complete") is False or comp_meta.get("deduction_inventory_complete") is False:
        ded_incomplete = True
    if isinstance(fs, dict) and str(fs.get("deductions") or "").upper() == "UNKNOWN":
        ded_incomplete = True
    if isinstance(ded, dict) and any(ded.get(k) is None and k in ded for k in ("80C", "80D", "80CCD_1B")):
        ded_incomplete = True
    req_regime = str(req.get("regime") or "BOTH").strip().upper()
    deduction_incomplete_blocks_comparison = bool(ded_incomplete and req_regime in ("OLD", "BOTH"))

    return {
        "period": canon_period,
        "applicable_act": act,
        "income_heads": heads,
        "employer_count": len(emps),
        "house_property_count": len(hps),
        "complexity_flags": flags,
        "incomplete_reason": incomplete_reason,
        "deduction_inventory_incomplete": deduction_incomplete_blocks_comparison,
    }


def _lazy_load_python_orchestrator(repo_root: Path = REPO_ROOT) -> Any:
    """Lazy-load integration/engine/orchestrator.py (Path B independent Python Decimal rulepacks)."""
    import sys

    root_s = str(repo_root)
    if root_s not in sys.path:
        sys.path.insert(0, root_s)
    from integration.engine.orchestrator import Orchestrator  # noqa: PLC0415

    return Orchestrator(repo_root=repo_root)


def _compare_dual_outputs(cpp_res: dict[str, Any], py_env: dict[str, Any], fields: tuple[str, ...] = VERIFIED_FIELDS) -> tuple[list[dict[str, str]], int]:
    """Strictly compare all statutory fields per shared regime; fail closed on missing fields."""
    py_br = py_env.get("by_regime") or {}
    cpp_br = cpp_res.get("by_regime") or {}
    discrepancies: list[dict[str, str]] = []
    fields_checked = 0

    for rg in ("NEW", "OLD"):
        pb = py_br.get(rg)
        cb = cpp_br.get(rg)
        if not (isinstance(pb, dict) and isinstance(cb, dict)):
            continue
        for fld in fields:
            if fld not in pb or fld not in cb:
                discrepancies.append({
                    "field": f"{rg}.{fld}",
                    "path_a_cpp20": str(cb.get(fld, "<MISSING>")),
                    "path_b_python_rulepacks": str(pb.get(fld, "<MISSING>")),
                    "delta": "MISSING_FIELD",
                })
                continue
            fields_checked += 1
            pv = str(pb[fld])
            cv = str(cb[fld])
            if pv != cv:
                try:
                    delta = f"{Decimal(cv) - Decimal(pv):.2f}"
                except (InvalidOperation, ValueError):
                    delta = "NON_NUMERIC"
                discrepancies.append({
                    "field": f"{rg}.{fld}",
                    "path_a_cpp20": cv,
                    "path_b_python_rulepacks": pv,
                    "delta": delta,
                })
    return discrepancies, fields_checked


def cross_verify_return(
    req: dict[str, Any],
    registry: CppEngineRegistry,
    *,
    return_input_v1: dict[str, Any] | None = None,
    period: str | None = None,
    py_orchestrator: Any = None,
    ledger: EscalationLedger | None = None,
    ais_report: dict[str, Any] | None = None,
    notice_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute full deterministic pipeline: Classify -> Path A (C++20) -> Path B (Python) -> Cross-Check -> State Machine."""
    calc_id = f"calc_{secrets.token_hex(8)}"
    raw_eff = period if period is not None else req.get("period")
    if isinstance(raw_eff, dict):
        raw_eff = raw_eff.get("income_fy") or raw_eff.get("tax_year") or raw_eff.get("act")
    eff_period = str(raw_eff if raw_eff is not None else "FY2025-26").strip()
    input_sha = _canonical_sha256({"period": eff_period, "req": req, "ri_v1": return_input_v1})
    state_history: list[str] = []
    transition_case_state(state_history, "INTAKE_PENDING")

    classification = classify_tax_case(return_input_v1 if return_input_v1 is not None else req, period=eff_period)
    if classification["incomplete_reason"] is not None:
        transition_case_state(state_history, "DATA_INCOMPLETE")
        transition_case_state(state_history, "CA_REVIEW_REQUIRED")
        reasons = [{
            "code": classification["incomplete_reason"],
            "rule_id": "CORE_COMPLETENESS_GATE",
            "reason": "Core income completeness is UNKNOWN; never silently coerced to 0.00.",
            "evidence": ["screening.income_completeness=UNKNOWN"],
            "financial_impact": "UNDETERMINED",
            "resolution": "Confirm missing income schedules or mark Yes/No explicitly.",
        }]
        if ledger is not None:
            ledger.record(case_state="DATA_INCOMPLETE", dual_matched=False, ca_required=True, reason_codes=[classification["incomplete_reason"]])
        return {
            "ok": False,
            "calculation_id": calc_id,
            "timestamp": _now_iso(),
            "input_sha256": input_sha,
            "classification": classification,
            "case_state": state_history[-1],
            "state_history": state_history,
            "verification": {"status": "SKIPPED_INCOMPLETE_INPUT", "path_b_engine": "NONE", "dual_engine_matched": False, "fields_checked": 0, "discrepancies": []},
            "escalation": {"required": True, "reasons": reasons},
            "claims": _locked_claims(dual_engine_matched=False, mathematically_cross_checked=False),
        }

    transition_case_state(state_history, "CALCULATION_READY")
    transition_case_state(state_history, "CALCULATING")

    # Path A: C++20 __int128 exact-paise engine
    cpp_pool = registry.get(classification["period"])
    path_a_req = from_return_input_v1(return_input_v1) if return_input_v1 is not None else req
    cpp_res = cpp_pool.compute(path_a_req)
    if not cpp_res.get("ok"):
        transition_case_state(state_history, "BLOCKED")
        if ledger is not None:
            ledger.record(case_state="BLOCKED", dual_matched=False, ca_required=False, reason_codes=["PATH_A_REJECTED"])
        return {
            "ok": False,
            "calculation_id": calc_id,
            "timestamp": _now_iso(),
            "input_sha256": input_sha,
            "classification": classification,
            "case_state": state_history[-1],
            "state_history": state_history,
            "engine_result": cpp_res,
            "verification": {"status": "PATH_A_FAILED", "fields_checked": 0, "discrepancies": []},
            "escalation": {"required": False, "reasons": [{"code": "PATH_A_REJECTED", "reason": str(cpp_res.get("error") or "Engine rejected input")}]},
            "claims": _locked_claims(dual_engine_matched=False, mathematically_cross_checked=False),
        }

    transition_case_state(state_history, "INDEPENDENT_VERIFICATION_PENDING")

    esc_eval = route_ca_escalation(path_a_req, cpp_res, ais_report=ais_report, notice_report=notice_report)
    esc_reasons: list[dict[str, Any]] = []
    for r in esc_eval.get("reasons") or []:
        if r.get("severity") == "MANDATORY":
            esc_reasons.append({
                "code": r.get("code", "MANDATORY_CA"),
                "rule_id": "ESCALATION_POLICY",
                "reason": r.get("message", ""),
                "evidence": [f"tier={esc_eval.get('tier')}"],
                "financial_impact": "SEE_COMPUTATION",
                "resolution": "Obtain practicing CA review (ICAI COP + UDIN) before filing.",
            })

    # BUG-P24-11: Finance Act 2026 promoter share-buyback additional tax (22%/30% + 12% surcharge)
    # is NOT yet modeled; route TY2026-27 promoter buybacks deterministically to CA review.
    cg_obj = path_a_req.get("capital_gains") if isinstance(path_a_req.get("capital_gains"), dict) else {}
    bb_raw = cg_obj.get("buyback_proceeds")
    bb_pos = False
    if bb_raw not in (None, "", "0", "0.00"):
        try:
            bb_pos = Decimal(str(bb_raw)) > Decimal("0")
        except Exception:
            bb_pos = False
    if (
        classification["applicable_act"] == "ITA_2025"
        and cg_obj.get("buyback_is_promoter") is True
        and bb_pos
    ):
        esc_reasons.append({
            "code": "PROMOTER_BUYBACK_FA2026",
            "rule_id": "FA2026_BUYBACK_PROMOTER",
            "reason": "Promoter share buyback u/s 68 from 2026-04-01 attracts additional tax (22% domestic co / 30% other + 12% surcharge) not yet modeled.",
            "evidence": [f"period={classification['period']}", f"buyback_proceeds={bb_raw}"],
            "financial_impact": "ADDITIONAL_PROMOTER_TAX_UNMODELED",
            "resolution": "Escalate to practicing CA to compute promoter additional tax u/s 68 / FA 2026.",
        })

    # BUG-P29-01 (G30): When OLD/BOTH deduction inventory is incomplete/UNKNOWN, suppress
    # definitive regime comparison & escalate to USER_CONFIRMATION / CA review.
    if classification.get("deduction_inventory_incomplete"):
        cpp_res["comparison"] = {
            "cheaper_regime": None,
            "difference_rupees": None,
            "recommendation_suppressed": True,
            "suppression_reason": "INCOMPLETE_DEDUCTION_INVENTORY",
        }
        esc_reasons.append({
            "code": "DEDUCTION_INVENTORY_INCOMPLETE",
            "rule_id": "CORE_COMPLETENESS_GATE",
            "reason": "OLD-regime deduction inventory is UNKNOWN/incomplete; definitive regime comparison suppressed.",
            "evidence": ["fact_status.deductions=UNKNOWN or deduction_inventory_complete=false"],
            "financial_impact": "REGIME_COMPARISON_DEFERRED",
            "resolution": "Confirm 80C/80D/80CCD(1B) amounts explicitly (or confirm nil) before choosing OLD vs NEW.",
        })

    # BUG-P29-02 (G27): Unmapped screening.capital_gains flag must never silently vanish.
    src_scr = (return_input_v1 or req).get("screening") if isinstance((return_input_v1 or req).get("screening"), dict) else {}
    if src_scr.get("capital_gains") is True:
        cg_mapped = path_a_req.get("capital_gains") if isinstance(path_a_req.get("capital_gains"), dict) else {}
        has_cg_val = any(
            str(v) not in ("", "0", "0.00", "None", "False", "[]", "{}")
            for v in cg_mapped.values()
        )
        if not has_cg_val:
            esc_reasons.append({
                "code": "UNMODELED_CAPITAL_GAINS_FLAG",
                "rule_id": "CORE_COMPLETENESS_GATE",
                "reason": "screening.capital_gains=true was supplied without mapped capital-gains amounts.",
                "evidence": ["screening.capital_gains=true"],
                "financial_impact": "UNDETERMINED",
                "resolution": "Supply explicit capital gains schedule (e.g. s.111A/112A/112) before relying on ITR form or tax.",
            })

    # BUG-P24-09: Warn clearly when filing_date > due_date while return_type stays ORIGINAL.
    fl_obj = path_a_req.get("filing") if isinstance(path_a_req.get("filing"), dict) else {}
    fd_str = str(fl_obj.get("filing_date") or cpp_res.get("filing_date") or "").strip()
    dd_str = str(fl_obj.get("due_date") or cpp_res.get("due_date") or "").strip()
    rt_str = str(fl_obj.get("return_type") or "ORIGINAL").strip().upper()
    if len(fd_str) == 10 and len(dd_str) == 10 and fd_str > dd_str and rt_str == "ORIGINAL":
        classification = {**classification, "filing_type_mismatch": f"filing_date ({fd_str}) > due_date ({dd_str}) while return_type='ORIGINAL'; pass return_type='BELATED' for s.139(4) labeling."}

    # Path B: Independent Python cross-check
    #   - Primary (Path B v1): integration/engine/orchestrator.py (ASSEMBLER_FY2526 rulepacks) when RETURN_INPUT_V1 supplied for ITA 1961
    #   - Fallback / Complex (Path B v2): py_verifier_v2.py (pure-Python exact-paise covering surcharge, CG, VDA, 44AD/44ADA, TY2026-27)
    ver_status = "SCOPE_OUTSIDE_PATH_B"
    path_b_engine = "NONE"
    discrepancies: list[dict[str, str]] = []
    fields_checked = 0
    path_b_scope_blocked: list[str] = []
    dual_matched = False

    ran_path_b_v1_match = False
    if return_input_v1 is not None and classification["applicable_act"] == "ITA_1961":
        orch = py_orchestrator
        if orch is None:
            try:
                orch = _lazy_load_python_orchestrator()
            except Exception as exc:
                ver_status = "PATH_B_UNAVAILABLE"
                esc_reasons.append({
                    "code": "PATH_B_UNAVAILABLE",
                    "rule_id": "DUAL_ENGINE_GATE",
                    "reason": f"Independent Python rulepack orchestrator unavailable: {type(exc).__name__}",
                    "evidence": [],
                    "financial_impact": "UNDETERMINED",
                    "resolution": "Restore integration/engine/orchestrator.py and re-verify.",
                })
        if orch is not None:
            py_env = orch.compute(return_input_v1, openapi=False, include_workings=False)
            py_st = py_env.get("status")
            path_b_engine = "ASSEMBLER_FY2526_RULEPACKS"
            if py_st == "CALCULATED_UNAPPROVED":
                discrepancies, fields_checked = _compare_dual_outputs(cpp_res, py_env, VERIFIED_FIELDS)
                if fields_checked < 8:
                    ver_status = "VERIFICATION_INCOMPLETE"
                    discrepancies.append({
                        "field": "COVERAGE",
                        "path_a_cpp20": f"{fields_checked}",
                        "path_b_python_rulepacks": ">=8 expected",
                        "delta": "INSUFFICIENT_FIELDS",
                    })
                elif discrepancies:
                    ver_status = "CROSS_ENGINE_DISCREPANCY"
                else:
                    ver_status = "DUAL_ENGINE_MATCH"
                    dual_matched = True
                    ran_path_b_v1_match = True
            elif py_st == "SCOPE_BLOCKED":
                path_b_scope_blocked = [str(b.get("code") or "SCOPE_BLOCKED") for b in (py_env.get("scope_blocked") or [])]
                ver_status = "PATH_B_SCOPE_BLOCKED"
            else:
                ver_status = f"PATH_B_{py_st or 'ERROR'}"
                esc_reasons.append({
                    "code": "PATH_B_INPUT_REJECTED",
                    "rule_id": "RETURN_INPUT_V1",
                    "reason": f"Independent Python rulepacks returned status={py_st}",
                    "evidence": [],
                    "financial_impact": "UNDETERMINED",
                    "resolution": "Inspect RETURN_INPUT_V1 schema constraints.",
                })

    # Automatically run Path B v2 when Path B v1 was not applicable OR scope-blocked (never masks a v1 discrepancy!)
    # Never run or promote to VERIFIED_AUTOMATED if Path B v1 flagged INFORMATION_REQUIRED (missing/UNKNOWN input!).
    info_missing = "INFORMATION_REQUIRED" in path_b_scope_blocked
    if not ran_path_b_v1_match and not discrepancies and not info_missing and ver_status in ("SCOPE_OUTSIDE_PATH_B", "PATH_B_SCOPE_BLOCKED"):
        try:
            py2_env = compute_independent_py_v2(path_a_req, period=classification["period"])
            path_b_engine = "PY_VERIFIER_V2_DECIMAL"
            discrepancies, fields_checked = _compare_dual_outputs(cpp_res, py2_env, EXTENDED_VERIFIED_FIELDS)
            if fields_checked < len(EXTENDED_VERIFIED_FIELDS):
                ver_status = "VERIFICATION_INCOMPLETE"
                discrepancies.append({
                    "field": "COVERAGE",
                    "path_a_cpp20": f"{fields_checked}",
                    "path_b_python_rulepacks": f">={len(EXTENDED_VERIFIED_FIELDS)} expected",
                    "delta": "INSUFFICIENT_FIELDS",
                })
            elif discrepancies:
                ver_status = "CROSS_ENGINE_DISCREPANCY"
            else:
                ver_status = "DUAL_ENGINE_MATCH_EXTENDED"
                dual_matched = True
        except Exception as exc:
            ver_status = "PATH_B_V2_ERROR"
            path_b_engine = "PY_VERIFIER_V2_DECIMAL"
            esc_reasons.append({
                "code": "PATH_B_UNAVAILABLE",
                "rule_id": "DUAL_ENGINE_V2_GATE",
                "reason": f"Independent Python verifier v2 failed: {type(exc).__name__}",
                "evidence": [],
                "financial_impact": "UNDETERMINED",
                "resolution": "Inspect input fields and re-verify.",
            })

    # Final state decision (NEVER conflate mathematical match with CA approval!)
    if discrepancies:
        transition_case_state(state_history, "VERIFICATION_FAILED")
        transition_case_state(state_history, "CA_REVIEW_REQUIRED")
        esc_reasons.insert(0, {
            "code": "CROSS_ENGINE_DISCREPANCY",
            "rule_id": "DUAL_ENGINE_INVARIANT",
            "reason": f"Path A (C++20) and Path B (Python rulepacks) disagreed on {len(discrepancies)} field(s).",
            "evidence": [f"{d['field']}: cpp={d['path_a_cpp20']} vs py={d['path_b_python_rulepacks']} (delta={d['delta']})" for d in discrepancies[:5]],
            "financial_impact": discrepancies[0].get("delta", "UNDETERMINED"),
            "resolution": "Resolve discrepancy with a verified statutory rule test before releasing.",
        })
        final_state = "VERIFICATION_FAILED"
        ca_req = True
    elif any(r["code"] in ("PATH_B_UNAVAILABLE", "PATH_B_INPUT_REJECTED") for r in esc_reasons):
        transition_case_state(state_history, "VERIFICATION_FAILED")
        transition_case_state(state_history, "CA_REVIEW_REQUIRED")
        final_state = "VERIFICATION_FAILED"
        ca_req = True
    elif esc_reasons:
        transition_case_state(state_history, "CALCULATED_UNAPPROVED")
        transition_case_state(state_history, "CA_REVIEW_REQUIRED")
        final_state = "CA_REVIEW_REQUIRED"
        ca_req = True
    elif dual_matched:
        transition_case_state(state_history, "VERIFIED_AUTOMATED")
        final_state = "VERIFIED_AUTOMATED"
        ca_req = False
    else:
        transition_case_state(state_history, "CALCULATED_UNAPPROVED")
        final_state = "CALCULATED_UNAPPROVED"
        ca_req = False

    if ledger is not None:
        ledger.record(
            case_state=final_state,
            dual_matched=dual_matched,
            ca_required=ca_req,
            reason_codes=[r["code"] for r in esc_reasons],
        )

    return {
        "ok": final_state != "VERIFICATION_FAILED",
        "calculation_id": calc_id,
        "timestamp": _now_iso(),
        "input_sha256": input_sha,
        "engine_versions": {
            "path_a": str(cpp_res.get("engine") or "autoca_cpp20_int128"),
            "path_b": (
                "autoca.backend.py_verifier_v2/exact_paise"
                if path_b_engine == "PY_VERIFIER_V2_DECIMAL"
                else "integration.engine.orchestrator/ASSEMBLER_FY2526"
            ),
        },
        "classification": classification,
        "case_state": final_state,
        "state_history": state_history,
        "engine_result": cpp_res,
        "verification": {
            "status": ver_status,
            "path_b_engine": path_b_engine,
            "dual_engine_matched": dual_matched,
            "fields_checked": fields_checked,
            "discrepancies": discrepancies,
            "path_b_scope_blocked": path_b_scope_blocked,
        },
        "escalation": {
            "required": ca_req,
            "tier": esc_eval.get("tier"),
            "complexity_score": esc_eval.get("complexity_score"),
            "reasons": esc_reasons,
        },
        "claims": _locked_claims(dual_engine_matched=dual_matched, mathematically_cross_checked=dual_matched),
    }
