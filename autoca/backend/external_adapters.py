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
import base64
from email.message import EmailMessage
import hashlib
import hmac
import json
import os
import re
import smtplib
import ssl
from typing import Any, Callable, Mapping
import urllib.error
import urllib.request

from .saas_billing import verify_webhook_event

ANTI_PHISHING_FOOTER_EN = "ReduceTaxPe will never ask for your e-filing password or OTP over phone or chat."
ANTI_PHISHING_FOOTER_HI = "ReduceTaxPe kabhi bhi phone ya chat par aapka e-filing password ya OTP nahi maangega."


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        return None


def _has_crlf(value: str) -> bool:
    return "\r" in value or "\n" in value or "\x00" in value


def _default_https_post(
    url: str,
    *,
    headers: Mapping[str, str],
    body: bytes,
    timeout_s: float = 10.0,  # not money
    opener: Callable[..., Any] | None = None,
) -> tuple[int, bytes]:
    if not url.startswith("https://"):
        raise ValueError("HTTPS_REQUIRED")
    req = urllib.request.Request(url, data=body, method="POST", headers=dict(headers))
    if opener is not None:
        return opener(req, timeout_s)
    built = urllib.request.build_opener(_NoRedirectHandler())
    with built.open(req, timeout=timeout_s) as resp:
        return int(resp.status), resp.read(65536)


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
    base_url = str(src["CBDT_ERI_API_BASE_URL"]).strip()
    if not base_url.startswith("https://") or _has_crlf(base_url):
        return {"ok": False, "code": "HTTPS_REQUIRED", "adapter": "CBDT_ERI", "external_call_made": False}
    cert_path = str(src["CBDT_ERI_CERT_PATH"]).strip()
    if ".." in cert_path or _has_crlf(cert_path) or not os.path.isfile(cert_path):
        return {"ok": False, "code": "CERT_FILE_MISSING", "adapter": "CBDT_ERI", "external_call_made": False}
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
    gsp_url = str(src["GSP_BASE_URL"]).strip()
    if not gsp_url.startswith("https://") or _has_crlf(gsp_url):
        return {"ok": False, "code": "HTTPS_REQUIRED", "adapter": "GSTN_GSP", "external_call_made": False}
    return {
        "ok": False,
        "code": "HTTP_TRANSPORT_PENDING_GSP_SANDBOX",
        "adapter": "GSTN_GSP",
        "external_call_made": False,
    }


_TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")


