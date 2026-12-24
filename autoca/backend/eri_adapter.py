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


def _d(v: Any) -> Decimal:
    try:
        return Decimal(str(v if v not in (None, "") else "0.00"))
    except Exception:
        return Decimal("0.00")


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
    if ti is None or ti % 10 != 0:
        blockers.append({"code": "S288A_ROUNDING", "message": f"Total income {r.get('total_income_rounded')} missing or not rounded to multiple of ₹10 u/s 288A."})
    if tt is None or tt % 10 != 0:
        blockers.append({"code": "S288B_ROUNDING", "message": f"Total tax {r.get('total_tax')} missing or not rounded to multiple of ₹10 u/s 288B."})

    # Statutory form blockers (strict boolean True only — string "false" NEVER bypasses!)
    if r.get("audit_44ab_required") and not _strict_bool(meta.get("form_3cd_filed")):
        blockers.append({"code": "FORM_3CD_MISSING", "message": "Tax audit u/s 44AB triggered — upload CA-signed Form 3CA/3CB-3CD with UDIN first."})
    if r.get("form_10iea_required") and reg_key == "OLD" and not _strict_bool(meta.get("form_10iea_filed")):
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

    if eng.get("filing_type") == "BELATED":
        warnings.append({"code": "BELATED_139_4", "message": "Belated return u/s 139(4): verify loss carry-forward & regime restrictions."})
    warnings.append({"code": "UNAPPROVED_ENGINE", "message": "Official CBDT ERI utility schema verification & practicing CA golden-case sign-off are still pending."})

    ready_for_sandbox = len(blockers) == 0
    return {
        "preflight_ok_for_sandbox": ready_for_sandbox,
        "itr_form": eng.get("itr_form", "ITR-1"),
        "period": eng.get("period", "FY2025-26"),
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
