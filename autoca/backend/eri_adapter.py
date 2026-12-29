"""AutoCA v7 ERI Filing Adapter Interface & Deterministic ITR-1/2/3/4 Pre-Flight Validator."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import re
import secrets
from typing import Any, Protocol

RE_PAN = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z]$")
RE_IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
SYNTH_SANDBOX_PANS = {"ABCDE1234F", "AAAAA0000A", "ZZZZZ9999Z", "ZZZZZ0000Z"}
SUPPORTED_DRAFT_PERIODS = frozenset({"FY2025-26", "TY2026-27"})
SUPPORTED_DRAFT_FORMS = frozenset({
    "ITR-1",
    "ITR-1 (Sahaj)",
    "ITR-2",
    "ITR-3",
    "ITR-4",
    "ITR-4 (Sugam)",
})
_DRAFT_TOP_KEYS = frozenset({
    "schema_status",
    "warning",
    "claims",
    "meta",
    "PartA_GEN1",
    "Schedule_S",
    "Schedule_HP",
    "Schedule_BP",
    "Schedule_CG",
    "Schedule_OS",
    "Schedule_VIA",
    "PartB_TI",
    "PartB_TTI",
})
_DRAFT_SECTION_MONEY_KEYS: dict[str, frozenset[str]] = {
    "Schedule_S": frozenset({"gross_salary", "perquisites_17_2", "hra_exempt_10_13A", "standard_deduction_16_ia", "professional_tax_16_iii", "net_salary"}),
    "Schedule_HP": frozenset({"hp_net_raw", "hp_taxable", "hp_loss_cf_out"}),
    "Schedule_BP": frozenset({"presumptive_44AD", "presumptive_44ADA", "regular_and_fno_net", "speculative_net"}),
    "Schedule_CG": frozenset({"stcg_normal", "stcg_111A_20pct", "ltcg_112A_gross", "ltcg_112A_taxable_above_1_25L", "ltcg_112_no_index_12_5pct", "ltcg_112_indexed_20pct", "vda_115BBH_30pct", "stcl_cf_out", "ltcl_cf_out"}),
    "Schedule_OS": frozenset({"other_sources_normal", "dividends_15pct_sc_cap", "family_pension_deduction", "winnings_115BB_30pct", "online_games_115BBJ_30pct"}),
    "PartB_TI": frozenset({"gross_total_income", "chapter_via_deductions", "total_income_rounded_288A"}),
    "PartB_TTI": frozenset({"slab_tax", "special_rate_tax", "rebate_87A", "marginal_relief_87A", "surcharge", "cess_4pct", "total_tax_288B", "interest_234A", "interest_234B", "interest_234C", "fee_234F", "refund_interest_244A", "taxes_paid", "net_tax_payable", "refund_due"}),
}
_SCHEDULE_BP_BOOL_KEYS = frozenset({"audit_44AB_required", "form_10IEA_required"})
_DRAFT_CLAIMS_FALSE = {"approved": False, "filing_ready": False, "official_utility_verified": False}
_MONEY_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?$")


def _strict_bool(v: Any) -> bool:
    return v is True


def _d_strict(v: Any) -> Decimal | None:
    if v in (None, ""):
        return None
    try:
        d = Decimal(str(v))
        return d if d.is_finite() else None
    except Exception:
        return None


def validate_itr_preflight(
    req: dict[str, Any],
    bundle: dict[str, Any],
    filing_meta: dict[str, Any] | None = None,
    *,
    allow_synthetic_pan: bool = False,
) -> dict[str, Any]:
    """Run strict deterministic pre-flight rules prior to any electronic return transmission."""
    meta = filing_meta or {}
    eng = bundle.get("engine_result") or {}
    cheaper = eng.get("comparison", {}).get("cheaper_regime")
    reg_key = "OLD" if cheaper == "OLD" else "NEW"
    r = (eng.get("by_regime") or {}).get(reg_key) or {}
    esc = bundle.get("ca_escalation") or {}

    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    pan = str(meta.get("pan") or "").strip().upper()
    if RE_PAN.fullmatch(pan):
        pass
    elif allow_synthetic_pan and pan in SYNTH_SANDBOX_PANS:
        warnings.append({"code": "SYNTHETIC_PLACEHOLDER_PAN", "message": "Using repo synthetic placeholder PAN — accepted for offline sandbox only, rejected in live e-filing."})
    else:
        blockers.append({"code": "INVALID_PAN", "message": "Valid 10-character PAN (entity code [ABCFGHLJPT]) required before e-filing."})

    if not _strict_bool(meta.get("aadhaar_linked")):
        blockers.append({"code": "AADHAAR_PAN_LINK", "message": "PAN-Aadhaar linkage confirmation is mandatory (Rule 114AAA)."})

    ifsc = str(meta.get("bank_ifsc") or "").strip().upper()
    acct = str(meta.get("bank_account") or "").strip()
    if not RE_IFSC.fullmatch(ifsc):
        blockers.append({"code": "INVALID_IFSC", "message": "Valid 11-character bank IFSC required (e.g. SBIN0001234)."})
    if not (acct.isascii() and acct.isdigit() and 6 <= len(acct) <= 20):
        blockers.append({"code": "INVALID_BANK_ACCOUNT", "message": "Bank account number must be 6–20 digits for refund pre-validation."})

    # Exact s.288A & s.288B rounding-to-nearest-10 invariants (fail closed on missing/corrupt fields!)
    ti = _d_strict(r.get("total_income_rounded"))
    tt = _d_strict(r.get("total_tax"))
    if ti is None or ti < 0 or ti % 10 != 0:
        blockers.append({"code": "S288A_ROUNDING", "message": f"Total income {r.get('total_income_rounded')} missing, negative, or not rounded to multiple of ₹10 u/s 288A."})
    if tt is None or tt < 0 or tt % 10 != 0:
        blockers.append({"code": "S288B_ROUNDING", "message": f"Total tax {r.get('total_tax')} missing, negative, or not rounded to multiple of ₹10 u/s 288B."})

    # Statutory form blockers (strict boolean True only — string "false" NEVER bypasses!)
    if r.get("audit_44ab_required") and not _strict_bool(meta.get("form_3cd_filed")):
        blockers.append({"code": "FORM_3CD_MISSING", "message": "Tax audit u/s 44AB triggered — upload CA-signed Form 3CA/3CB-3CD with UDIN first."})
    if r.get("form_10iea_required") and reg_key == "OLD":
        if eng.get("filing_type") == "BELATED":
            blockers.append({"code": "FORM_10IEA_BELATED_INVALID", "message": "Form 10-IEA cannot opt into OLD regime on a belated return u/s 139(4) — must file within s.139(1) due date."})
        elif not _strict_bool(meta.get("form_10iea_filed")):
            blockers.append({"code": "FORM_10IEA_MISSING", "message": "Business/profession opting OLD regime requires Form 10-IEA filed on or before s.139(1) due date."})
    cr = req.get("credits") or {}
    for cfield, fkey, code, msg in (
        ("relief_89_1", "form_10e_filed", "FORM_10E_MISSING", "Arrears relief u/s 89(1) requires Form 10E filed online prior to ITR."),
        ("ftc_form67", "form_67_filed", "FORM_67_MISSING", "Foreign Tax Credit (s.90/91) requires Form 67 filed online."),
    ):
        raw_cv = cr.get(cfield)
        if raw_cv in (None, ""):
            continue
        parsed_cv = _d_strict(raw_cv)
        if parsed_cv is None or isinstance(raw_cv, bool):
            blockers.append({"code": "INVALID_CREDIT_VALUE", "message": f"Credit field {cfield} must be a valid finite decimal amount (no commas)."})
        elif parsed_cv > 0 and not _strict_bool(meta.get(fkey)):
            blockers.append({"code": code, "message": msg})
    if esc.get("ca_required"):
        blockers.append({"code": "HUMAN_CA_ESCALATION", "message": "Case triggered 0.001% CA escalation gate — obtain practicing CA sign-off before submitting."})

    period_val = str(eng.get("period") or "FY2025-26")
    itr_form_val = str(eng.get("itr_form") or "ITR-1")
    if period_val not in SUPPORTED_DRAFT_PERIODS:
        blockers.append({"code": "UNSUPPORTED_PERIOD_SCHEMA", "message": f"Period {period_val!r} has no supported draft ITR schema mapping."})
    if itr_form_val not in SUPPORTED_DRAFT_FORMS:
        blockers.append({"code": "UNSUPPORTED_ITR_FORM", "message": f"Form {itr_form_val!r} is outside supported draft ITR-1..4 scope."})

    if eng.get("filing_type") == "BELATED":
        warnings.append({"code": "BELATED_139_4", "message": "Belated return u/s 139(4): verify loss carry-forward & regime restrictions."})
    warnings.append({"code": "UNAPPROVED_ENGINE", "message": "Official CBDT ERI utility schema verification & practicing CA golden-case sign-off are still pending."})
    warnings.append({"code": "OFFICIAL_CBDT_SCHEMA_MISSING", "message": f"Official CBDT Schema.zip checksum for {period_val} ({itr_form_val}) is not pinned in this repo; live e-filing disabled."})

    ready_for_sandbox = len(blockers) == 0
    return {
        "preflight_ok_for_sandbox": ready_for_sandbox,
        "itr_form": itr_form_val,
        "period": period_val,
        "regime_mapped": reg_key,
        "blockers": blockers,
        "warnings": warnings,
        "claims": {
            "official_cbdt_schema": False,
            "filing_ready": False,
            "approved": False,
            "eri_licensed": False,
        },
    }


def validate_draft_itr_schedule_schema(doc: Any) -> dict[str, Any]:
    """Fail-closed validator for TaxDesk internal DRAFT_NOT_OFFICIAL_ITD_SCHEMA payloads."""
    errors: list[dict[str, str]] = []
    if not isinstance(doc, dict):
        return {
            "valid": False,
            "schema_checked": "TAXDESK_INTERNAL_DRAFT_V1",
            "errors": [{"path": "$", "code": "NOT_OBJECT", "message": "Draft ITR payload must be a JSON object."}],
            "claims": {"official_cbdt_schema": False, "filing_ready": False, "approved": False, "eri_licensed": False},
        }
    actual_keys = set(doc.keys())
    for miss in sorted(_DRAFT_TOP_KEYS - actual_keys):
        errors.append({"path": miss, "code": "MISSING_KEY", "message": f"Missing required top-level key {miss!r}."})
    for extra in sorted(actual_keys - _DRAFT_TOP_KEYS):
        errors.append({"path": extra, "code": "EXTRA_KEY", "message": f"Unexpected top-level key {extra!r}."})

    if doc.get("schema_status") != "DRAFT_NOT_OFFICIAL_ITD_SCHEMA":
        errors.append({"path": "schema_status", "code": "INVALID_SCHEMA_STATUS", "message": "schema_status must stay DRAFT_NOT_OFFICIAL_ITD_SCHEMA."})
    if not isinstance(doc.get("warning"), str) or not doc["warning"].strip():
        errors.append({"path": "warning", "code": "MISSING_WARNING", "message": "Non-empty draft warning banner required."})

    claims = doc.get("claims")
    if not isinstance(claims, dict) or set(claims.keys()) != set(_DRAFT_CLAIMS_FALSE.keys()) or any(claims.get(k) is not False for k in _DRAFT_CLAIMS_FALSE):
        errors.append({"path": "claims", "code": "CLAIMS_TAMPERED", "message": "Draft claims flags must exist and stay strictly false."})

    meta = doc.get("meta")
    if not isinstance(meta, dict):
        errors.append({"path": "meta", "code": "NOT_OBJECT", "message": "meta must be an object."})
    else:
        if meta.get("period") not in SUPPORTED_DRAFT_PERIODS:
            errors.append({"path": "meta.period", "code": "UNSUPPORTED_PERIOD_SCHEMA", "message": f"Unsupported period {meta.get('period')!r}."})
        if meta.get("recommended_form") not in SUPPORTED_DRAFT_FORMS:
            errors.append({"path": "meta.recommended_form", "code": "UNSUPPORTED_ITR_FORM", "message": f"Unsupported ITR form {meta.get('recommended_form')!r}."})
        if meta.get("regime_mapped") not in ("NEW", "OLD"):
            errors.append({"path": "meta.regime_mapped", "code": "INVALID_REGIME", "message": "regime_mapped must be NEW or OLD."})

    for sec, money_keys in _DRAFT_SECTION_MONEY_KEYS.items():
        obj = doc.get(sec)
        if not isinstance(obj, dict):
            if sec in doc:
                errors.append({"path": sec, "code": "NOT_OBJECT", "message": f"{sec} must be an object."})
            continue
        allowed = money_keys | (_SCHEDULE_BP_BOOL_KEYS if sec == "Schedule_BP" else frozenset())
        for mk in sorted(allowed - set(obj.keys())):
            errors.append({"path": f"{sec}.{mk}", "code": "MISSING_KEY", "message": f"Missing field {mk!r}."})
        for ek in sorted(set(obj.keys()) - allowed):
            errors.append({"path": f"{sec}.{ek}", "code": "EXTRA_KEY", "message": f"Unexpected field {ek!r}."})
        for mk in sorted(money_keys & set(obj.keys())):
            val = obj[mk]
            if val is None:
                continue
            if isinstance(val, bool) or not isinstance(val, str) or not _MONEY_RE.fullmatch(val):
                errors.append({"path": f"{sec}.{mk}", "code": "INVALID_MONEY", "message": f"Invalid decimal string {val!r}."})
        if sec == "Schedule_BP":
            for bk in sorted(_SCHEDULE_BP_BOOL_KEYS & set(obj.keys())):
                if obj[bk] is not None and not isinstance(obj[bk], bool):
                    errors.append({"path": f"{sec}.{bk}", "code": "INVALID_BOOL", "message": f"{bk!r} must be a boolean or null."})

    ti = (doc.get("PartB_TI") or {}).get("total_income_rounded_288A") if isinstance(doc.get("PartB_TI"), dict) else None
    tt = (doc.get("PartB_TTI") or {}).get("total_tax_288B") if isinstance(doc.get("PartB_TTI"), dict) else None
    for path_lbl, val, code in (
        ("PartB_TI.total_income_rounded_288A", ti, "S288A_ROUNDING"),
        ("PartB_TTI.total_tax_288B", tt, "S288B_ROUNDING"),
    ):
        parsed = _d_strict(val) if isinstance(val, str) else None
        if parsed is None or parsed < 0 or parsed % 10 != 0:
            errors.append({"path": path_lbl, "code": code, "message": f"{path_lbl} must be a non-negative multiple of 10."})

    via = doc.get("Schedule_VIA")
    if via is not None and not isinstance(via, dict):
        errors.append({"path": "Schedule_VIA", "code": "NOT_OBJECT", "message": "Schedule_VIA must be an object."})
    elif isinstance(via, dict):
        for dk, dv in sorted(via.items()):
            if dv is not None and (isinstance(dv, bool) or not isinstance(dv, str) or not _MONEY_RE.fullmatch(dv)):
                errors.append({"path": f"Schedule_VIA.{dk}", "code": "INVALID_MONEY", "message": f"Invalid deduction value {dv!r}."})

    return {
        "valid": len(errors) == 0,
        "schema_checked": "TAXDESK_INTERNAL_DRAFT_V1",
        "errors": errors,
        "claims": {"official_cbdt_schema": False, "filing_ready": False, "approved": False, "eri_licensed": False},
    }


class EriProvider(Protocol):
    """Protocol for future licensed CBDT e-Return Intermediary (ERI) API adapters."""

    def submit_draft(self, itr_schedule_json: dict[str, Any], preflight: dict[str, Any]) -> dict[str, Any]: ...
    def poll_status(self, ack_ref: str) -> dict[str, Any]: ...


class MockEriSandbox:
    """Offline mock ERI adapter for end-to-end integration tests (NEVER contacts incometax.gov.in)."""

    def __init__(self, max_records: int = 1000) -> None:
        import threading
        self._lock = threading.Lock()
        self._max_records = max(10, max_records)
        self._records: dict[str, dict[str, Any]] = {}

    def submit_draft(self, itr_schedule_json: dict[str, Any], preflight: dict[str, Any]) -> dict[str, Any]:
        if not preflight.get("preflight_ok_for_sandbox"):
            return {
                "accepted": False,
                "mode": "SANDBOX_NOT_OFFICIAL_CBDT",
                "status": "PREFLIGHT_BLOCKED",
                "blockers": preflight.get("blockers", []),
            }
        schema_chk = validate_draft_itr_schedule_schema(itr_schedule_json)
        if not schema_chk["valid"]:
            return {
                "accepted": False,
                "mode": "SANDBOX_NOT_OFFICIAL_CBDT",
                "status": "SCHEMA_VALIDATION_FAILED",
                "schema_errors": schema_chk["errors"],
                "official_filing": False,
            }
        digest = hashlib.sha256(json.dumps(itr_schedule_json, sort_keys=True).encode("utf-8")).hexdigest()
        ack = f"MOCK-ERI-{secrets.token_hex(6).upper()}"
        rec = {
            "accepted": True,
            "mode": "SANDBOX_NOT_OFFICIAL_CBDT",
            "status": "SANDBOX_RECEIVED_PENDING_EVERIFY",
            "ack_ref": ack,
            "payload_sha256": digest,
            "official_filing": False,
        }
        with self._lock:
            if len(self._records) >= self._max_records:
                self._records.pop(next(iter(self._records)), None)
            self._records[ack] = rec
        return rec

    def poll_status(self, ack_ref: str) -> dict[str, Any]:
        with self._lock:
            rec = self._records.get(ack_ref)
        if rec is None:
            return {"found": False, "mode": "SANDBOX_NOT_OFFICIAL_CBDT", "status": "NOT_FOUND"}
        return {"found": True, **rec}
