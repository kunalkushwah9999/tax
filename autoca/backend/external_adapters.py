"""Unified fail-closed external integration adapters for ReduceTaxPe.

Plug-and-play credential interfaces for:
  1. CBDT ERI (live ITR filing)
  2. GSTN / GSP (live GSTR filing)
  3. TRACES / Protean FVU (TDS filing)
  4. Payment Gateway (Razorpay/etc. webhooks + billing)
  5. WhatsApp Business API (Meta WABA, consent-gated)
  6. SMTP Email (anti-phishing footer + masked logs)
  7. Cloud KMS (OCI Vault / AWS KMS / GCP KMS envelope keys)

Safety guarantees:
- Zero outbound HTTP/SMTP calls when live flags are false or credentials are absent.
- Zero secrets ever returned in status summaries, errors, or audit logs.
- Zero fabricated filing receipts, payments, messages, or approvals.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
from typing import Any, Mapping

from .saas_billing import verify_webhook_event


def _is_real(env: Mapping[str, str], key: str) -> bool:
    val = str(env.get(key) or "").strip()
    if not val:
        return False
    up = val.upper()
    if "REPLACE_" in up or "PLACEHOLDER" in up or ".INVALID" in up:
        return False
    return True


def _flag(env: Mapping[str, str], key: str) -> bool:
    return str(env.get(key) or "false").strip().lower() == "true"


def _mask_email(addr: str) -> str:
    local, sep, dom = str(addr or "").strip().partition("@")
    return (local[:1] + "***@" + dom) if (sep and dom) else "***"


@dataclass(frozen=True)
class AdapterSpec:
    name: str
    live_flag: str
    required_vars: tuple[str, ...]
    external_gate: str


ADAPTER_SPECS: tuple[AdapterSpec, ...] = (
    AdapterSpec("CBDT_ERI", "LIVE_FILING_ENABLED", ("CBDT_ERI_LICENSE_ID", "CBDT_ERI_API_BASE_URL", "CBDT_ERI_CERT_PATH"), "H-2 / CMP-18"),
    AdapterSpec("GSTN_GSP", "LIVE_GST_FILING_ENABLED", ("GSP_PROVIDER", "GSP_CLIENT_ID", "GSP_CLIENT_SECRET", "GSP_BASE_URL"), "H-2 / CMP-18"),
    AdapterSpec("TRACES_FVU", "LIVE_TDS_FILING_ENABLED", ("TRACES_TAN", "TRACES_USER", "TRACES_API_KEY"), "H-2 / CMP-18"),
    AdapterSpec("PAYMENT_GATEWAY", "LIVE_PAYMENTS_ENABLED", ("PG_PROVIDER", "PG_KEY_ID", "PG_KEY_SECRET", "PG_WEBHOOK_SECRET"), "CMP-23"),
    AdapterSpec("WHATSAPP_WABA", "WHATSAPP_ENABLED", ("WABA_PHONE_NUMBER_ID", "WABA_TOKEN", "WABA_TEMPLATE_LANG"), "CMP-23"),
    AdapterSpec("SMTP_EMAIL", "SMTP_ENABLED", ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"), "CMP-23"),
    AdapterSpec("CLOUD_KMS", "CLOUD_KMS_ENABLED", ("KMS_PROVIDER", "KMS_KEY_URI"), "H-5 / CMP-20"),
)


def _check_spec(spec: AdapterSpec, env: Mapping[str, str]) -> dict[str, Any]:
    missing = [k for k in spec.required_vars if not _is_real(env, k)]
    live = _flag(env, spec.live_flag)
    configured = len(missing) == 0
    if not configured:
        status = "CREDENTIALS_REQUIRED"
    elif not live:
        status = "CONFIGURED_STANDBY_FLAG_OFF"
    else:
        status = "CONFIGURED_NOT_LIVE_TESTED"
    return {
        "name": spec.name,
        "external_gate": spec.external_gate,
        "live_flag": spec.live_flag,
        "live_enabled": live,
        "configured": configured,
        "missing_env_vars": missing,
        "status": status,
        "outbound_network_verified": False,
    }


def integrations_readiness(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Zero-secret readiness summary across all 7 external adapters."""
    src = os.environ if env is None else env
    items = [_check_spec(s, src) for s in ADAPTER_SPECS]
    ready_count = sum(1 for it in items if it["configured"])
    return {
        "total_adapters": len(items),
        "credentials_configured": ready_count,
        "credentials_missing": len(items) - ready_count,
        "production_verified": False,
        "adapters": items,
        "claims": {
            "live_filing_verified": False,
            "live_payments_verified": False,
            "cloud_kms_verified": False,
            "whatsapp_verified": False,
        },
    }


def _gate_result(spec_name: str, env: Mapping[str, str], *, action: str) -> dict[str, Any] | None:
    spec = next(s for s in ADAPTER_SPECS if s.name == spec_name)
    st = _check_spec(spec, env)
    if not st["configured"]:
        return {
            "ok": False,
            "code": "CREDENTIALS_REQUIRED",
            "adapter": spec_name,
            "action": action,
            "missing_env_vars": st["missing_env_vars"],
            "external_call_made": False,
        }
    if not st["live_enabled"]:
        return {
            "ok": False,
            "code": "LIVE_FLAG_DISABLED",
            "adapter": spec_name,
            "action": action,
            "live_flag": spec.live_flag,
            "external_call_made": False,
        }
    return None


