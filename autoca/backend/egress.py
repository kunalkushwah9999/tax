"""Sensitive-data egress control, P3 masking, closed response allow-lists, and log/error scrubbing (WP C17).

Rules implemented: contrib/RELAY/MASTER_PROMPT.md section 5.9 (P1-P8, P11, P12).
Pure Python standard library; zero clear values in repr(), logs, or exception messages.
"""
from __future__ import annotations

import re
from typing import Any

# Placeholder / synthetic patterns only; scanner-safe construction.
RE_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
RE_AADHAAR = re.compile(r"\b[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}\b")
RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}\b")
RE_PHONE = re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9][0-9]{9}(?!\d)")
RE_LONG_DIGITS = re.compile(r"(?<!\d)[0-9]{9,18}(?!\d)")
RE_BEARER_TOK = re.compile(r"\bactok_[A-Za-z0-9_\-]{12,}\b")
RE_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
RE_PINCODE = re.compile(r"\b[1-9][0-9]{5}\b")
RE_INTERNAL_ID = re.compile(r"\bten_[0-9a-f]{12}\b")

IDLE_TIMEOUT_MS = 15 * 60 * 1000
ABSOLUTE_TIMEOUT_MS = 24 * 60 * 60 * 1000
STEP_UP_WINDOW_MS = 10 * 60 * 1000
REVEAL_TTL_SECONDS = 30

ALLOWED_REVEAL_FIELD_CLASSES = frozenset({"pan", "email"})

# Closed per-route response field allow-lists (P1). Unexpected keys are dropped / fail closed in tests.
USER_PUBLIC_KEYS = frozenset({"display_name", "role", "tenant_kind", "workspace_name", "email_masked", "id_masked"})
CLIENT_PUBLIC_KEYS = frozenset({"id", "display_name", "pan_masked", "category", "status", "notes", "version", "created_at", "updated_at"})
STAFF_PUBLIC_KEYS = frozenset({"id", "email_masked", "display_name", "role", "created_at"})

RESPONSE_SCHEMAS: dict[str, frozenset[str]] = {
    "auth_session": frozenset({"ok", "user", "idle_timeout_s", "step_up_active"}),
    "auth_me": frozenset({"authenticated", "user", "idle_timeout_s", "step_up_active"}),
    "client_one": frozenset({"ok", "client"}),
    "clients_page": frozenset({"items", "total", "limit", "offset"}),
    "staff_one": frozenset({"ok", "staff"}),
    "dpdp_export": frozenset({"export_kind", "exported_at", "contains_personal_data", "users", "clients", "tasks", "returns", "loss_ledger", "billing_orders", "audit_chain"}),
    "dpdp_erase": frozenset({"ok", "erased", "crypto_shredded", "erased_at"}),
    "reveal": frozenset({"ok", "field_class", "record_id", "value", "expires_in_s", "one_time"}),
    "error": frozenset({"ok", "code", "message", "request_id"}),
}

SENSITIVE_KEY_NAMES = frozenset({
    "pan", "aadhaar", "aadhar", "bank_account", "account_number", "card_number",
    "ifsc", "dob", "date_of_birth", "phone", "mobile", "address", "street",
    "email", "password", "password_hash", "salt", "dek", "dek_b64",
    "access_token", "refresh_token", "id_token", "session_id", "token_hash",
    "tenant_id", "csrf_token", "api_key", "pan_enc", "pan_raw",
})


class EgressMaskError(ValueError):
    """Raised on invalid mask inputs without echoing the clear value."""


def _digits_only(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isdigit())


def mask_pan(raw: str | None) -> str | None:
    """P3: show only the last 4 characters of a 10-char PAN (******234F)."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip().upper()
    if len(s) == 10 and s.startswith("******") and s[-4:].isalnum():
        return s
    if RE_PAN.fullmatch(s):
        return "******" + s[-4:]
    return "******"


def mask_aadhaar(raw: str | None) -> str | None:
    """P3: show only the last 4 digits of a 12-digit Aadhaar."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.startswith("********") and len(s) == 12 and s[-4:].isdigit():
        return s
    d = _digits_only(s)
    if len(d) == 12:
        return "********" + d[-4:]
    return "********"


