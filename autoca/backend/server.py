"""AutoCA v3 hardened stdlib HTTP server (127.0.0.1 only, multi-act C++20, Auth, CA Firm, Importers, DPDP)."""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sys
import threading
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
AUTOCA_DIR = BACKEND_DIR.parent
REPO_ROOT = AUTOCA_DIR.parent
WEB_DIR = AUTOCA_DIR / "web"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.ca_signoff import build_ca_review_packet, compute_expected_case_sha256, verify_signoff_record  # noqa: E402
from autoca.backend.advanced_tax_ai import DEMO_ADVISOR_PAYLOAD, run_critical_advisor  # noqa: E402
from autoca.backend.complex_solver import DEMO_COMPLEX_PAYLOAD, solve_complex_tax_case  # noqa: E402
from autoca.backend.dag_orchestrator import TaxDagOrchestrator  # noqa: E402
from autoca.backend.rule_registry import RuleRegistry  # noqa: E402
from autoca.backend.doc_parser import extract_text_from_image_bytes, extract_text_from_pdf_bytes, parse_cas_text, parse_form16_text  # noqa: E402
from autoca.backend.egress import (  # noqa: E402
    IDLE_TIMEOUT_MS,
    build_session_cookie,
    filter_response,
    format_error_body,
    scrub_nested,
    serialize_client,
    serialize_dpdp_export,
    serialize_staff,
    serialize_user,
)
from autoca.backend.engine_pool import CppEngineRegistry, EngineError  # noqa: E402
from integration.engine.autoca_orchestrator import orchestrate_tax_case  # noqa: E402

ORCHESTRATE_ALLOWED_KEYS = frozenset({
    "period",
    "filing_type",
    "age_years",
    "savings_interest",
    "deductions_claimed",
    "has_salary_arrears",
    "has_current_year_capital_loss",
    "has_current_year_business_loss",
    "has_ltcg_property_or_equity",
    "dividend_income",
    "total_income_est",
    "explicit_capped_15_income",
    "explicit_order_dependent",
    "has_unverified_facts",
    "statutory_ca_attestation_required",
    "return_input",
    "complex_ctx",
    "cg_ctx",
    "pres_context",
    "trader_context",
    "business_bp_input",
    "clubbing_input",
    "amt_input",
    "arrears_input",
    "checklist_input",
    "recon_ais_input",
    "notice_input",
})


def _validate_orchestrate_payload(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("orchestrate payload must be a JSON object")
    unknown = sorted(set(obj.keys()) - ORCHESTRATE_ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"Unknown field(s): {', '.join(unknown[:5])}")
    return dict(obj)
from autoca.backend.eri_adapter import MockEriSandbox, validate_itr_preflight  # noqa: E402
from autoca.backend.export_html import EXPORT_CSP, render_a4_report  # noqa: E402
from autoca.backend.gst_engine import (  # noqa: E402
    DEMO_GST_PAYLOAD,
    build_gstr9_annual_summary,
    build_quarterly_tds_summary,
    build_tds_draft_statement_text,
    compute_tcs_compliance,
    compute_tds_compliance,
    prepare_gstr1,
    reconcile_gstr2b_and_3b,
    validate_einvoice_inv01_draft,
    validate_gstin,
    validate_tds_fvu_draft_lines,
)
from autoca.backend.importers import (  # noqa: E402
    DEMO_BROKER_CSV,
    DEMO_FIFO_TRADEBOOK_CSV,
    apply_corporate_actions_to_lots,
    compute_foreign_rsu_ttbr,
    parse_ais_statement,
    parse_bank_interest_csv,
    parse_broker_pnl_csv,
    parse_form16_payload,
)
from autoca.backend.intelligence import (  # noqa: E402
    build_notice_reply_draft,
    optimize_return,
    parse_strict_json_bytes,
    reconcile_ais,
    route_ca_escalation,
    triage_notice,
)
from autoca.backend.planners import (  # noqa: E402
    build_advance_tax_schedule,
    build_draft_itr_schedule_json,
    estimate_itru_140b,
    generate_document_checklist,
    optimize_ctc_structure,
)
from autoca.backend.engine_pool import CPP_DIR  # noqa: E402
from autoca.backend.external_adapters import (  # noqa: E402
    create_pg_order,
    integrations_readiness,
    verify_razorpay_payment_signature,
)
from autoca.backend.practice_v8 import SlidingWindowRateLimiter, build_compliance_calendar  # noqa: E402
from autoca.backend.presets import list_presets  # noqa: E402
from autoca.backend.saas_billing import check_entitlement, compute_plan_invoice, compute_saas_metrics, list_public_plans  # noqa: E402
from autoca.backend.store_v3 import AuthError, AutoCAStoreV3, DEFAULT_PBKDF2_ITERATIONS  # noqa: E402
from autoca.backend.verifier import EscalationLedger, cross_verify_return  # noqa: E402
from autoca.tools.budget_update import canonical_sha256, check_upcoming_period, load_strict_params  # noqa: E402

MAX_HEADER_BYTES = 16384
MAX_BODY_BYTES = 8_388_608  # 8 MB for base64 PDFs & broker CSV imports
WEBHOOK_MAX_BODY_BYTES = 262_144  # 256 KB strict cap for payment webhooks
SESSION_COOKIE = "ac_sid"
SECURE_SESSION_COOKIE = "__Host-ac_sid"
RE_SAFE_REQ_ID = re.compile(r"^[A-Za-z0-9._\-]{4,64}$")

RE_ASCII_DIGITS = re.compile(r"^[0-9]+$")
RE_STRICT_MONEY = re.compile(r"^-?(?:0|[1-9][0-9]{0,16})(?:\.[0-9]{1,2})?$")
ALLOWED_LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "[::1]", "::1"}


def _parse_money_strict(raw: Any, field: str) -> Decimal:
    s = str("0.00" if raw in (None, "") else raw).strip()
    if not RE_STRICT_MONEY.fullmatch(s):
        raise ValueError(f"Invalid decimal amount for {field}")
    try:
        d = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal amount for {field}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite amount rejected for {field}")
    return d


def _parse_strict_bool(v: Any, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    raise ValueError("Boolean field must be JSON true or false")


def _parse_strict_int(v: Any, field: str, default: int = 0) -> int:
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        raise ValueError(f"Integer field {field} cannot be boolean")
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("-"):
            digits = s[1:]
            if digits.isascii() and digits.isdigit():
                return int(s)
        elif s.isascii() and s.isdigit():
            return int(s)
    raise ValueError(f"Invalid integer for {field}")


def _parse_qs_ascii_int(qs: dict[str, list[str]], key: str, default: int) -> int:
    vals = qs.get(key)
    if not vals or vals[0].strip() == "":
        return default
    s = vals[0].strip()
    if not (s.isascii() and s.isdigit()):
        raise ValueError(f"Query parameter {key} must be non-negative ASCII digits")
    return int(s)


def _parse_opt_str_id(v: Any, field: str) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"Identifier field {field} must be a string")
    s = v.strip()
    return s or None


def _host_allowed(raw_host: str | None) -> bool:
    if raw_host is None or raw_host == "":
        return True
    s = raw_host.strip().lower()
    if not s or any(ch in s for ch in " \t/@\\"):
        return False
    if s.startswith("["):
        end = s.find("]")
        if end <= 1:
            return False
        rest = s[end + 1 :]
        if rest:
            port_s = rest[1:]
            if not rest.startswith(":") or not port_s.isascii() or not port_s.isdigit():
                return False
            if not (1 <= int(port_s) <= 65535):
                return False
        hostname = s[: end + 1]
    elif ":" in s:
        h, _, port_s = s.rpartition(":")
        if not h or ":" in h or not port_s.isascii() or not port_s.isdigit():
            return False
        if not (1 <= int(port_s) <= 65535):
            return False
        hostname = h
    else:
        hostname = s
    extra = {x.strip().lower() for x in os.environ.get("AUTOCA_ALLOWED_HOSTS", "").split(",") if x.strip()}
    return hostname in ALLOWED_LOCAL_HOSTNAMES or hostname in extra

API_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Permitted-Cross-Domain-Policies": "none",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}

STATIC_GZIP_EXTS = frozenset({".html", ".css", ".js", ".svg", ".xml", ".webmanifest", ".txt"})

RAZORPAY_CHECKOUT_JS_URL = "https://checkout.razorpay.com/v1/checkout.js"

UI_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)

UI_CSP_RAZORPAY_META = (
    "default-src 'self'; script-src 'self' https://checkout.razorpay.com; style-src 'self'; "
    "img-src 'self' data: https://*.razorpay.com; font-src 'self'; "
    "connect-src 'self' https://api.razorpay.com https://lumberjack.razorpay.com; "
    "frame-src https://api.razorpay.com https://checkout.razorpay.com; "
    "manifest-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'"
)

UI_CSP_RAZORPAY = UI_CSP_RAZORPAY_META + "; frame-ancestors 'none'"

_META_CSP_RE = re.compile(
    r'(<meta\s+http-equiv="Content-Security-Policy"\s+content=")[^"]*(")',
    re.IGNORECASE,
)


def _razorpay_ui_mode(env: dict[str, str] | os._Environ[str] | None = None) -> str:
    """Return 'test' | 'live' | 'disabled' — never leaks secrets."""
    src = os.environ if env is None else env
    if str(src.get("LIVE_PAYMENTS_ENABLED") or "false").strip().lower() != "true":
        return "disabled"
    if str(src.get("PG_PROVIDER") or "").strip().lower() != "razorpay":
        return "disabled"
    pg_item = next((a for a in integrations_readiness(src)["adapters"] if a["name"] == "PAYMENT_GATEWAY"), None)
    if not pg_item or not pg_item.get("configured"):
        return "disabled"
    kid = str(src.get("PG_KEY_ID") or "").strip()
    if kid.startswith("rzp_test_"):
        return "test"
    if kid.startswith("rzp_live_"):
        return "live"
    return "disabled"


def _effective_ui_csp() -> str:
    return UI_CSP_RAZORPAY if _razorpay_ui_mode() != "disabled" else UI_CSP

MIME_MAP = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


class _HeaderOverflow(Exception):
    pass


class _BoundedReader:
    def __init__(self, rfile: Any, remaining: int) -> None:
        self._rfile = rfile
        self._remaining = remaining

    def readline(self, size: int = -1) -> bytes:
        cap = self._remaining + 1 if size < 0 else min(size, self._remaining + 1)
        data = self._rfile.readline(cap)
        self._remaining -= len(data)
        if self._remaining < 0:
            raise _HeaderOverflow()
        return data

    def read(self, size: int = -1) -> bytes:
        cap = self._remaining + 1 if size < 0 else min(size, self._remaining + 1)
        data = self._rfile.read(cap)
        self._remaining -= len(data)
        if self._remaining < 0:
            raise _HeaderOverflow()
        return data


class AutoCAHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, addr: tuple[str, int], registry: CppEngineRegistry, store: AutoCAStoreV3, web_dir: Path = WEB_DIR, *, secure_cookies: bool = True, trust_proxy_ip: bool = False) -> None:
        self.registry = registry
        self.pool = registry  # backwards-compatible close handle
        self.store = store
        self.web_dir = web_dir
        self.secure_cookies = secure_cookies
        self.trust_proxy_ip = bool(trust_proxy_ip)
        self.pg_http_opener: Any = None
        self.req_total = 0
        self.err_total = 0
        self._stats_lock = threading.Lock()
        self._static_cache_lock = threading.Lock()
        self._static_cache: dict[tuple[str, str], tuple[int, int, bytes, bytes | None, str]] = {}
        self.eri_sandbox = MockEriSandbox()
        self.verifier_ledger = EscalationLedger()
        self.rule_registry = RuleRegistry()
        self.dag_orchestrator = TaxDagOrchestrator(self.registry, rule_registry=self.rule_registry)
        self.rate_limiter = SlidingWindowRateLimiter(max_requests=600, window_s=60.0)  # not money
        self.auth_limiter = SlidingWindowRateLimiter(max_requests=60, window_s=60.0)  # not money
        self.batch_limiter = SlidingWindowRateLimiter(max_requests=30, window_s=60.0)  # not money
        self.reveal_limiter = SlidingWindowRateLimiter(max_requests=10, window_s=60.0)  # not money
        self.totp_limiter = SlidingWindowRateLimiter(max_requests=10, window_s=60.0)  # not money
        # Register durable background jobs & start daemon worker ONLY after socket bind succeeds!
        super().__init__(addr, _Handler)
        self.store.jobs.register("BULK_PORTFOLIO_AUDIT", self._job_bulk_portfolio_audit)
        self.store.jobs.start()

    def _job_bulk_portfolio_audit(self, tenant_id: str, _payload: dict[str, Any]) -> dict[str, Any]:
        kpis = self.store.firm_dashboard_kpis(tenant_id)
        audit = self.store.verify_audit_chain(tenant_id)
        tasks = self.store.list_tasks(tenant_id, limit=200)
        return {
            "total_clients": kpis.get("total_clients", 0),
            "total_returns": kpis.get("total_returns", 0),
            "auto_solved_pct": kpis.get("auto_solved_pct", "100%"),
            "open_tasks": sum(1 for t in tasks["items"] if t["status"] != "DONE"),
            "audit_chain_ok": audit.get("ok", False),
        }


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "AutoCA"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def setup(self) -> None:
        super().setup()
        self.request.settimeout(10.0)  # not money
        try:
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def _hdr(self, name: str) -> str | None:
        low = name.lower()
        for k, v in self.headers.items():
            if k.lower() == low:
                return v
        return None

    def _extract_cookie(self, name: str) -> str | None:
        raw = self._hdr("Cookie")
        if not raw:
            return None
        for part in raw.split(";"):
            k, sep, v = part.strip().partition("=")
            if sep and k.strip() == name and v.strip():
                return v.strip()
        return None

    def _auth_user(self, *, require: bool = False) -> tuple[dict[str, Any] | None, str | None, str | None]:
        auth = self._hdr("Authorization")
        if auth:
            parts = auth.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
                tok = parts[1].strip()
                u = self.server.store.authenticate(tok)
                if u is None:
                    # NEVER silently downgrade an invalid/expired bearer token to demo tenant!
                    raise AuthError(401, "UNAUTHENTICATED", "Invalid or expired session token")
                return u, tok, "bearer"
            raise AuthError(401, "UNAUTHENTICATED", "Malformed Authorization header")
        ck_name = SECURE_SESSION_COOKIE if self.server.secure_cookies else SESSION_COOKIE
        ck = self._extract_cookie(ck_name)
        if ck:
            u = self.server.store.authenticate(ck)
            if u is None:
                raise AuthError(401, "UNAUTHENTICATED", "Session expired — please sign in again")
            return u, ck, "cookie"
        if require:
            raise AuthError(401, "UNAUTHENTICATED", "Sign in required for this endpoint")
        return None, None, None

    def _enforce_origin_and_fetch_site(self) -> None:
        sfs = (self._hdr("Sec-Fetch-Site") or "").strip().lower()
        if sfs and sfs not in ("same-origin", "none"):
            raise AuthError(403, "CSRF_CROSS_SITE", "Cross-site mutation rejected")
        origin = (self._hdr("Origin") or "").strip()
        if origin:
            if origin.lower() == "null":
                raise AuthError(403, "CSRF_ORIGIN_MISMATCH", "Opaque Origin rejected on mutation")
            op = urlparse(origin)
            host_hdr = (self._hdr("Host") or "").strip().lower()
            if op.scheme.lower() not in ("http", "https") or not op.netloc or op.netloc.lower() != host_hdr:
                raise AuthError(403, "CSRF_ORIGIN_MISMATCH", "Foreign Origin rejected on mutation")

    def _enforce_csrf(self, src: str | None) -> None:
        if src == "cookie" and self.command in ("POST", "PUT", "PATCH", "DELETE"):
            self._enforce_origin_and_fetch_site()
            if not (self._hdr("X-Requested-With") or self._hdr("X-CSRF-Token")):
                raise AuthError(403, "CSRF_REQUIRED", "Custom CSRF header required on cookie-authenticated mutations")

    def _set_cookie(self, tok: str, clear: bool = False) -> str:
        return build_session_cookie(tok, secure=self.server.secure_cookies, clear=clear)

    def _auth_response_headers(self, tok: str) -> dict[str, str]:
        hdrs = {"Set-Cookie": self._set_cookie(tok)}
        if (self._hdr("X-Auth-Mode") or "").strip().lower() == "bearer":
            hdrs["X-Session-Token"] = tok
        return hdrs

    def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None, *, is_api: bool = True) -> None:
        try:
            self.send_response(status)
            hdrs = dict(API_HEADERS) if is_api else {
                "Content-Security-Policy": _effective_ui_csp(),
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "X-Permitted-Cross-Domain-Policies": "none",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Cross-Origin-Opener-Policy": "same-origin-allow-popups" if _razorpay_ui_mode() != "disabled" else "same-origin",
                "Cache-Control": "no-store",
            }
            hdrs["Content-Type"] = ctype
            hdrs["X-Request-Id"] = getattr(self, "_req_id", secrets.token_hex(8))
            if extra:
                hdrs.update(extra)
            for k, v in hdrs.items():
                self.send_header(k, v)
            req_conn = (self.headers.get("Connection") or "").lower() if self.headers else ""
            conn_tokens = {t.strip() for t in req_conn.split(",") if t.strip()}
            if "close" in conn_tokens or hdrs.get("Connection") == "close":
                self.close_connection = True
                if "Connection" not in hdrs:
                    self.send_header("Connection", "close")
            else:
                self.send_header("Keep-Alive", "timeout=5, max=100")
            if status not in (204, 304):
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body and status not in (204, 304) and self.command != "HEAD":
                self.wfile.write(body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.close_connection = True

    def _json(self, status: int, obj: Any, extra: dict[str, str] | None = None) -> None:
        self._send(status, json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _err(self, status: int, code: str, message: str) -> None:
        req_id = getattr(self, "_req_id", None) or secrets.token_hex(8)
        self._req_id = req_id
        self._send(
            status,
            json.dumps(format_error_body(code, message, req_id), separators=(",", ":")).encode("utf-8"),
            "application/problem+json; charset=utf-8",
            {"Connection": "close"} if status in (400, 408, 413, 431) else None,
        )

    def handle_one_request(self) -> None:
        self._req_id = secrets.token_hex(8)
        try:
            self.raw_requestline = self.rfile.readline(MAX_HEADER_BYTES + 1)
            if len(self.raw_requestline) > MAX_HEADER_BYTES:
                self.close_connection = True
                self.requestline = self.request_version = self.command = ""
                self._err(431, "HEADER_TOO_LARGE", "Request line exceeds limit")
                return
            if not self.raw_requestline:
                self.close_connection = True
                return
            orig = self.rfile
            self.rfile = _BoundedReader(orig, MAX_HEADER_BYTES - len(self.raw_requestline))
            try:
                ok = self.parse_request()
            except _HeaderOverflow:
                self.headers = None
                self.close_connection = True
                self._err(431, "HEADER_TOO_LARGE", "Headers exceed limit")
                return
            finally:
                self.rfile = orig
            if not ok:
                return
            incoming_rid = (self._hdr("X-Request-Id") or "").strip()
            if incoming_rid and RE_SAFE_REQ_ID.fullmatch(incoming_rid):
                self._req_id = incoming_rid
            self._route()
        except TimeoutError:
            self.close_connection = True
            self._err(408, "REQUEST_TIMEOUT", "Client timed out")
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.close_connection = True

    def _read_body(self) -> bytes | None:
        if self.headers.get_all("Transfer-Encoding"):
            self._err(400, "BAD_REQUEST", "Transfer-Encoding not allowed")
            return None
        cls = self.headers.get_all("Content-Length") or []
        if len(cls) > 1:
            self._err(400, "BAD_REQUEST", "Duplicate Content-Length rejected")
            return None
        if self.command in ("GET", "HEAD", "DELETE"):
            if cls and cls[0].strip() != "0":
                self._err(400, "BAD_REQUEST", "Unexpected body on bodyless method")
                return None
            return b""
        if not cls or not RE_ASCII_DIGITS.fullmatch(cls[0].strip()):
            self._err(400, "BAD_REQUEST", "Valid Content-Length required")
            return None
        cl = int(cls[0].strip())
        if cl > MAX_BODY_BYTES:
            self._err(413, "BODY_TOO_LARGE", "Body exceeds 8 MB limit")
            return None
        data = self.rfile.read(cl) if cl > 0 else b""
        if len(data) != cl:
            self._err(400, "BAD_REQUEST", "Incomplete request body")
            return None
        return data

    def _serve_static(self, path: str) -> bool:
        if path.startswith("/api/") or path in ("/health", "/ready", "/metrics"):
            return False
        if self.command not in ("GET", "HEAD"):
            self._err(405, "METHOD_NOT_ALLOWED", "GET only")
            return True
        if path == "/favicon.ico":
            svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="4" fill="#1d4ed8"/><text x="4" y="12" font-size="11" font-family="sans-serif" font-weight="bold" fill="#fff">R</text></svg>'
            self._send(200, svg, "image/svg+xml", is_api=False)
            return True
        raw_rel = path.lstrip("/")
        if path in ("/", "/index.html"):
            rel = "index.html"
        else:
            rel = unquote(raw_rel)
            rel_2 = unquote(rel)
            if rel != rel_2 and (".." in rel_2 or "\\" in rel_2 or "\x00" in rel_2):
                self._err(404, "NOT_FOUND", "Not found")
                return True
        if ".." in rel or "\\" in rel or "\x00" in rel or rel.endswith(".template"):
            self._err(404, "NOT_FOUND", "Not found")
            return True
        target = (self.server.web_dir / rel).resolve()
        try:
            target.relative_to(self.server.web_dir.resolve())
        except ValueError:
            self._err(404, "NOT_FOUND", "Not found")
            return True
        if not target.is_file():
            self._err(404, "NOT_FOUND", "Not found")
            return True
        st = target.stat()
        rzp_mode = _razorpay_ui_mode() if rel == "index.html" else "na"
        ckey = (str(target), rzp_mode)
        with self.server._static_cache_lock:
            cached = self.server._static_cache.get(ckey)
        if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            raw_bytes, gz_bytes, etag = cached[2], cached[3], cached[4]
        else:
            raw_bytes = target.read_bytes()
            if rel == "index.html" and rzp_mode != "disabled":
                html_txt = raw_bytes.decode("utf-8")
                html_txt = _META_CSP_RE.sub(lambda m: m.group(1) + UI_CSP_RAZORPAY_META + m.group(2), html_txt, count=1)
                raw_bytes = html_txt.encode("utf-8")
            etag = f'"{hashlib.sha256(raw_bytes).hexdigest()[:24]}"'
            ext = target.suffix.lower()
            gz_bytes = gzip.compress(raw_bytes, compresslevel=6) if (ext in STATIC_GZIP_EXTS and len(raw_bytes) >= 1024) else None
            if gz_bytes is not None and len(gz_bytes) >= len(raw_bytes):
                gz_bytes = None
            with self.server._static_cache_lock:
                if len(self.server._static_cache) >= 64:
                    self.server._static_cache.pop(next(iter(self.server._static_cache)), None)
                self.server._static_cache[ckey] = (st.st_mtime_ns, st.st_size, raw_bytes, gz_bytes, etag)
        extra: dict[str, str] = {"ETag": etag, "Cache-Control": "no-cache"}
        inm = (self._hdr("If-None-Match") or "").strip()
        if inm and (inm == etag or inm == f"W/{etag}" or any(t.strip().strip() in (etag, "*") for t in inm.split(","))):
            self._send(304, b"", MIME_MAP.get(target.suffix.lower(), "application/octet-stream"), extra=extra, is_api=False)
            return True
        accept_enc = (self._hdr("Accept-Encoding") or "").lower()
        body_out = raw_bytes
        if gz_bytes is not None and "gzip" in accept_enc:
            body_out = gz_bytes
            extra["Content-Encoding"] = "gzip"
            extra["Vary"] = "Accept-Encoding"
        elif gz_bytes is not None:
            extra["Vary"] = "Accept-Encoding"
        self._send(200, body_out, MIME_MAP.get(target.suffix.lower(), "application/octet-stream"), extra=extra, is_api=False)
        return True

    @staticmethod
    def _assert_non_neg_money(val: Any, field: str) -> None:
        if val in (None, ""):
            return
        if isinstance(val, bool) or isinstance(val, float):
            raise ValueError(f"{field} must be a non-negative decimal string")
        try:
            d = Decimal(str(val).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid {field}: {val!r}") from exc
        if not d.is_finite() or d < 0:
            raise ValueError(f"{field} must be finite and >= 0")

    @classmethod
    def _validate_non_negative_salary(cls, payload: dict[str, Any]) -> None:
        tp = payload.get("taxpayer")
        if tp is not None:
            if not isinstance(tp, dict):
                raise ValueError("taxpayer must be a JSON object")
            res = tp.get("residency")
            if res not in (None, ""):
                if not isinstance(res, str) or res.strip().upper() not in ("ROR", "RNOR", "NR", "NON_RESIDENT"):
                    raise ValueError(f"Invalid taxpayer.residency {res!r} (expected ROR, RNOR, NR, or NON_RESIDENT)")
            age_cat = tp.get("age_category")
            if age_cat not in (None, ""):
                if not isinstance(age_cat, str) or age_cat.strip().upper() not in ("NORMAL", "SENIOR", "SUPER_SENIOR"):
                    raise ValueError(f"Invalid taxpayer.age_category {age_cat!r} (expected NORMAL, SENIOR, or SUPER_SENIOR)")
        emps = payload.get("employers")
        if emps is not None:
            if not isinstance(emps, list):
                raise ValueError("employers must be a JSON array")
            for emp in emps:
                if not isinstance(emp, dict):
                    raise ValueError("Each employer entry must be a JSON object")
                for k in ("gross_salary", "perquisites", "basic_plus_da", "hra_received", "rent_paid", "professional_tax", "employer_nps_80ccd2"):
                    cls._assert_non_neg_money(emp.get(k), f"employers[].{k}")
        os_obj = payload.get("other_sources")
        if isinstance(os_obj, dict):
            for k in ("interest_savings", "interest_deposits", "dividends", "family_pension", "winnings_115bb", "online_games_115bbj"):
                cls._assert_non_neg_money(os_obj.get(k), f"other_sources.{k}")
        ded_obj = payload.get("deductions")
        if isinstance(ded_obj, dict):
            ded_bool_keys = {"parents_senior", "severe_disability", "ddb_senior", "is_govt_employer"}
            for dk, dv in ded_obj.items():
                if dk in ded_bool_keys:
                    if dv is not None and not isinstance(dv, bool):
                        raise ValueError(f"deductions.{dk} must be a boolean")
                    continue
                if dk == "80G_donations" and dv is not None:
                    if not isinstance(dv, list):
                        raise ValueError("deductions.80G_donations must be a JSON array")
                    valid_buckets = {"80G_100_unlimited", "80G_50_unlimited", "80G_100_limited", "80G_50_limited"}
                    valid_modes = {
                        "CASH", "BANK", "BANK_TRANSFER", "UPI", "CHEQUE", "DD", "DRAFT",
                        "CARD", "CREDIT_CARD", "DEBIT_CARD", "NEFT", "RTGS", "IMPS",
                        "ELECTRONIC", "ONLINE", "NETBANKING",
                    }
                    for item in dv:
                        if not isinstance(item, dict):
                            raise ValueError("Each deductions.80G_donations entry must be a JSON object")
                        if item.get("bucket") not in valid_buckets:
                            raise ValueError(f"Invalid deductions.80G_donations[].bucket: {item.get('bucket')!r}")
                        mode = item.get("payment_mode")
                        if not isinstance(mode, str) or mode.upper() not in valid_modes:
                            raise ValueError(f"Invalid deductions.80G_donations[].payment_mode: {mode!r}")
                        if item.get("amount") is None:
                            raise ValueError("deductions.80G_donations[].amount is required")
                        cls._assert_non_neg_money(item.get("amount"), "deductions.80G_donations[].amount")
                    continue
                if not isinstance(dv, (dict, list)):
                    cls._assert_non_neg_money(dv, f"deductions.{dk}")
        cr_obj = payload.get("credits")
        if isinstance(cr_obj, dict):
            for k in ("tds", "tcs", "advance_q1", "advance_q2", "advance_q3", "advance_q4", "advance_tax", "self_assessment", "relief_89_1", "ftc_form67"):
                cls._assert_non_neg_money(cr_obj.get(k), f"credits.{k}")
        cg_obj = payload.get("capital_gains")
        if isinstance(cg_obj, dict):
            for k in ("vda_proceeds", "vda_cost", "buyback_proceeds", "buyback_cost"):
                cls._assert_non_neg_money(cg_obj.get(k), f"capital_gains.{k}")
        biz_obj = payload.get("business")
        if isinstance(biz_obj, dict):
            for k in ("ad_digital_turnover", "ad_cash_turnover", "ada_gross_receipts", "ada_cash_receipts", "regular_turnover", "regular_digital_receipts", "fno_turnover"):
                cls._assert_non_neg_money(biz_obj.get(k), f"business.{k}")
        hps = payload.get("house_properties")
        if hps is not None:
            if not isinstance(hps, list):
                raise ValueError("house_properties must be a JSON array")
            for hp in hps:
                if not isinstance(hp, dict):
                    raise ValueError("Each house_properties entry must be a JSON object")
                for k in ("annual_rent", "municipal_taxes", "interest_paid", "pre_construction_interest_one_fifth"):
                    cls._assert_non_neg_money(hp.get(k), f"house_properties[].{k}")

    @staticmethod
    def _period_deadlines_map() -> dict[str, dict[str, str]]:
        out: dict[str, dict[str, str]] = {}
        cpp_dir = AUTOCA_DIR / "cpp_engine"
        for fp in sorted(cpp_dir.glob("params_*.json")):
            try:
                meta = json.loads(fp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            per = str(meta.get("period") or "").strip()
            if not per:
                continue
            out[per] = {
                "fy_end_date": str(meta.get("fy_end_date") or ""),
                "default_due_date_non_audit": str(meta.get("default_due_date_non_audit") or ""),
                "default_due_date_non_audit_business": str(meta.get("default_due_date_non_audit_business") or ""),
                "default_due_date_audit": str(meta.get("default_due_date_audit") or ""),
                "belated_deadline": str(meta.get("belated_deadline") or ""),
                "revised_deadline": str(meta.get("revised_deadline") or ""),
            }
        return out

    def _compute_bundle(self, body: dict[str, Any]) -> dict[str, Any]:
        period = str(body.get("period") or "FY2025-26")
        payload = body.get("return_data") if "return_data" in body else body
        if not isinstance(payload, dict):
            raise ValueError("return_data must be a JSON object")
        self._validate_non_negative_salary(payload)
        if "period" not in body and isinstance(payload.get("period"), str):
            period = payload["period"]
        pool = self.server.registry.get(period)
        eng_res = pool.compute(payload)
        if not eng_res.get("ok"):
            return {"ok": False, "engine_result": eng_res}
        opt = optimize_return(payload, eng_res, pool)
        ais_rep = reconcile_ais(payload, body["ais"]) if isinstance(body.get("ais"), dict) else None
        not_rep = triage_notice(body["notice"]) if isinstance(body.get("notice"), dict) else None
        esc = route_ca_escalation(payload, eng_res, ais_report=ais_rep, notice_report=not_rep)
        adv = build_advance_tax_schedule(payload, eng_res)
        chk = generate_document_checklist(payload, eng_res)
        return {
            "ok": True,
            "engine_result": eng_res,
            "optimizer": opt,
            "ca_escalation": esc,
            "advance_tax_schedule": adv,
            "document_checklist": chk,
            "ais_report": ais_rep,
            "notice_report": not_rep,
        }

    def _route(self) -> None:
        host_hdrs = self.headers.get_all("Host") or []
        if len(host_hdrs) > 1:
            self._err(400, "BAD_REQUEST", "Duplicate Host header rejected")
            return
        if not _host_allowed(host_hdrs[0] if host_hdrs else None):
            self._err(421, "MISDIRECTED_REQUEST", "Disallowed Host header (DNS rebinding guard)")
            return
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        qs = parse_qs(parsed.query)
        raw = self._read_body()
        if raw is None:
            return
        if self._serve_static(path):
            return
        if self.command in ("POST", "PUT", "PATCH", "DELETE") and path.startswith("/api/"):
            try:
                self._enforce_origin_and_fetch_site()
            except AuthError as exc:
                self._err(exc.status, exc.code, exc.message)
                return
        if self.command in ("POST", "PUT", "PATCH") and path.startswith("/api/") and len(raw) > 0:
            ct_hdr = (self._hdr("Content-Type") or "").split(";", 1)[0].strip().lower()
            if ct_hdr != "application/json":
                self._err(415, "UNSUPPORTED_MEDIA_TYPE", "Content-Type: application/json required")
                return
        try:
            # --- Public Health, Metrics & Meta ---
            with self.server._stats_lock:
                self.server.req_total += 1
            if path == "/health" and self.command == "GET":
                kms_info = self.server.store.kms.describe() if self.server.store.kms is not None else {"provider": "LOCAL_SQLITE_RAW_DEK", "cloud_kms_configured": False}
                self._json(200, {"status": "ok", "service": "autoca-v9", "kms": kms_info})
                return
            if path == "/ready" and self.command == "GET":
                ok = self.server.registry.ping_all()
                self._json(200 if ok else 503, {"status": "ready" if ok else "degraded", "cpp_engine": "up" if ok else "down", "periods": list(self.server.registry.pools.keys())})
                return
            if path == "/metrics" and self.command == "GET":
                mc = self.server.store.metrics_counts()
                est = self.server.registry.stats()
                tot_eng = sum(int(v.get("total_calls", 0)) for v in est.values())
                lines = [
                    "# TYPE autoca_requests_total counter",
                    f"autoca_requests_total {self.server.req_total}",
                    "# TYPE autoca_errors_total counter",
                    f"autoca_errors_total {self.server.err_total}",
                    "# TYPE autoca_engine_calls_total counter",
                    f"autoca_engine_calls_total {tot_eng}",
                    "# TYPE autoca_tenants_total gauge",
                    f"autoca_tenants_total {mc['tenants']}",
                    "# TYPE autoca_clients_total gauge",
                    f"autoca_clients_total {mc['clients']}",
                    "# TYPE autoca_saved_returns_total gauge",
                    f"autoca_saved_returns_total {mc['saved_returns']}",
                    "# TYPE autoca_active_deks_total gauge",
                    f"autoca_active_deks_total {mc['active_deks']}",
                ]
                for per, st in est.items():
                    lines.append(f'autoca_engine_avg_ipc_us{{period="{per}"}} {st.get("avg_ipc_us", 0)}')
                self._send(200, ("\n".join(lines) + "\n").encode("utf-8"), "text/plain; version=0.0.4; charset=utf-8")
                return
            # Per-client sliding window rate limit on API routes (skip health/ready/metrics)
            ip = str(self.client_address[0]) if self.client_address else "local"
            if self.server.trust_proxy_ip and ip in ("127.0.0.1", "::1"):
                real_ip = (self.headers.get("X-Real-IP") or "").strip()
                if real_ip:
                    try:
                        ip = str(ipaddress.ip_address(real_ip))
                    except ValueError:
                        pass
            ok_rl, retry_s = self.server.rate_limiter.allow(ip)
            if not ok_rl:
                self._json(429, format_error_body("RATE_LIMITED", f"Too many requests; retry in {retry_s}s", self._req_id), {"Retry-After": str(retry_s)})
                return

            if path == "/api/v2/stats" and self.command == "GET":
                ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
                self._json(200, {
                    "status": "NOT_REPRESENTATIVE",
                    "claims": {"approved": False, "filing_ready": False},
                    "server_date_ist": ist_now,
                    "period_deadlines": self._period_deadlines_map(),
                    "engines": self.server.registry.stats(),
                })
                return
            if path == "/api/v2/saas/plans" and self.command == "GET":
                self._json(200, list_public_plans())
                return
            if path == "/api/v2/saas/invoice-preview" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = compute_plan_invoice(
                    str(body.get("plan_id") or ""),
                    str(body.get("billing_cycle") or "ANNUAL"),
                )
                self._json(200, {"ok": True, "invoice": res})
                return
            if path == "/api/v2/saas/entitlement-check" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                usage = body.get("current_usage", 0)
                if isinstance(usage, bool) or not isinstance(usage, int) or usage < 0:
                    raise ValueError("current_usage must be a non-negative integer")
                res = check_entitlement(
                    str(body.get("plan_id") or "FREE"),
                    str(body.get("feature") or ""),
                    usage,
                )
                self._json(200, {"ok": True, "entitlement": res})
                return
            if path == "/api/v2/saas/metrics" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                if u["role"] != "FIRM_OWNER":
                    raise AuthError(403, "FORBIDDEN", "Workspace owner role required for SaaS billing metrics")
                # Honest live ledger readout (0 active / ₹0.00 until real verified payments occur).
                met = compute_saas_metrics(self.server.store.list_live_subscription_rows(), data_source="LIVE_LEDGER")
                ui_mode = _razorpay_ui_mode()
                met["live_payments_enabled"] = ui_mode != "disabled"
                met["checkout_mode"] = ui_mode
                self._json(200, {"ok": True, "metrics": met})
                return
            if path == "/api/v2/saas/orders":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if u["role"] == "STAFF":
                    raise AuthError(403, "FORBIDDEN", "Workspace owner or individual account required for billing")
                if self.command == "GET":
                    mode = _razorpay_ui_mode()
                    self._json(200, {
                        "ok": True,
                        "orders": self.server.store.list_billing_orders(u["tenant_id"]),
                        "checkout_ui_enabled": mode != "disabled",
                        "checkout_mode": mode,
                    })
                    return
                if self.command == "POST":
                    body = parse_strict_json_bytes(raw)
                    extra_bk = sorted(set(body.keys()) - {"plan_id", "billing_cycle"})
                    if extra_bk:
                        raise ValueError(f"Unexpected billing field(s) rejected (server prices plans): {', '.join(extra_bk[:5])}")
                    inv = compute_plan_invoice(str(body.get("plan_id") or ""), str(body.get("billing_cycle") or "ANNUAL"))
                    base_paise = int((Decimal(inv["taxable_value"]) * Decimal("100")).to_integral_exact())
                    tax_paise = int((Decimal(inv["gst_amount"]) * Decimal("100")).to_integral_exact())
                    total_paise = int((Decimal(inv["total_inr"]) * Decimal("100")).to_integral_exact())
                    if total_paise < 100:
                        raise ValueError("Paid order requires plan total >= INR 1.00 (use FREE tier directly)")
                    receipt = f"rcpt_{secrets.token_hex(8)}"
                    pg_res = create_pg_order(total_paise, receipt, currency="INR", http_opener=self.server.pg_http_opener)
                    if not pg_res.get("ok"):
                        self._json(503, {
                            "ok": False,
                            "code": pg_res.get("code", "PAYMENT_GATEWAY_UNAVAILABLE"),
                            "external_call_made": bool(pg_res.get("external_call_made")),
                            "missing_env_vars": pg_res.get("missing_env_vars", []),
                        })
                        return
                    order = self.server.store.create_billing_order(
                        u["tenant_id"],
                        u["id"],
                        plan_id=inv["plan_id"],
                        billing_cycle=inv["billing_cycle"],
                        amount_paise=base_paise,
                        tax_paise=tax_paise,
                        total_paise=total_paise,
                        receipt=receipt,
                        pg_order_id=str(pg_res["order_id"]),
                    )
                    pub_key_id = str(os.environ.get("PG_KEY_ID") or "").strip()
                    ui_mode = _razorpay_ui_mode()
                    self._json(201, {
                        "ok": True,
                        "order": order,
                        "invoice": inv,
                        "checkout": {
                            "provider": "razorpay",
                            "key_id": pub_key_id,
                            "order_id": order["pg_order_id"],
                            "amount_paise": total_paise,
                            "currency": "INR",
                            "name": "ReduceTaxPe",
                            "description": f"{inv['plan_name']} ({inv['billing_cycle']})",
                            "script_url": RAZORPAY_CHECKOUT_JS_URL if ui_mode != "disabled" else None,
                            "mode": ui_mode,
                        },
                        "card_data_stored": False,
                    })
                    return
            if path == "/api/v2/saas/verify-payment" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if u["role"] == "STAFF":
                    raise AuthError(403, "FORBIDDEN", "Workspace owner or individual account required for billing")
                body = parse_strict_json_bytes(raw)
                extra_vk = sorted(set(body.keys()) - {"pg_order_id", "pg_payment_id", "signature"})
                if extra_vk:
                    raise ValueError(f"Unexpected field(s): {', '.join(extra_vk[:5])}")
                pg_oid = str(body.get("pg_order_id") or "").strip()
                pg_pid = str(body.get("pg_payment_id") or "").strip()
                sig = str(body.get("signature") or "").strip()
                v_res = verify_razorpay_payment_signature(pg_oid, pg_pid, sig)
                if not v_res.get("ok"):
                    code = str(v_res.get("code") or "INVALID_PAYMENT_SIGNATURE")
                    status = 503 if code in ("CREDENTIALS_REQUIRED", "LIVE_FLAG_DISABLED") else 401
                    self._json(status, {"ok": False, "code": code, "external_call_made": False})
                    return
                updated = self.server.store.mark_billing_order_paid(u["tenant_id"], pg_oid, pg_pid, u["id"])
                if updated is None:
                    self._err(404, "NOT_FOUND", "Billing order not found for this workspace")
                    return
                self._json(200, {"ok": True, "order": updated, "card_data_stored": False})
                return
            if path == "/api/v2/saas/webhook" and self.command == "POST":
                if len(raw) > WEBHOOK_MAX_BODY_BYTES:
                    self._err(413, "PAYLOAD_TOO_LARGE", f"Webhook body exceeds {WEBHOOK_MAX_BODY_BYTES} bytes")
                    return
                if str(os.environ.get("LIVE_PAYMENTS_ENABLED") or "false").strip().lower() != "true":
                    self._json(503, {"ok": False, "code": "LIVE_FLAG_DISABLED", "external_call_made": False})
                    return
                wh_secret = str(os.environ.get("PG_WEBHOOK_SECRET") or "").strip()
                if not wh_secret or "REPLACE_" in wh_secret.upper() or "PLACEHOLDER" in wh_secret.upper():
                    self._json(503, {"ok": False, "code": "CREDENTIALS_REQUIRED", "missing_env_vars": ["PG_WEBHOOK_SECRET"], "external_call_made": False})
                    return
                sig_hdr = (self._hdr("X-Razorpay-Signature") or "").strip().lower()
                if not sig_hdr or len(sig_hdr) != 64:
                    self._json(401, {"ok": False, "code": "INVALID_SIGNATURE"})
                    return
                import hmac as _hmac
                exp_sig = _hmac.new(wh_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                if not _hmac.compare_digest(exp_sig, sig_hdr):
                    self._json(401, {"ok": False, "code": "INVALID_SIGNATURE"})
                    return
                evt = parse_strict_json_bytes(raw)
                eid = str(evt.get("event_id") or self._hdr("X-Razorpay-Event-Id") or "").strip()
                etype = str(evt.get("type") or evt.get("event") or "").strip()
                if not eid or not etype:
                    raise ValueError("Webhook event_id/X-Razorpay-Event-Id and event/type are required")
                pg_oid: str | None = str(evt.get("order_id") or "").strip() or None
                pg_pid: str | None = str(evt.get("payment_id") or "").strip() or None
                amt_p: int | None = None
                cur_s: str | None = None
                if isinstance(evt.get("amount_paise"), int) and not isinstance(evt.get("amount_paise"), bool):
                    amt_p = int(evt["amount_paise"])
                if isinstance(evt.get("currency"), str) and evt["currency"].strip():
                    cur_s = evt["currency"].strip().upper()
                payload_obj = evt.get("payload")
                if isinstance(payload_obj, dict):
                    pay_ent = ((payload_obj.get("payment") or {}).get("entity") or {}) if isinstance(payload_obj.get("payment"), dict) else {}
                    if isinstance(pay_ent, dict):
                        pg_oid = pg_oid or (str(pay_ent.get("order_id") or "").strip() or None)
                        pg_pid = pg_pid or (str(pay_ent.get("id") or "").strip() or None)
                        if amt_p is None and isinstance(pay_ent.get("amount"), int) and not isinstance(pay_ent.get("amount"), bool):
                            amt_p = int(pay_ent["amount"])
                        if cur_s is None and isinstance(pay_ent.get("currency"), str) and pay_ent["currency"].strip():
                            cur_s = pay_ent["currency"].strip().upper()
                    ref_ent = ((payload_obj.get("refund") or {}).get("entity") or {}) if isinstance(payload_obj.get("refund"), dict) else {}
                    if isinstance(ref_ent, dict):
                        if not pg_oid and ref_ent.get("order_id"):
                            pg_oid = str(ref_ent.get("order_id") or "").strip() or None
                        if not pg_pid and ref_ent.get("payment_id"):
                            pg_pid = str(ref_ent.get("payment_id") or "").strip() or None
                wres = self.server.store.apply_billing_webhook_event(
                    event_id=eid,
                    event_type=etype,
                    pg_order_id=pg_oid,
                    pg_payment_id=pg_pid,
                    amount_paise=amt_p,
                    currency=cur_s,
                )
                self._json(200, wres)
                return
            if path == "/api/v2/integrations/readiness" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                if u["role"] != "FIRM_OWNER":
                    raise AuthError(403, "FORBIDDEN", "Workspace owner role required for integration readiness")
                self._json(200, {"ok": True, "readiness": integrations_readiness()})
                return
            if path == "/api/v2/admin/budget-status" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                if u["role"] != "FIRM_OWNER":
                    raise AuthError(403, "FORBIDDEN", "Workspace owner role required for budget status")
                raw_yr = (qs.get("year") or [""])[0].strip()
                yr_override: int | None = None
                if raw_yr:
                    if not RE_ASCII_DIGITS.fullmatch(raw_yr) or not (2025 <= int(raw_yr) <= 2099):
                        raise ValueError("year must be an integer between 2025 and 2099")
                    yr_override = int(raw_yr)
                cur = check_upcoming_period(CPP_DIR, year=yr_override)
                nxt = check_upcoming_period(CPP_DIR, year=int(cur["check_year"]) + 1)
                packs: list[dict[str, Any]] = []
                if CPP_DIR.is_dir():
                    for fp in sorted(CPP_DIR.glob("params_*.json")):
                        try:
                            obj = load_strict_params(fp)
                            packs.append({
                                "file": fp.name,
                                "period": str(obj.get("period") or ""),
                                "assessment_year": str(obj.get("assessment_year") or ""),
                                "act": str(obj.get("act") or ""),
                                "status": str(obj.get("status") or "DRAFT_UNAPPROVED"),
                                "ruleset_sha256": canonical_sha256(obj),
                            })
                        except (OSError, ValueError):
                            packs.append({
                                "file": fp.name,
                                "period": "INVALID",
                                "assessment_year": "",
                                "act": "",
                                "status": "INVALID_JSON",
                                "ruleset_sha256": "",
                            })
                self._json(200, {
                    "ok": True,
                    "budget_status": {
                        "current": cur,
                        "upcoming": nxt,
                        "alert_needed": bool(cur["alert_needed"] or nxt["alert_needed"]),
                        "loaded_packs": packs,
                        "email_alert_workflow_url": "https://github.com/kunalkushwah9999/tax/actions/workflows/budget_watch.yml",
                        "approval_pr_workflow_url": "https://github.com/kunalkushwah9999/tax/actions/workflows/budget_apply_approval.yml",
                        "claims": {
                            "auto_scrape_enabled": False,
                            "auto_deploy_enabled": False,
                            "production_ready": False,
                        },
                    },
                })
                return
            if path == "/api/v2/presets" and self.command == "GET":
                ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
                self._json(200, {
                    "presets": list_presets(),
                    "server_date_ist": ist_now,
                    "period_deadlines": self._period_deadlines_map(),
                })
                return

            # --- Auth ---
            if path == "/api/v2/auth/register" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                res = self.server.store.register(
                    email=str(body.get("email") or ""),
                    password=str(body.get("password") or ""),
                    display_name=str(body.get("display_name") or "Taxpayer"),
                    account_kind=str(body.get("account_kind") or "INDIVIDUAL"),
                    workspace_name=_parse_opt_str_id(body.get("workspace_name"), "workspace_name"),
                )
                out = filter_response("auth_session", {
                    "ok": True,
                    "user": serialize_user(res["user"]),
                    "idle_timeout_s": IDLE_TIMEOUT_MS // 1000,
                    "step_up_active": False,
                })
                self._json(201, out, self._auth_response_headers(res["access_token"]))
                return
            if path == "/api/v2/auth/login" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                totp_in = body.get("totp_code")
                res = self.server.store.login(
                    str(body.get("email") or ""),
                    str(body.get("password") or ""),
                    totp_code=(str(totp_in) if totp_in is not None else None),
                )
                out = filter_response("auth_session", {
                    "ok": True,
                    "user": serialize_user(res["user"]),
                    "idle_timeout_s": IDLE_TIMEOUT_MS // 1000,
                    "step_up_active": False,
                })
                self._json(200, out, self._auth_response_headers(res["access_token"]))
                return
            if path == "/api/v2/auth/password-reset/request" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth_reset:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                email_in = str(body.get("email") or "").strip().lower()
                raw_tok = self.server.store.issue_action_token(email_in, "PASSWORD_RESET")
                mailer = getattr(self.server, "action_token_mailer", None)
                if raw_tok is not None and callable(mailer):
                    mailer(email_in, "PASSWORD_RESET", raw_tok)
                self._json(200, {"ok": True, "message": "If an account exists for that email, a password reset link has been queued."})
                return
            if path == "/api/v2/auth/password-reset/confirm" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth_reset:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                out = self.server.store.confirm_password_reset(
                    str(body.get("token") or ""),
                    str(body.get("new_password") or ""),
                )
                self._json(200, out)
                return
            if path == "/api/v2/auth/email-verify/request" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth_verify:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                email_in = str(body.get("email") or "").strip().lower()
                raw_tok = self.server.store.issue_action_token(email_in, "EMAIL_VERIFY")
                mailer = getattr(self.server, "action_token_mailer", None)
                if raw_tok is not None and callable(mailer):
                    mailer(email_in, "EMAIL_VERIFY", raw_tok)
                self._json(200, {"ok": True, "message": "If an unverified account exists for that email, a verification link has been queued."})
                return
            if path == "/api/v2/auth/email-verify/confirm" and self.command == "POST":
                ok_au, retry_au = self.server.auth_limiter.allow(f"auth_verify:{ip}")
                if not ok_au:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many auth requests; retry in {retry_au}s", self._req_id), {"Retry-After": str(retry_au)})
                    return
                body = parse_strict_json_bytes(raw)
                out = self.server.store.confirm_email_verification(str(body.get("token") or ""))
                self._json(200, out)
                return
            if path == "/api/v2/auth/totp/status" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, self.server.store.totp_status(u["tenant_id"], u["id"]))
                return
            if path == "/api/v2/auth/totp/setup" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                ok_tp, retry_tp = self.server.totp_limiter.allow(f"totp:{u['id']}:{ip}")
                if not ok_tp:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many 2FA requests; retry in {retry_tp}s", self._req_id), {"Retry-After": str(retry_tp)})
                    return
                self._json(200, self.server.store.totp_setup(u["tenant_id"], u["id"]))
                return
            if path == "/api/v2/auth/totp/enable" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                ok_tp, retry_tp = self.server.totp_limiter.allow(f"totp:{u['id']}:{ip}")
                if not ok_tp:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many 2FA requests; retry in {retry_tp}s", self._req_id), {"Retry-After": str(retry_tp)})
                    return
                body = parse_strict_json_bytes(raw)
                self._json(200, self.server.store.totp_enable(
                    u["tenant_id"],
                    u["id"],
                    str(body.get("password") or ""),
                    str(body.get("code") or ""),
                    keep_token_hash=u["token_hash"],
                ))
                return
            if path == "/api/v2/auth/totp/disable" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                ok_tp, retry_tp = self.server.totp_limiter.allow(f"totp:{u['id']}:{ip}")
                if not ok_tp:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many 2FA requests; retry in {retry_tp}s", self._req_id), {"Retry-After": str(retry_tp)})
                    return
                body = parse_strict_json_bytes(raw)
                self._json(200, self.server.store.totp_disable(
                    u["tenant_id"],
                    u["id"],
                    str(body.get("password") or ""),
                    str(body.get("code") or ""),
                    keep_token_hash=u["token_hash"],
                ))
                return
            if path == "/api/v2/auth/logout" and self.command == "POST":
                _u, tok, src = self._auth_user(require=False)
                self._enforce_csrf(src)
                self.server.store.logout(tok)
                self._json(200, {"ok": True}, {"Set-Cookie": self._set_cookie("", clear=True)})
                return
            if path == "/api/v2/auth/me" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=False)
                if u is None:
                    self._json(200, filter_response("auth_me", {
                        "authenticated": False,
                        "user": None,
                        "idle_timeout_s": IDLE_TIMEOUT_MS // 1000,
                        "step_up_active": False,
                    }))
                else:
                    self._json(200, filter_response("auth_me", {
                        "authenticated": True,
                        "user": serialize_user(u),
                        "idle_timeout_s": IDLE_TIMEOUT_MS // 1000,
                        "step_up_active": bool(u.get("step_up_active")),
                    }))
                return
            if path == "/api/v2/reveal" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                ok_rv, retry_rv = self.server.reveal_limiter.allow(f"rv:{u['id']}:{ip}")
                if not ok_rv:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many reveal requests; retry in {retry_rv}s", self._req_id), {"Retry-After": str(retry_rv)})
                    return
                body = parse_strict_json_bytes(raw)
                unknown = set(body.keys()) - {"field_class", "record_id", "password"}
                if unknown:
                    raise ValueError(f"Unexpected fields in reveal request: {sorted(unknown)}")
                pw = body.get("password")
                if pw is not None and not isinstance(pw, str):
                    raise ValueError("password must be a string")
                res = self.server.store.reveal_pii(
                    u["tenant_id"],
                    u["id"],
                    u["role"],
                    u["token_hash"],
                    field_class=str(body.get("field_class") or ""),
                    record_id=str(body.get("record_id") or ""),
                    password=pw,
                )
                self._json(200, filter_response("reveal", res), {"X-Contains-Personal-Data": "true"})
                return

            # --- Public Core Engine, Optimizer, Importers, Planners & Notice Doctor (F9 Free Preview) ---
            if path == "/api/v2/compute" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = self._compute_bundle(body)
                self._json(200 if res.get("ok") else 422, scrub_nested(res))
                return
            if path == "/api/v2/compute/verified" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                ri_v1 = body.get("return_input_v1")
                if ri_v1 is not None and not isinstance(ri_v1, dict):
                    raise ValueError("return_input_v1 must be a JSON object")
                req_obj = body.get("return_data") if "return_data" in body else (ri_v1 if ri_v1 is not None else body)
                if not isinstance(req_obj, dict):
                    raise ValueError("return_data must be a JSON object")
                self._validate_non_negative_salary(req_obj)
                per = body.get("period")
                if per is not None and not isinstance(per, str):
                    raise ValueError("period must be a string")
                res = cross_verify_return(
                    req_obj,
                    self.server.registry,
                    return_input_v1=ri_v1,
                    period=per,
                    ledger=self.server.verifier_ledger,
                )
                status_code = 200 if res.get("case_state") in ("VERIFIED_AUTOMATED", "CALCULATED_UNAPPROVED", "CA_REVIEW_REQUIRED") else 422
                self._json(status_code, res)
                return
            if path == "/api/v2/verifier/metrics" and self.command == "GET":
                self._json(200, self.server.verifier_ledger.snapshot())
                return
            if path == "/api/v2/rules/catalog" and self.command == "GET":
                self._json(200, self.server.rule_registry.catalog_summary())
                return
            if path == "/api/v2/complex/solve" and self.command == "POST":
                u, _, _ = self._auth_user(require=False)
                tenant_scope = str(u["tenant_id"]) if u is not None else "demo_public"
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                if isinstance(body.get("return_data"), dict):
                    self._validate_non_negative_salary(body["return_data"])
                explicit_lots = body.get("loss_ledger_lots")
                if explicit_lots is not None:
                    if not isinstance(explicit_lots, list):
                        raise ValueError("loss_ledger_lots must be a JSON array")
                    lots_arg = explicit_lots
                elif u is not None:
                    lots_arg = self.server.store.list_loss_entries(tenant_scope)
                else:
                    lots_arg = None
                res = solve_complex_tax_case(
                    body,
                    self.server.registry,
                    self.server.dag_orchestrator,
                    tenant_scope=tenant_scope,
                    loss_ledger_lots=lots_arg,
                )
                self._json(200 if res.get("ok") else 422, res)
                return
            if path == "/api/v2/advisor/demo" and self.command == "GET":
                self._json(200, {"ok": True, "demo": DEMO_ADVISOR_PAYLOAD})
                return
            if path == "/api/v2/advisor/critical-check" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                if isinstance(body.get("return_data"), dict):
                    self._validate_non_negative_salary(body["return_data"])
                self._json(200, run_critical_advisor(body, self.server.registry))
                return
            if path == "/api/v2/orchestrate/deep-check" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                case_obj = _validate_orchestrate_payload(body)
                out = orchestrate_tax_case(case_obj)
                self._json(200, scrub_nested(out))
                return
            if path == "/api/v2/complex/demo" and self.command == "GET":
                self._json(200, {"ok": True, "demo": DEMO_COMPLEX_PAYLOAD})
                return
            if path == "/api/v2/dag/execute" and self.command == "POST":
                u, _, _ = self._auth_user(require=False)
                # Server-derived tenant_scope prevents cross-tenant cache probing!
                tenant_scope = str(u["tenant_id"]) if u is not None else "demo_public"
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                ri_v1 = body.get("return_input_v1")
                if ri_v1 is not None and not isinstance(ri_v1, dict):
                    raise ValueError("return_input_v1 must be a JSON object")
                req_obj = body.get("return_data") if "return_data" in body else (ri_v1 if ri_v1 is not None else body)
                if not isinstance(req_obj, dict):
                    raise ValueError("return_data must be a JSON object")
                self._validate_non_negative_salary(req_obj)
                per = body.get("period")
                inc_dt = body.get("income_date")
                if per is not None and not isinstance(per, str):
                    raise ValueError("period must be a string")
                if inc_dt is not None and not isinstance(inc_dt, str):
                    raise ValueError("income_date must be a string")
                # Auto-hydrate persistent tenant loss_ledger_entries for authenticated callers
                # (never mixes anonymous demo rows across tenants unless caller explicitly passes loss_ledger_lots).
                explicit_lots = body.get("loss_ledger_lots")
                if explicit_lots is not None:
                    if not isinstance(explicit_lots, list):
                        raise ValueError("loss_ledger_lots must be a JSON array")
                    lots_for_dag = explicit_lots
                elif u is not None:
                    lots_for_dag = self.server.store.list_loss_entries(tenant_scope)
                else:
                    lots_for_dag = None
                dag_res = self.server.dag_orchestrator.execute(
                    req_obj,
                    tenant_scope=tenant_scope,
                    period=per,
                    income_date=inc_dt,
                    return_input_v1=ri_v1,
                    loss_ledger_lots=lots_for_dag,
                )
                code = 200 if dag_res.get("case_state") in ("VERIFIED_AUTOMATED", "CALCULATED_UNAPPROVED", "CA_REVIEW_REQUIRED") else 422
                self._json(code, dag_res)
                return
            if path == "/api/v2/ais/reconcile" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                rep = reconcile_ais(body.get("return_data") or {}, body.get("ais") or {})
                self._json(200, {"ok": True, "ais_report": rep})
                return
            if path == "/api/v2/notice/triage" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                rep = triage_notice(body)
                self._json(200, {"ok": True, "notice_report": rep})
                return
            if path == "/api/v2/notice/draft-reply" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                draft = build_notice_reply_draft(
                    body,
                    taxpayer_label=str(body.get("taxpayer_label") or "Taxpayer"),
                    period=str(body.get("period") or "FY2025-26"),
                )
                self._json(200, {"ok": True, "draft": draft})
                return
            if path == "/api/v2/import/demos" and self.command == "GET":
                self._json(200, {"broker_pnl_csv": DEMO_BROKER_CSV, "fifo_tradebook_csv": DEMO_FIFO_TRADEBOOK_CSV})
                return
            if path == "/api/v2/import/broker-csv" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "imported": parse_broker_pnl_csv(str(body.get("csv_text") or ""))})
                return
            if path == "/api/v2/import/form16" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "imported": parse_form16_payload(str(body.get("raw_text") or ""))})
                return
            if path == "/api/v2/import/ais" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "ais": parse_ais_statement(str(body.get("raw_text") or ""))})
                return
            if path == "/api/v2/import/bank-interest" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "imported": parse_bank_interest_csv(str(body.get("csv_text") or ""))})
                return
            if path == "/api/v2/import/corporate-actions" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "result": apply_corporate_actions_to_lots(body.get("lots"), body.get("actions"))})
                return
            if path == "/api/v2/import/foreign-rsu-ttbr" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "result": compute_foreign_rsu_ttbr(body.get("events"))})
                return
            if path == "/api/v2/import/document-pdf" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                kind = str(body.get("doc_kind") or "FORM16").strip().upper()
                if kind not in ("FORM16", "CAS"):
                    raise ValueError(f"Unsupported doc_kind {kind!r} (expected FORM16 or CAS)")
                raw_text = str(body.get("raw_text") or "").strip()
                method = "direct_text"
                if not raw_text:
                    raw_b64 = body.get("pdf_base64")
                    if raw_b64 is None:
                        b64 = ""
                    elif isinstance(raw_b64, str):
                        b64 = raw_b64.strip()
                    else:
                        raise ValueError("pdf_base64 must be a base64 string")
                    if "," in b64 and b64.startswith("data:"):
                        b64 = b64.split(",", 1)[1]
                    b64_clean = "".join(ch for ch in b64 if ch not in "\r\n\t ")
                    try:
                        pdf_bytes = base64.b64decode(b64_clean.encode("ascii"), validate=True) if b64_clean else b""
                    except (ValueError, UnicodeEncodeError) as exc:
                        raise ValueError("Invalid base64 encoding in pdf_base64") from exc
                    ext = extract_text_from_pdf_bytes(pdf_bytes)
                    if not ext["ok"]:
                        self._json(422, {"ok": False, "error": ext["code"], "message": ext["message"]})
                        return
                    raw_text = ext["text"]
                    method = str(ext["method"])
                parsed_doc = parse_cas_text(raw_text) if kind == "CAS" else parse_form16_text(raw_text)
                resp_doc: dict[str, Any] = {"ok": True, "extract_method": method, "doc_kind": kind, "imported": parsed_doc}
                if method == "tesseract_local_ocr":
                    resp_doc["ocr_avg_confidence"] = ext.get("ocr_avg_confidence")
                    resp_doc["low_confidence_count"] = ext.get("low_confidence_count")
                    resp_doc["low_confidence_tokens"] = ext.get("low_confidence_tokens")
                self._json(200, resp_doc)
                return
            if path == "/api/v2/import/document-image" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                kind = str(body.get("doc_kind") or "FORM16").strip().upper()
                if kind not in ("FORM16", "CAS"):
                    raise ValueError(f"Unsupported doc_kind {kind!r} (expected FORM16 or CAS)")
                raw_b64 = body.get("image_base64")
                if not isinstance(raw_b64, str) or not raw_b64.strip():
                    raise ValueError("image_base64 must be a non-empty base64 string")
                b64 = raw_b64.strip()
                if "," in b64 and b64.startswith("data:"):
                    b64 = b64.split(",", 1)[1]
                b64_clean = "".join(ch for ch in b64 if ch not in "\r\n\t ")
                try:
                    img_bytes = base64.b64decode(b64_clean.encode("ascii"), validate=True)
                except (ValueError, UnicodeEncodeError) as exc:
                    raise ValueError("Invalid base64 encoding in image_base64") from exc
                ext = extract_text_from_image_bytes(img_bytes)
                if not ext["ok"]:
                    code = str(ext["code"])
                    if code in ("NOT_A_SUPPORTED_IMAGE", "IMAGE_TOO_LARGE", "INVALID_PNG_HEADER", "IMAGE_DIMENSIONS_TOO_LARGE"):
                        self._json(422, {"ok": False, "error": code, "message": ext["message"]})
                        return
                    empty_imp = parse_cas_text("") if kind == "CAS" else parse_form16_text("")
                    self._json(200, {
                        "ok": True,
                        "extract_method": "manual_photo_review",
                        "ocr_available": bool(ext.get("ocr_engine_available", False)),
                        "ocr_code": code,
                        "image_format": ext.get("format"),
                        "doc_kind": kind,
                        "message": ext["message"],
                        "imported": empty_imp,
                        "human_confirmation_required": True,
                        "auto_applied_to_tax_engine": False,
                    })
                    return
                parsed_doc = parse_cas_text(ext["text"]) if kind == "CAS" else parse_form16_text(ext["text"])
                resp_img: dict[str, Any] = {
                    "ok": True,
                    "extract_method": str(ext["method"]),
                    "ocr_available": True,
                    "image_format": ext.get("format"),
                    "doc_kind": kind,
                    "imported": parsed_doc,
                    "ocr_avg_confidence": ext.get("ocr_avg_confidence"),
                    "low_confidence_count": ext.get("low_confidence_count"),
                    "low_confidence_tokens": ext.get("low_confidence_tokens"),
                    "human_confirmation_required": True,
                    "auto_applied_to_tax_engine": False,
                }
                self._json(200, resp_img)
                return
            if path == "/api/v2/eri/preflight" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, bundle)
                    return
                payload = body.get("return_data") if "return_data" in body else body
                pf = validate_itr_preflight(
                    payload,
                    bundle,
                    body.get("filing_meta") if isinstance(body.get("filing_meta"), dict) else {},
                    allow_synthetic_pan=_parse_strict_bool(body.get("sandbox_submit"), False),
                )
                sandbox_res = None
                if _parse_strict_bool(body.get("sandbox_submit"), False):
                    draft_json = build_draft_itr_schedule_json(payload, bundle)
                    sandbox_res = self.server.eri_sandbox.submit_draft(draft_json, pf)
                self._json(200, {"ok": True, "preflight": pf, "sandbox_receipt": sandbox_res})
                return
            if path == "/api/v2/ca/signoff-packet" and self.command == "GET":
                per = (qs.get("period") or ["FY2025-26"])[0]
                self._json(200, {"ok": True, "packet": build_ca_review_packet(self.server.registry, period=per)})
                return
            if path == "/api/v2/ca/signoff-validate" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                raw_cid = body.get("case_id")
                raw_per = body.get("period")
                raw_exp = body.get("expected_output_sha256")
                if raw_cid is not None and not isinstance(raw_cid, str):
                    raise ValueError("case_id must be a string")
                if raw_per is not None and not isinstance(raw_per, str):
                    raise ValueError("period must be a string")
                if raw_exp is not None and not isinstance(raw_exp, str):
                    raise ValueError("expected_output_sha256 must be a string")
                cid = (raw_cid or "").strip()
                per = (raw_per or "FY2025-26").strip()
                expected_sha = (
                    compute_expected_case_sha256(self.server.registry, cid, per)
                    if cid
                    else (raw_exp or "")
                )
                res = verify_signoff_record(body, expected_sha)
                self._json(200, {"ok": True, "validation": res})
                return

            # --- GST & TDS Business Compliance Suite (Draft Preparation — NOT GSTN/TRACES Filed) ---
            if path == "/api/v2/gst/demo" and self.command == "GET":
                self._json(200, {"ok": True, "demo": DEMO_GST_PAYLOAD})
                return
            if path == "/api/v2/gst/validate-gstin" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                self._json(200, {"ok": True, "result": validate_gstin(str(body.get("gstin") or ""))})
                return
            if path == "/api/v2/gst/dukaan-monthly" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                allowed_k = {"sales_taxable", "gst_rate_pct", "inter_state", "itc_books_total", "itc_in_2b", "is_qrmp", "month_label"}
                extra_k = sorted(set(body.keys()) - allowed_k)
                if extra_k:
                    raise ValueError(f"Unknown field(s): {', '.join(extra_k[:5])}")
                sales = _parse_money_strict(body.get("sales_taxable"), "sales_taxable")
                if sales < Decimal("0"):
                    raise ValueError("sales_taxable must be non-negative")
                rate_raw = body.get("gst_rate_pct", "18")
                if isinstance(rate_raw, bool) or not isinstance(rate_raw, (str, int)):
                    raise ValueError("gst_rate_pct must be one of 0, 0.25, 3, 5, 12, 18, 28, 40 (string/int)")
                try:
                    rate_d = Decimal(str(rate_raw).strip())
                except Exception as exc:
                    raise ValueError("gst_rate_pct must be a valid GST slab number") from exc
                if rate_d not in (
                    Decimal("0"), Decimal("0.25"), Decimal("3"), Decimal("5"),
                    Decimal("12"), Decimal("18"), Decimal("28"), Decimal("40"),
                ):
                    raise ValueError("gst_rate_pct must be one of 0, 0.25, 3, 5, 12, 18, 28, 40 (string/int)")
                inter_state = _parse_strict_bool(body.get("inter_state"), False)
                is_qrmp = _parse_strict_bool(body.get("is_qrmp"), False)
                itc_books = _parse_money_strict(body.get("itc_books_total", "0.00"), "itc_books_total")
                itc_2b = _parse_money_strict(body.get("itc_in_2b", "0.00"), "itc_in_2b")
                if itc_books < Decimal("0") or itc_2b < Decimal("0"):
                    raise ValueError("itc_books_total and itc_in_2b must be non-negative")
                month_lbl = str(body.get("month_label") or "Current Month")[:32]
                out_total = (sales * rate_d / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if inter_state:
                    oi, oc, os_ = out_total, Decimal("0.00"), Decimal("0.00")
                    ci, cc, cs = itc_2b, Decimal("0.00"), Decimal("0.00")
                else:
                    half_out = (out_total / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    oi, oc, os_ = Decimal("0.00"), half_out, out_total - half_out
                    half_itc = (itc_2b / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    ci, cc, cs = Decimal("0.00"), half_itc, itc_2b - half_itc
                from autoca.backend.gst_engine import apply_rule_88a_itc_setoff as _r88a
                setoff = _r88a(oi, oc, os_, ci, cc, cs)
                cash_at_risk = max(Decimal("0.00"), itc_books - itc_2b)
                due_note = (
                    "QRMP quarterly: GSTR-3B 22nd/24th of month after quarter (monthly PMT-06 challan by 25th)."
                    if is_qrmp else
                    "Monthly: GSTR-1 by 11th, GSTR-3B by 20th of next month (verify notified date on GST portal)."
                )
                msg_en = (
                    f"{month_lbl}: Output GST Rs {out_total:.2f}, net cash payable Rs {setoff['cash_payable']['total']}. "
                    f"ITC cash-at-risk from missing 2B bills: Rs {cash_at_risk:.2f}."
                )
                msg_hi = (
                    f"{month_lbl}: Kul GST Rs {out_total:.2f}, nakad jama Rs {setoff['cash_payable']['total']}. "
                    f"GSTR-2B me bill na hone se Rs {cash_at_risk:.2f} ka ITC atka hai — supplier ko yaad dilayein."
                )
                self._json(200, {
                    "ok": True,
                    "draft_only": True,
                    "status": "DRAFT_UNFILED_NOT_FILED_WITH_GSTN",
                    "filed_with_gstn": False,
                    "month_label": month_lbl,
                    "output_gst": {"igst": f"{oi:.2f}", "cgst": f"{oc:.2f}", "sgst": f"{os_:.2f}", "total": f"{out_total:.2f}"},
                    "itc_books_total": f"{itc_books:.2f}",
                    "itc_verified_2b": f"{itc_2b:.2f}",
                    "itc_cash_at_risk": f"{cash_at_risk:.2f}",
                    "rule_88a_setoff": setoff,
                    "due_date_note": due_note,
                    "summary_en": msg_en,
                    "summary_hi": msg_hi,
                    "claims": {"approved": False, "filing_ready": False, "filed_with_gstn": False, "ca_reviewed": False},
                })
                return
            if path == "/api/v2/gst/prepare-and-reconcile" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                sup_gstin = str(body.get("supplier_gstin") or "")
                out_invs = body.get("outward_invoices") if body.get("outward_invoices") is not None else []
                pb_invs = body.get("purchase_books") if body.get("purchase_books") is not None else []
                g2b_invs = body.get("gstr2b_invoices") if body.get("gstr2b_invoices") is not None else []
                if not (isinstance(out_invs, list) and isinstance(pb_invs, list) and isinstance(g2b_invs, list)):
                    raise ValueError("Invoice collections must be JSON arrays")
                if not (
                    all(isinstance(x, dict) for x in out_invs)
                    and all(isinstance(x, dict) for x in pb_invs)
                    and all(isinstance(x, dict) for x in g2b_invs)
                ):
                    raise ValueError("Each invoice entry must be a JSON object")
                g1 = prepare_gstr1(sup_gstin, out_invs)
                raw_tol = body.get("tolerance_inr")
                tol = _parse_money_strict("10.00" if raw_tol in (None, "") else raw_tol, "tolerance_inr")
                g3 = reconcile_gstr2b_and_3b(g1["totals"], pb_invs, g2b_invs, tolerance_inr=tol)
                self._json(200, {"ok": True, "gstr1": g1, "gstr3b_recon": g3})
                return
            if path == "/api/v2/tds/compute" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                raw_sb = body.get("single_bill_amount")
                sb = _parse_money_strict(raw_sb, "single_bill_amount") if raw_sb not in (None, "") else None
                res = compute_tds_compliance(
                    str(body.get("section") or "194J_PROF"),
                    _parse_money_strict(body.get("amount"), "amount"),
                    pan_available=_parse_strict_bool(body.get("pan_available"), True),
                    months_late_deduct=_parse_strict_int(body.get("months_late_deduct"), "months_late_deduct", 0),
                    months_late_deposit=_parse_strict_int(body.get("months_late_deposit"), "months_late_deposit", 0),
                    days_late_return_234e=_parse_strict_int(body.get("days_late_return_234e"), "days_late_return_234e", 0),
                    single_bill_amount=sb,
                    is_specified_person=_parse_strict_bool(body.get("is_specified_person"), True),
                )
                self._json(200, {"ok": True, "tds": res})
                return
            if path == "/api/v2/tcs/compute" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = compute_tcs_compliance(
                    str(body.get("section") or "206C_1G_LRS_OTHER"),
                    _parse_money_strict(body.get("amount"), "amount"),
                    period=str(body.get("period") or "FY2025-26"),
                    pan_available=_parse_strict_bool(body.get("pan_available"), True),
                )
                self._json(200, {"ok": True, "tcs": res})
                return
            if path == "/api/v2/tds/quarterly-draft" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = build_quarterly_tds_summary(
                    str(body.get("form_type") or "26Q"),
                    str(body.get("quarter") or "Q1"),
                    str(body.get("period") or "FY2025-26"),
                    body.get("deductions") if body.get("deductions") is not None else [],
                )
                self._json(200, {"ok": True, "summary": res})
                return
            if path == "/api/v2/gst/einvoice-validate" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                doc = body.get("invoice") if "invoice" in body else body
                self._json(200, {"ok": True, "validation": validate_einvoice_inv01_draft(doc)})
                return
            if path == "/api/v2/gst/gstr9-draft" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "summary": build_gstr9_annual_summary(
                    body.get("monthly_gstr1") if body.get("monthly_gstr1") is not None else [],
                    body.get("monthly_gstr3b") if body.get("monthly_gstr3b") is not None else [],
                    fy=str(body.get("fy") or "FY2025-26"),
                )})
                return
            if path == "/api/v2/tds/fvu-precheck" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                self._json(200, {"ok": True, "precheck": validate_tds_fvu_draft_lines(
                    str(body.get("deductor_tan") or ""),
                    body.get("challans") if body.get("challans") is not None else [],
                    body.get("deductee_lines") if body.get("deductee_lines") is not None else [],
                    form_type=str(body.get("form_type") or "26Q"),
                )})
                return
            if path == "/api/v2/tds/draft-statement-text" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                res = build_tds_draft_statement_text(
                    str(body.get("deductor_tan") or ""),
                    body.get("challans") if body.get("challans") is not None else [],
                    body.get("deductee_lines") if body.get("deductee_lines") is not None else [],
                    form_type=str(body.get("form_type") or "26Q"),
                    quarter=str(body.get("quarter") or "Q1"),
                    period=str(body.get("period") or "FY2025-26"),
                )
                self._json(200 if res["ok"] else 422, res)
                return
            if path == "/api/v2/losses":
                u, _tok, src = self._auth_user(require=False)
                self._enforce_csrf(src)
                tid = u["tenant_id"] if u else "ten_local_demo"
                uid = u["id"] if u else None
                if self.command == "GET":
                    self._json(200, {"ok": True, "items": self.server.store.list_loss_entries(tid), "tenant_scope": "PRIVATE" if u else "DEMO_PUBLIC"})
                    return
                if self.command == "POST":
                    body = parse_strict_json_bytes(raw)
                    entry = self.server.store.add_loss_entry(
                        tid,
                        uid,
                        origin_fy=str(body.get("origin_fy") or "FY2024-25"),
                        loss_type=str(body.get("loss_type") or "LTCL"),
                        amount=str(body.get("amount") if body.get("amount") is not None else ""),
                        filed_within_due_date=_parse_strict_bool(body.get("filed_within_due_date"), True),
                    )
                    self._json(201, {"ok": True, "entry": entry})
                    return
            if path.startswith("/api/v2/losses/") and self.command == "DELETE":
                u, _tok, src = self._auth_user(require=False)
                self._enforce_csrf(src)
                if u is not None and u["role"] == "STAFF":
                    raise AuthError(403, "FORBIDDEN", "Only workspace owner can delete loss ledger entries")
                tid = u["tenant_id"] if u else "ten_local_demo"
                uid = u["id"] if u else None
                lot_id = path.split("/", 4)[4]
                if not self.server.store.delete_loss_entry(tid, uid, lot_id):
                    self._err(404, "NOT_FOUND", "Loss ledger entry not found")
                    return
                self._send(204, b"", "application/json")
                return
            if path == "/api/v2/compliance/calendar" and self.command == "GET":
                per = (qs.get("period") or ["FY2025-26"])[0]
                self._json(200, {"ok": True, "period": per, "items": build_compliance_calendar(per)})
                return
            if path == "/api/v2/plan/advance-tax" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, bundle)
                    return
                self._json(200, {"ok": True, "advance_tax_schedule": bundle["advance_tax_schedule"]})
                return
            if path == "/api/v2/plan/ctc" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                ctc = _parse_money_strict(body.get("gross_ctc"), "gross_ctc")
                rent = _parse_money_strict(body.get("rent_paid_annual"), "rent_paid_annual")
                metro = _parse_strict_bool(body.get("metro_city"), True)
                period = str(body.get("period") or "FY2025-26")
                self._json(200, optimize_ctc_structure(ctc, metro, rent, self.server.registry.get(period)))
                return
            if path == "/api/v2/plan/itru" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                addl_tax = _parse_money_strict(body.get("additional_tax_payable"), "additional_tax_payable")
                addl_int = _parse_money_strict(body.get("additional_interest"), "additional_interest")
                months = _parse_strict_int(body.get("months_after_ay_end"), "months_after_ay_end", 0)
                reducing = _parse_strict_bool(body.get("is_reducing_liability_or_refund"), False)
                self._json(200, estimate_itru_140b(addl_tax, addl_int, months, is_reducing_liability_or_refund=reducing))
                return
            if path == "/api/v2/export/itr-draft" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, scrub_nested(bundle))
                    return
                payload = body.get("return_data") if "return_data" in body else body
                self._json(200, scrub_nested(build_draft_itr_schedule_json(payload, bundle)))
                return
            if path == "/api/v2/export/preview" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, scrub_nested(bundle))
                    return
                bundle["id"] = "preview"
                bundle["label"] = str(body.get("label") or "Live Draft Preview")[:120]
                self._send(200, render_a4_report(scrub_nested(bundle)).encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": EXPORT_CSP})
                return

            # --- Returns Vault (uses authenticated tenant OR frictionless ten_local_demo when anon) ---
            if path == "/api/v2/returns":
                u, _tok, src = self._auth_user(require=False)
                self._enforce_csrf(src)
                tid = u["tenant_id"] if u else "ten_local_demo"
                uid = u["id"] if u else None
                if self.command == "GET":
                    self._json(200, {"items": self.server.store.list_returns(tid), "tenant_scope": "PRIVATE" if u else "LOCAL_DEMO"})
                    return
                if self.command == "POST":
                    body = parse_strict_json_bytes(raw)
                    label = str(body.get("label") or "FY 2025-26 Draft Return")
                    bundle = self._compute_bundle(body)
                    if not bundle.get("ok"):
                        self._json(422, bundle)
                        return
                    bundle["return_data"] = body.get("return_data") if isinstance(body.get("return_data"), dict) else {}
                    meta = self.server.store.save_return(tid, uid, label, bundle, client_id=_parse_opt_str_id(body.get("client_id"), "client_id"))
                    self._json(201, {"ok": True, "saved": meta})
                    return
            if path.startswith("/api/v2/returns/"):
                u, _tok, src = self._auth_user(require=False)
                self._enforce_csrf(src)
                tid = u["tenant_id"] if u else "ten_local_demo"
                uid = u["id"] if u else None
                parts = path.split("/")
                if len(parts) == 5:
                    rid = parts[4]
                    if self.command == "GET":
                        rec = self.server.store.get_return(tid, rid)
                        if rec is None:
                            self._err(404, "NOT_FOUND", "Return not found")
                            return
                        self._json(200, scrub_nested(rec))
                        return
                    if self.command == "DELETE":
                        if u is not None and u["role"] == "STAFF":
                            raise AuthError(403, "FORBIDDEN", "Only workspace owner can permanently delete saved returns")
                        if not self.server.store.delete_return(tid, uid, rid):
                            self._err(404, "NOT_FOUND", "Return not found")
                            return
                        self._send(204, b"", "application/json")
                        return
                if len(parts) == 6 and parts[5] == "export" and self.command == "GET":
                    rid = parts[4]
                    rec = self.server.store.get_return(tid, rid)
                    if rec is None:
                        self._err(404, "NOT_FOUND", "Return not found")
                        return
                    fmt = (qs.get("format") or ["html"])[0].lower()
                    if fmt == "json":
                        self._json(200, scrub_nested(rec))
                        return
                    if fmt == "itr_draft":
                        self._json(200, scrub_nested(build_draft_itr_schedule_json(rec.get("return_data") or {}, rec)))
                        return
                    self._send(200, render_a4_report(scrub_nested(rec)).encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": EXPORT_CSP})
                    return

            # --- Authenticated CA Firm Workspace, Tasks, Jobs, Audit Chain & DPDP ---
            if path == "/api/v2/clients":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if self.command == "GET":
                    paged = self.server.store.list_clients_paged(
                        u["tenant_id"],
                        q=(qs.get("q") or [""])[0],
                        status=(qs.get("status") or [""])[0],
                        category=(qs.get("category") or [""])[0],
                        sort=(qs.get("sort") or ["updated_desc"])[0],
                        limit=_parse_qs_ascii_int(qs, "limit", 50),
                        offset=_parse_qs_ascii_int(qs, "offset", 0),
                    )
                    self._json(200, filter_response("clients_page", {
                        "items": [serialize_client(c) for c in paged["items"]],
                        "total": paged["total"],
                        "limit": paged["limit"],
                        "offset": paged["offset"],
                    }))
                    return
                if self.command == "POST":
                    idem = (self.headers.get("Idempotency-Key") or "").strip() or None
                    body = parse_strict_json_bytes(raw)
                    cli = self.server.store.create_client(
                        tenant_id=u["tenant_id"],
                        actor_uid=u["id"],
                        display_name=str(body.get("display_name") or "New Client"),
                        pan=_parse_opt_str_id(body.get("pan"), "pan"),
                        category=str(body.get("category") or "SALARIED"),
                        status=str(body.get("status") or "INTAKE"),
                        notes=str(body.get("notes") or ""),
                        idem_key=idem,
                        request_sha256=hashlib.sha256(raw).hexdigest(),
                    )
                    replayed = bool(cli.pop("_replayed", False))
                    self._json(201, filter_response("client_one", {"ok": True, "client": serialize_client(cli)}), {"X-Idempotent-Replay": "true"} if replayed else None)
                    return
            if path == "/api/v2/clients/bulk-status" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                body = parse_strict_json_bytes(raw)
                raw_ids = body.get("client_ids")
                if raw_ids is None:
                    raw_ids = []
                if not isinstance(raw_ids, list) or not all(isinstance(x, str) for x in raw_ids):
                    raise ValueError("client_ids must be a JSON array of strings")
                cnt = self.server.store.bulk_update_client_status(
                    u["tenant_id"], u["id"], raw_ids, str(body.get("status") or "")
                )
                self._json(200, {"ok": True, "updated": cnt})
                return
            if path.startswith("/api/v2/clients/"):
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                parts = path.split("/")
                if len(parts) == 5:
                    cid = parts[4]
                    if self.command == "PATCH":
                        body = parse_strict_json_bytes(raw)
                        exp_v = body.get("expected_version")
                        upd = self.server.store.update_client_status(
                            u["tenant_id"],
                            u["id"],
                            cid,
                            str(body.get("status") or ""),
                            expected_version=_parse_strict_int(exp_v, "expected_version") if exp_v is not None else None,
                        )
                        if upd is None:
                            self._err(404, "NOT_FOUND", "Client not found")
                            return
                        self._json(200, filter_response("client_one", {"ok": True, "client": serialize_client(upd)}))
                        return
                    if self.command == "DELETE":
                        if u["role"] == "STAFF":
                            raise AuthError(403, "FORBIDDEN", "Only workspace owner can permanently delete clients")
                        if not self.server.store.delete_client(u["tenant_id"], u["id"], cid):
                            self._err(404, "NOT_FOUND", "Client not found")
                            return
                        self._send(204, b"", "application/json")
                        return
            if path == "/api/v2/tasks":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if self.command == "GET":
                    self._json(200, self.server.store.list_tasks(
                        u["tenant_id"],
                        status=(qs.get("status") or [""])[0],
                        limit=_parse_qs_ascii_int(qs, "limit", 100),
                        offset=_parse_qs_ascii_int(qs, "offset", 0),
                    ))
                    return
                if self.command == "POST":
                    body = parse_strict_json_bytes(raw)
                    tk = self.server.store.create_task(
                        u["tenant_id"],
                        u["id"],
                        str(body.get("title") or ""),
                        client_id=_parse_opt_str_id(body.get("client_id"), "client_id"),
                        task_type=str(body.get("task_type") or "FILING"),
                        due_date=str(body.get("due_date") or ""),
                        priority=str(body.get("priority") or "MEDIUM"),
                        assigned_to=str(body.get("assigned_to") or ""),
                    )
                    self._json(201, {"ok": True, "task": tk})
                    return
            if path.startswith("/api/v2/tasks/"):
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                parts = path.split("/")
                if len(parts) == 5 and self.command == "PATCH":
                    body = parse_strict_json_bytes(raw)
                    upd = self.server.store.update_task_status(u["tenant_id"], u["id"], parts[4], str(body.get("status") or ""))
                    if upd is None:
                        self._err(404, "NOT_FOUND", "Task not found")
                        return
                    self._json(200, {"ok": True, "task": upd})
                    return
            if path == "/api/v2/firm/bulk-recompute" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                body = parse_strict_json_bytes(raw) if raw else {}
                dedup = _parse_opt_str_id(body.get("dedup_key"), "dedup_key")
                job = self.server.store.jobs.enqueue(u["tenant_id"], "BULK_PORTFOLIO_AUDIT", {}, dedup_key=dedup)
                self._json(202, {"ok": True, "job": job})
                return
            if path == "/api/v2/firm/triage-batch" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if u["role"] not in ("FIRM_OWNER", "FIRM_ADMIN", "STAFF"):
                    raise AuthError(403, "FORBIDDEN", "Firm role required for bulk client triage")
                ok_bt, retry_bt = self.server.batch_limiter.allow(f"bt:{u['tenant_id']}:{ip}")
                if not ok_bt:
                    self._json(429, format_error_body("RATE_LIMITED", f"Too many batch triage requests; retry in {retry_bt}s", self._req_id), {"Retry-After": str(retry_bt)})
                    return
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                if set(body.keys()) - {"cases"}:
                    raise ValueError("Only 'cases' key is allowed")
                cases = body.get("cases")
                if not isinstance(cases, list) or not (1 <= len(cases) <= 200):
                    raise ValueError("cases must be a JSON array with 1..200 draft items")
                buckets: dict[str, int] = {
                    "AUTO_DRAFT_VERIFIED_MATH": 0,
                    "ORDER_DEPENDENT_REVIEW": 0,
                    "NEEDS_INFO": 0,
                    "CA_REQUIRED_BY_LAW": 0,
                }
                items: list[dict[str, Any]] = []
                for idx, entry in enumerate(cases, start=1):
                    if not isinstance(entry, dict):
                        raise ValueError(f"cases[{idx - 1}] must be an object")
                    ref = str(entry.get("case_ref") or f"CASE-{idx:03d}")[:40]
                    raw_case = entry.get("case")
                    validated = _validate_orchestrate_payload(raw_case)
                    res = orchestrate_tax_case(validated)
                    route = str(res["route"])
                    buckets[route] = buckets.get(route, 0) + 1
                    items.append({
                        "case_ref": ref,
                        "status": res["status"],
                        "route": route,
                        "risk_flags": res["risk_flags"],
                        "ca_required_reasons": res["ca_required_reasons"],
                        "needs_info_reasons": res["needs_info_reasons"],
                        "opportunity_count": len(res["tax_optimizer"]["opportunities"]),
                        "plan_hash": res["plan_hash"],
                    })
                total_n = len(items)
                auto_n = buckets.get("AUTO_DRAFT_VERIFIED_MATH", 0)
                ratio_str = f"{(Decimal(auto_n) * Decimal('100') / Decimal(total_n)).quantize(Decimal('0.01')):.2f}"
                self._json(200, {
                    "ok": True,
                    "draft_only": True,
                    "label": "DRAFT_UNAPPROVED_NOT_CA_SIGNED",
                    "total_cases": total_n,
                    "buckets": buckets,
                    "auto_draft_ratio_pct": ratio_str,
                    "items": items,
                    "claims": {"approved": False, "filing_ready": False, "ca_reviewed": False, "production_ready": False},
                })
                return
            if path.startswith("/api/v2/jobs/"):
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                parts = path.split("/")
                if len(parts) == 5 and self.command == "GET":
                    j = self.server.store.jobs.get(u["tenant_id"], parts[4])
                    if j is None:
                        self._err(404, "NOT_FOUND", "Job not found")
                        return
                    self._json(200, {"ok": True, "job": j})
                    return
            if path == "/api/v2/firm/dashboard" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, {"ok": True, "kpis": self.server.store.firm_dashboard_kpis(u["tenant_id"])})
                return
            if path == "/api/v2/firm/staff" and self.command == "POST":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if u["role"] != "FIRM_OWNER":
                    raise AuthError(403, "FORBIDDEN", "Only FIRM_OWNER can invite STAFF accounts")
                body = parse_strict_json_bytes(raw)
                stf = self.server.store.create_staff_member(
                    u["tenant_id"],
                    u["id"],
                    str(body.get("email") or ""),
                    str(body.get("password") or ""),
                    str(body.get("display_name") or "Staff Member"),
                )
                self._json(201, filter_response("staff_one", {"ok": True, "staff": serialize_staff(stf)}))
                return
            if path == "/api/v2/audit/verify" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, {"ok": True, "audit": self.server.store.verify_audit_chain(u["tenant_id"])})
                return
            if path == "/api/v2/me/export" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                if u["role"] == "STAFF":
                    raise AuthError(403, "FORBIDDEN", "Only workspace owner can export full tenant data")
                raw_exp = self.server.store.export_tenant_data(u["tenant_id"], actor_uid=u["id"])
                self._json(
                    200,
                    serialize_dpdp_export(raw_exp),
                    {
                        "Content-Disposition": 'attachment; filename="dpdp-export.json"',
                        "X-Contains-Personal-Data": "true",
                    },
                )
                return
            if path == "/api/v2/me/erase" and self.command == "DELETE":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if u["role"] == "STAFF":
                    raise AuthError(403, "FORBIDDEN", "Only workspace owner can erase the tenant")
                res = self.server.store.erase_tenant_account(u["tenant_id"], u["id"])
                self._json(200, filter_response("dpdp_erase", {"ok": True, **res}), {"Set-Cookie": self._set_cookie("", clear=True)})
                return

            self._err(404, "NOT_FOUND", "Endpoint not found")
        except AuthError as exc:
            self._err(exc.status, exc.code, exc.message)
        except (ValueError, ArithmeticError) as exc:
            self._err(422, "VALIDATION_FAILED", str(exc))
        except EngineError as exc:
            self._err(503, "ENGINE_UNAVAILABLE", str(exc))
        except Exception:
            with self.server._stats_lock:
                self.server.err_total += 1
            self._err(500, "INTERNAL", "Internal server error")