def submit_tds_via_traces(workpaper_sha256: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    src = os.environ if env is None else env
    sha = str(workpaper_sha256 or "").strip().lower()
    if len(sha) != 64 or not all(ch in "0123456789abcdef" for ch in sha):
        return {"ok": False, "code": "INVALID_WORKPAPER_SHA256", "external_call_made": False}
    blocked = _gate_result("TRACES_FVU", src, action="UPLOAD_TDS_FVU")
    if blocked:
        return blocked
    tan = str(src["TRACES_TAN"]).strip().upper()
    if not _TAN_RE.match(tan):
        return {"ok": False, "code": "INVALID_TAN_FORMAT", "adapter": "TRACES_FVU", "external_call_made": False}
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


def verify_razorpay_payment_signature(
    order_id: str,
    payment_id: str,
    signature_hex: str,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    src = os.environ if env is None else env
    blocked = _gate_result("PAYMENT_GATEWAY", src, action="VERIFY_PAYMENT_SIGNATURE")
    if blocked:
        return blocked
    oid = str(order_id or "").strip()
    pid = str(payment_id or "").strip()
    sig = str(signature_hex or "").strip().lower()
    if not oid or not pid or "|" in oid or "|" in pid or len(sig) != 64:
        return {"ok": False, "code": "INVALID_SIGNATURE_INPUT", "adapter": "PAYMENT_GATEWAY", "external_call_made": False}
    key_sec = str(src.get("PG_KEY_SECRET") or "").encode("utf-8")
    expected = hmac.new(key_sec, f"{oid}|{pid}".encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return {"ok": False, "code": "INVALID_PAYMENT_SIGNATURE", "adapter": "PAYMENT_GATEWAY", "external_call_made": False}
    return {"ok": True, "code": "PAYMENT_SIGNATURE_VERIFIED", "adapter": "PAYMENT_GATEWAY", "external_call_made": False}


def create_pg_order(
    amount_paise: int,
    receipt: str,
    *,
    currency: str = "INR",
    env: Mapping[str, str] | None = None,
    http_opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    src = os.environ if env is None else env
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise < 100:
        return {"ok": False, "code": "INVALID_AMOUNT_PAISE", "external_call_made": False}
    cur = str(currency or "").strip().upper()
    rcpt = str(receipt or "").strip()
    if cur != "INR" or not rcpt or len(rcpt) > 40 or _has_crlf(rcpt):
        return {"ok": False, "code": "INVALID_ORDER_PARAMS", "external_call_made": False}
    blocked = _gate_result("PAYMENT_GATEWAY", src, action="CREATE_ORDER")
    if blocked:
        return blocked
    if str(src.get("PG_PROVIDER") or "").strip().lower() != "razorpay":
        return {"ok": False, "code": "UNSUPPORTED_PG_PROVIDER", "adapter": "PAYMENT_GATEWAY", "external_call_made": False}
    creds = f"{src['PG_KEY_ID'].strip()}:{src['PG_KEY_SECRET'].strip()}".encode("utf-8")
    auth = "Basic " + base64.b64encode(creds).decode("ascii")
    payload = json.dumps({"amount": amount_paise, "currency": "INR", "receipt": rcpt}).encode("utf-8")
    try:
        status, raw = _default_https_post(
            "https://api.razorpay.com/v1/orders",
            headers={"Authorization": auth, "Content-Type": "application/json"},
            body=payload,
            opener=http_opener,
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return {"ok": False, "code": "PG_TRANSPORT_ERROR", "adapter": "PAYMENT_GATEWAY", "external_call_made": True}
    if status < 200 or status >= 300:
        return {"ok": False, "code": "PG_HTTP_ERROR", "http_status": status, "adapter": "PAYMENT_GATEWAY", "external_call_made": True}
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        return {"ok": False, "code": "PG_INVALID_RESPONSE", "adapter": "PAYMENT_GATEWAY", "external_call_made": True}
    return {
        "ok": bool(data.get("id")),
        "code": "ORDER_CREATED" if data.get("id") else "PG_MISSING_ORDER_ID",
        "adapter": "PAYMENT_GATEWAY",
        "order_id": str(data.get("id") or ""),
        "amount_paise": amount_paise,
        "external_call_made": True,
    }


def send_whatsapp_alert(
    to_phone: str,
    template_id: str,
    *,
    consent_granted: bool,
    env: Mapping[str, str] | None = None,
    http_opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    src = os.environ if env is None else env
    if consent_granted is not True:
        return {"ok": False, "code": "EXPLICIT_CONSENT_REQUIRED", "external_call_made": False}
    tpl = str(template_id or "").strip()
    if not tpl or _has_crlf(tpl):
        return {"ok": False, "code": "TEMPLATE_ID_REQUIRED", "external_call_made": False}
    digits = "".join(ch for ch in str(to_phone or "") if ch.isdigit())
    if len(digits) < 10 or len(digits) > 15:
        return {"ok": False, "code": "INVALID_PHONE", "external_call_made": False}
    blocked = _gate_result("WHATSAPP_WABA", src, action="SEND_TEMPLATE")
    if blocked:
        return blocked
    phone_id = str(src["WABA_PHONE_NUMBER_ID"]).strip()
    if not phone_id.isdigit():
        return {"ok": False, "code": "INVALID_WABA_PHONE_ID", "adapter": "WHATSAPP_WABA", "external_call_made": False}
    lang = str(src["WABA_TEMPLATE_LANG"]).strip() or "en"
    payload = json.dumps({
        "messaging_product": "whatsapp",
        "to": digits,
        "type": "template",
        "template": {"name": tpl, "language": {"code": lang}},
    }).encode("utf-8")
    try:
        status, raw = _default_https_post(
            f"https://graph.facebook.com/v21.0/{phone_id}/messages",
            headers={
                "Authorization": f"Bearer {src['WABA_TOKEN'].strip()}",
                "Content-Type": "application/json",
            },
            body=payload,
            opener=http_opener,
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return {"ok": False, "code": "WABA_TRANSPORT_ERROR", "adapter": "WHATSAPP_WABA", "to_masked": f"***{digits[-4:]}", "external_call_made": True}
    if status < 200 or status >= 300:
        return {"ok": False, "code": "WABA_HTTP_ERROR", "http_status": status, "adapter": "WHATSAPP_WABA", "to_masked": f"***{digits[-4:]}", "external_call_made": True}
    msg_id = ""
    try:
        parsed = json.loads(raw.decode("utf-8"))
        msgs = parsed.get("messages") or []
        if msgs and isinstance(msgs[0], dict):
            msg_id = str(msgs[0].get("id") or "")
    except ValueError:
        msg_id = ""
    return {
        "ok": True,
        "code": "WABA_ACCEPTED",
        "adapter": "WHATSAPP_WABA",
        "to_masked": f"***{digits[-4:]}",
        "message_id": msg_id,
        "external_call_made": True,
    }


def send_smtp_notice(
    to_email: str,
    subject: str,
    *,
    body: str = "",
    lang: str = "en",
    env: Mapping[str, str] | None = None,
    smtp_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    src = os.environ if env is None else env
    to_s = str(to_email or "").strip()
    subj_s = str(subject or "").strip()
    if "@" not in to_s or not subj_s:
        return {"ok": False, "code": "INVALID_EMAIL_OR_SUBJECT", "external_call_made": False}
    if _has_crlf(to_s) or _has_crlf(subj_s):
        return {"ok": False, "code": "HEADER_INJECTION_BLOCKED", "external_call_made": False}
    blocked = _gate_result("SMTP_EMAIL", src, action="SEND_EMAIL")
    if blocked:
        return {**blocked, "to_masked": _mask_email(to_s)}
    from_s = str(src["SMTP_FROM"]).strip()
    if "@" not in from_s or _has_crlf(from_s):
        return {"ok": False, "code": "INVALID_SMTP_FROM", "adapter": "SMTP_EMAIL", "to_masked": _mask_email(to_s), "external_call_made": False}
    try:
        port = int(str(src["SMTP_PORT"]).strip())
    except ValueError:
        return {"ok": False, "code": "INVALID_SMTP_PORT", "adapter": "SMTP_EMAIL", "to_masked": _mask_email(to_s), "external_call_made": False}
    if port < 1 or port > 65535:
        return {"ok": False, "code": "INVALID_SMTP_PORT", "adapter": "SMTP_EMAIL", "to_masked": _mask_email(to_s), "external_call_made": False}
    footer = ANTI_PHISHING_FOOTER_HI if lang == "hi" else ANTI_PHISHING_FOOTER_EN
    msg = EmailMessage()
    msg["From"] = from_s
    msg["To"] = to_s
    msg["Subject"] = subj_s
    msg.set_content(f"{body}\n\n--\n{footer}" if body else footer)
    host = str(src["SMTP_HOST"]).strip()
    use_ssl = port == 465
    ctx = ssl.create_default_context()
    factory = smtp_factory or (smtplib.SMTP_SSL if use_ssl else smtplib.SMTP)
    try:
        if use_ssl:
            client = factory(host, port, timeout=10, context=ctx)
        else:
            client = factory(host, port, timeout=10)
        try:
            client.ehlo()
            if not use_ssl:
                client.starttls(context=ctx)
                client.ehlo()
            client.login(str(src["SMTP_USER"]).strip(), str(src["SMTP_PASSWORD"]))
            client.send_message(msg)
        finally:
            try:
                client.quit()
            except Exception:
                pass
    except Exception:
        return {"ok": False, "code": "SMTP_SEND_FAILED", "adapter": "SMTP_EMAIL", "to_masked": _mask_email(to_s), "external_call_made": True}
    return {
        "ok": True,
        "code": "SMTP_SENT",
        "adapter": "SMTP_EMAIL",
        "to_masked": _mask_email(to_s),
        "tls": "SSL" if use_ssl else "STARTTLS",
        "external_call_made": True,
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