def mask_account(raw: str | None) -> str | None:
    """P3: show only the last 4 digits of a bank account or card number."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip()
    if set(s[:-4]) == {"*"} and len(s) >= 8 and s[-4:].isdigit():
        return s
    d = _digits_only(s)
    if len(d) >= 5:
        return ("*" * max(4, len(d) - 4)) + d[-4:]
    return "****"


def mask_ifsc_with_account(ifsc: str | None, *, has_account: bool = True) -> str | None:
    """P2/P3: never expose full IFSC alongside an account; mask branch code when paired."""
    if ifsc is None or not str(ifsc).strip():
        return None
    s = str(ifsc).strip().upper()
    if not has_account:
        return s[:4] + "0******" if RE_IFSC.fullmatch(s) else "***********"
    return "***********"


def mask_phone(raw: str | None) -> str | None:
    """P3: show only the last 4 digits of a phone number."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.startswith("******") and len(s) == 10 and s[-4:].isdigit():
        return s
    d = _digits_only(s)
    if len(d) >= 10:
        return "******" + d[-4:]
    return "******"


def mask_email(raw: str | None) -> str | None:
    """P3: show first character of local part plus domain (p***@example.invalid)."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip().lower()
    if "@" not in s:
        return "***"
    local, _, domain = s.partition("@")
    if not local or not domain:
        return "***"
    first = local[0]
    if local == f"{first}***":
        return f"{first}***@{domain}"
    return f"{first}***@{domain}"


def mask_dob(raw: str | None, *, age_band: str | None = None) -> str | None:
    """P3: never expose partial DOB; return an age band label at most."""
    del raw
    if age_band in ("BELOW_60", "SENIOR", "SUPER_SENIOR", "NORMAL"):
        return age_band
    return None


def mask_address(raw: str | None, *, city: str | None = None, state: str | None = None) -> str | None:
    """P3: keep city and state only; drop street, building, and postal code."""
    del raw
    parts = [p.strip() for p in (city or "", state or "") if p and p.strip()]
    if not parts:
        return None
    return RE_PINCODE.sub("", ", ".join(parts)).strip(" ,") or None


def mask_id(raw: str | None) -> str | None:
    """P2/P3: return a short non-reversible suffix for display."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.startswith("****"):
        return s
    return "****" + s[-4:] if len(s) > 4 else "****"


def scrub_text(text: str, sentinels: tuple[str, ...] = ()) -> str:
    """Scrub sensitive patterns and explicit sentinel values from errors, logs, and audit details (P11)."""
    out = "" if text is None else str(text)
    for sent in sentinels:
        if sent and sent in out:
            out = out.replace(sent, "[REDACTED]")
    out = RE_BEARER_TOK.sub("[TOKEN_REDACTED]", out)
    out = RE_INTERNAL_ID.sub("[TENANT_REDACTED]", out)
    out = RE_EMAIL.sub(lambda m: mask_email(m.group(0)) or "[EMAIL_REDACTED]", out)
    out = RE_PAN.sub(lambda m: mask_pan(m.group(0)) or "[PAN_REDACTED]", out)
    out = RE_AADHAAR.sub(lambda m: mask_aadhaar(m.group(0)) or "[AADHAAR_REDACTED]", out)
    out = RE_PHONE.sub(lambda m: mask_phone(m.group(0)) or "[PHONE_REDACTED]", out)
    out = RE_IFSC.sub("[IFSC_REDACTED]", out)
    out = RE_LONG_DIGITS.sub("[NUM_REDACTED]", out)
    return out