def submit_itr_via_cbdt_eri(draft_payload: dict[str, Any], env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    if not isinstance(draft_payload, dict) or not draft_payload:
        return {"ok": False, "code": "INVALID_DRAFT_PAYLOAD", "external_call_made": False}
    blocked = _gate_result("CBDT_ERI", src, action="SUBMIT_ITR")
    if blocked:
        return blocked
    return {
        "ok": False,
        "code": "HTTP_TRANSPORT_PENDING_OFFICIAL_ERI_SPEC",
        "adapter": "CBDT_ERI",
        "external_call_made": False,
        "note": "Attach signed CBDT ERI transport client after H-2 onboarding & schema pinning.",
    }


def submit_gstr_via_gsp(return_type: str, gstin: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    rt = str(return_type or "").strip().upper()
    if rt not in ("GSTR1", "GSTR3B", "GSTR9"):
        return {"ok": False, "code": "UNSUPPORTED_GSTR_TYPE", "external_call_made": False}
    if not isinstance(gstin, str) or len(gstin.strip()) != 15:
        return {"ok": False, "code": "INVALID_GSTIN_LENGTH", "external_call_made": False}
    blocked = _gate_result("GSTN_GSP", src, action=f"FILE_{rt}")
    if blocked:
        return blocked
    return {
        "ok": False,
        "code": "HTTP_TRANSPORT_PENDING_GSP_SANDBOX",
        "adapter": "GSTN_GSP",
        "external_call_made": False,
    }


def submit_tds_via_traces(workpaper_sha256: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    sha = str(workpaper_sha256 or "").strip().lower()
    if len(sha) != 64 or not all(ch in "0123456789abcdef" for ch in sha):
        return {"ok": False, "code": "INVALID_WORKPAPER_SHA256", "external_call_made": False}
    blocked = _gate_result("TRACES_FVU", src, action="UPLOAD_TDS_FVU")
    if blocked:
        return blocked
    return {
        "ok": False,
        "code": "HTTP_TRANSPORT_PENDING_PROTEAN_FVU",
        "adapter": "TRACES_FVU",
        "external_call_made": False,
    }


def handle_pg_webhook(raw_payload: bytes, signature_hex: str, seen_events: set[str], env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    blocked = _gate_result("PAYMENT_GATEWAY", src, action="HANDLE_WEBHOOK")
    if blocked:
        return blocked
    secret = str(src.get("PG_WEBHOOK_SECRET") or "").encode("utf-8")
    res = verify_webhook_event(secret, raw_payload, signature_hex, seen_events)
    return {**res, "adapter": "PAYMENT_GATEWAY", "external_call_made": False}


def send_whatsapp_alert(to_phone: str, template_id: str, *, consent_granted: bool, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    if consent_granted is not True:
        return {"ok": False, "code": "EXPLICIT_CONSENT_REQUIRED", "external_call_made": False}
    if not str(template_id or "").strip():
        return {"ok": False, "code": "TEMPLATE_ID_REQUIRED", "external_call_made": False}
    digits = "".join(ch for ch in str(to_phone or "") if ch.isdigit())
    if len(digits) < 10 or len(digits) > 15:
        return {"ok": False, "code": "INVALID_PHONE", "external_call_made": False}
    blocked = _gate_result("WHATSAPP_WABA", src, action="SEND_TEMPLATE")
    if blocked:
        return blocked
    return {
        "ok": False,
        "code": "HTTP_TRANSPORT_PENDING_META_WABA_APPROVAL",
        "adapter": "WHATSAPP_WABA",
        "to_masked": f"***{digits[-4:]}",
        "external_call_made": False,
    }


def send_smtp_notice(to_email: str, subject: str, *, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    if "@" not in str(to_email or "") or not str(subject or "").strip():
        return {"ok": False, "code": "INVALID_EMAIL_OR_SUBJECT", "external_call_made": False}
    blocked = _gate_result("SMTP_EMAIL", src, action="SEND_EMAIL")
    if blocked:
        return {**blocked, "to_masked": _mask_email(to_email)}
    return {
        "ok": False,
        "code": "SMTP_TRANSPORT_PENDING_HOST_VERIFY",
        "adapter": "SMTP_EMAIL",
        "to_masked": _mask_email(to_email),
        "external_call_made": False,
    }


def verify_cloud_kms_uri(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    blocked = _gate_result("CLOUD_KMS", src, action="WRAP_KEK")
    if blocked:
        return blocked
    prov = str(src.get("KMS_PROVIDER") or "").strip().upper()
    uri = str(src.get("KMS_KEY_URI") or "").strip()
    valid_prefixes = {
        "OCI_VAULT": "ocid1.key.",
        "AWS_KMS": "arn:aws:kms:",
        "GCP_KMS": "projects/",
    }
    pref = valid_prefixes.get(prov)
    if pref is None or not uri.startswith(pref):
        return {"ok": False, "code": "INVALID_KMS_PROVIDER_OR_URI", "adapter": "CLOUD_KMS", "external_call_made": False}
    return {
        "ok": False,
        "code": "KMS_SDK_TRANSPORT_PENDING_CLOUD_AUTH",
        "adapter": "CLOUD_KMS",
        "provider": prov,
        "uri_digest": hashlib.sha256(uri.encode("utf-8")).hexdigest()[:16],
        "external_call_made": False,
    }