def create_server(host: str = "127.0.0.1", port: int = 8795, db_path: str = ":memory:", pool_size: int = 2, pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS, *, secure_cookies: bool = True, trust_proxy_ip: bool = False) -> AutoCAHTTPServer:
    reg = CppEngineRegistry(size_per_period=pool_size)
    reg.warm()
    store = AutoCAStoreV3(db_path=db_path, pbkdf2_iterations=pbkdf2_iterations)
    return AutoCAHTTPServer((host, port), reg, store, web_dir=WEB_DIR, secure_cookies=secure_cookies, trust_proxy_ip=trust_proxy_ip)


def main(argv: list[str] | None = None) -> int:
    env_port_s = os.environ.get("AUTOCA_PORT", "8795").strip()
    env_workers_s = os.environ.get("AUTOCA_WORKERS", "2").strip()
    if not (env_port_s.isascii() and env_port_s.isdigit() and 1 <= int(env_port_s) <= 65535):
        raise SystemExit("Invalid AUTOCA_PORT (expected 1..65535)")
    if not (env_workers_s.isascii() and env_workers_s.isdigit() and 1 <= int(env_workers_s) <= 64):
        raise SystemExit("Invalid AUTOCA_WORKERS (expected 1..64)")
    ap = argparse.ArgumentParser(description="AutoCA v3 server (127.0.0.1 only)")
    ap.add_argument("--host", default=os.environ.get("AUTOCA_HOST", "127.0.0.1").strip() or "127.0.0.1")
    ap.add_argument("--port", type=int, default=int(env_port_s))
    ap.add_argument("--db", default=os.environ.get("AUTOCA_DB", ":memory:").strip() or ":memory:")
    ap.add_argument("--workers", type=int, default=int(env_workers_s))
    ap.add_argument("--insecure-local-cookies", action="store_true", help="Local plain-HTTP dev only: drop __Host- and Secure on session cookies")
    args = ap.parse_args(argv)
    env_trust_proxy = os.environ.get("AUTOCA_TRUST_PROXY_IP", "false").strip().lower() == "true"
    srv = create_server(
        host=args.host,
        port=args.port,
        db_path=args.db,
        pool_size=args.workers,
        secure_cookies=not args.insecure_local_cookies,
        trust_proxy_ip=env_trust_proxy,
    )
    stopping = threading.Event()

    def _request_stop(_signum: int, _frame: Any) -> None:
        if not stopping.is_set():
            stopping.set()
            threading.Thread(target=srv.shutdown, daemon=True).start()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _request_stop)
        signal.signal(signal.SIGINT, _request_stop)
    print(f"AUTOCA_LISTENING http://{srv.server_address[0]}:{srv.server_address[1]}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        srv.registry.close()
        srv.store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