def scrub_nested(value: Any, *, _depth: int = 0) -> Any:
    """Recursively mask/drop sensitive keys from nested dicts (e.g. saved return payloads in exports)."""
    if _depth > 24:
        return None
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        has_acc = any(str(k).lower() in ("bank_account", "account_number") for k in value)
        for k, v in value.items():
            kl = str(k).lower()
            if kl in ("pan", "pan_raw", "pan_enc", "employer_pan", "tan"):
                if kl == "pan":
                    cleaned["pan_masked"] = mask_pan(str(v)) if v is not None else None
                continue
            if kl in ("aadhaar", "aadhar"):
                cleaned["aadhaar_masked"] = mask_aadhaar(str(v)) if v is not None else None
                continue
            if kl in ("bank_account", "account_number", "card_number"):
                cleaned[f"{kl}_masked"] = mask_account(str(v)) if v is not None else None
                continue
            if kl == "ifsc":
                cleaned["ifsc_masked"] = mask_ifsc_with_account(str(v), has_account=has_acc) if v is not None else None
                continue
            if kl in ("phone", "mobile"):
                cleaned[f"{kl}_masked"] = mask_phone(str(v)) if v is not None else None
                continue
            if kl == "email":
                cleaned["email_masked"] = mask_email(str(v)) if v is not None else None
                continue
            if kl in ("dob", "date_of_birth"):
                continue
            if kl in ("address", "street", "postal_address"):
                continue
            if kl in ("access_token", "refresh_token", "id_token", "session_id", "password", "password_hash", "salt", "dek", "dek_b64", "token_hash", "tenant_id", "csrf_token", "api_key"):
                continue
            cleaned[k] = scrub_nested(v, _depth=_depth + 1)
        return cleaned
    if isinstance(value, list):
        return [scrub_nested(item, _depth=_depth + 1) for item in value]
    if isinstance(value, str):
        # Preserve exact numeric money strings (e.g. 9000000000.00) while scrubbing emails, PANs, Aadhaar, phones, tokens, IFSCs & tenant IDs
        if re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,2})?", value.strip()):
            return value
        s = RE_BEARER_TOK.sub("[TOKEN_REDACTED]", value)
        s = RE_INTERNAL_ID.sub("[TENANT_REDACTED]", s)
        s = RE_EMAIL.sub(lambda m: mask_email(m.group(0)) or "[EMAIL_REDACTED]", s)
        s = RE_PAN.sub(lambda m: mask_pan(m.group(0)) or "[PAN_REDACTED]", s)
        s = RE_AADHAAR.sub(lambda m: mask_aadhaar(m.group(0)) or "[AADHAAR_REDACTED]", s)
        s = RE_PHONE.sub(lambda m: mask_phone(m.group(0)) or "[PHONE_REDACTED]", s)
        s = RE_IFSC.sub("[IFSC_REDACTED]", s)
        return s
    return value


def serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    out = {
        "display_name": str(user.get("display_name") or "User"),
        "role": str(user.get("role") or "INDIVIDUAL"),
        "tenant_kind": str(user.get("tenant_kind") or "INDIVIDUAL"),
        "workspace_name": str(user.get("workspace_name") or ""),
        "email_masked": mask_email(user.get("email")),
        "id_masked": mask_id(user.get("id")),
    }
    return {k: out[k] for k in USER_PUBLIC_KEYS}


def serialize_client(cli: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": cli.get("id"),
        "display_name": cli.get("display_name"),
        "pan_masked": mask_pan(cli.get("pan_masked") or cli.get("pan")),
        "category": cli.get("category"),
        "status": cli.get("status"),
        "notes": scrub_text(str(cli.get("notes") or "")),
        "version": cli.get("version"),
        "created_at": cli.get("created_at"),
        "updated_at": cli.get("updated_at"),
    }
    return {k: out[k] for k in CLIENT_PUBLIC_KEYS if k in out and out[k] is not None or k in ("pan_masked", "notes")}


def serialize_staff(staff: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": staff.get("id"),
        "email_masked": mask_email(staff.get("email")),
        "display_name": staff.get("display_name"),
        "role": staff.get("role"),
        "created_at": staff.get("created_at"),
    }
    return {k: out[k] for k in STAFF_PUBLIC_KEYS}


def filter_response(route_key: str, data: dict[str, Any]) -> dict[str, Any]:
    """Enforce closed top-level allow-list for a named response schema."""
    allowed = RESPONSE_SCHEMAS.get(route_key)
    if allowed is None:
        raise EgressMaskError(f"Unknown response schema: {route_key!r}")
    return {k: v for k, v in data.items() if k in allowed}


def serialize_dpdp_export(raw_export: dict[str, Any]) -> dict[str, Any]:
    """Allow-listed masked DPDP export (no tenant_id, no raw email, last-4 PAN, scrubbed returns)."""
    users = [
        {
            "id_masked": mask_id(u.get("id")),
            "email_masked": mask_email(u.get("email")),
            "display_name": u.get("display_name"),
            "role": u.get("role"),
            "created_at": u.get("created_at"),
        }
        for u in (raw_export.get("users") or [])
    ]
    clients = [serialize_client(c) for c in (raw_export.get("clients") or [])]
    tasks = [
        {
            "id": t.get("id"),
            "client_id": t.get("client_id"),
            "title": scrub_text(str(t.get("title") or "")),
            "task_type": t.get("task_type"),
            "due_date": t.get("due_date"),
            "priority": t.get("priority"),
            "status": t.get("status"),
            "assigned_to": mask_id(t.get("assigned_to")) if t.get("assigned_to") else "",
            "version": t.get("version"),
            "created_at": t.get("created_at"),
            "updated_at": t.get("updated_at"),
        }
        for t in (raw_export.get("tasks") or [])
    ]
    returns = [scrub_nested(r) for r in (raw_export.get("returns") or [])]
    loss_ledger = [
        {
            "lot_id": l.get("lot_id"),
            "origin_fy": l.get("origin_fy"),
            "loss_type": l.get("loss_type"),
            "original_amount": str(l.get("original_amount") or "0.00"),
            "utilized_amount": str(l.get("utilized_amount") or "0.00"),
            "filed_within_due_date": bool(l.get("filed_within_due_date")),
            "expiry_fy_start": int(l.get("expiry_fy_start") or 0),
            "rule_section": str(l.get("rule_section") or ""),
            "created_at": l.get("created_at"),
        }
        for l in (raw_export.get("loss_ledger") or [])
    ]
    billing_orders = [
        {
            "order_id": b.get("order_id"),
            "plan_id": b.get("plan_id"),
            "billing_cycle": b.get("billing_cycle"),
            "amount_paise": int(b.get("amount_paise") or 0),
            "tax_paise": int(b.get("tax_paise") or 0),
            "total_paise": int(b.get("total_paise") or 0),
            "currency": str(b.get("currency") or "INR"),
            "status": b.get("status"),
            "provider": b.get("provider"),
            "created_at": b.get("created_at"),
            "updated_at": b.get("updated_at"),
        }
        for b in (raw_export.get("billing_orders") or [])
    ]
    return filter_response(
        "dpdp_export",
        {
            "export_kind": raw_export.get("export_kind"),
            "exported_at": raw_export.get("exported_at"),
            "contains_personal_data": True,
            "users": users,
            "clients": clients,
            "tasks": tasks,
            "returns": returns,
            "loss_ledger": loss_ledger,
            "billing_orders": billing_orders,
            "audit_chain": raw_export.get("audit_chain"),
        },
    )


def build_session_cookie(
    token: str,
    *,
    secure: bool = True,
    clear: bool = False,
    max_age_s: int = ABSOLUTE_TIMEOUT_MS // 1000,
) -> str:
    """P6 cookie builder: __Host- prefix + Secure by default (TLS mode); opt-out flag for plain HTTP."""
    name = "__Host-ac_sid" if secure else "ac_sid"
    attrs = ["Path=/", "HttpOnly", "SameSite=Strict"]
    if secure:
        attrs.append("Secure")
    if clear:
        return f"{name}=; {'; '.join(attrs)}; Max-Age=0"
    return f"{name}={token}; {'; '.join(attrs)}; Max-Age={max_age_s}"


def format_error_body(code: str, message: str, request_id: str, sentinels: tuple[str, ...] = ()) -> dict[str, Any]:
    """Build scrubbed problem response with mandatory request_id."""
    safe_msg = scrub_text(message, sentinels=sentinels)[:400]
    return filter_response(
        "error",
        {"ok": False, "code": str(code), "message": safe_msg, "request_id": str(request_id)},
    )
