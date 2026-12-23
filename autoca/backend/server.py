"""AutoCA v3 hardened stdlib HTTP server (127.0.0.1 only, multi-act C++20, Auth, CA Firm, Importers, DPDP)."""
from __future__ import annotations

import argparse
import base64
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
AUTOCA_DIR = BACKEND_DIR.parent
REPO_ROOT = AUTOCA_DIR.parent
WEB_DIR = AUTOCA_DIR / "web"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.ca_signoff import build_ca_review_packet, verify_signoff_record  # noqa: E402
from autoca.backend.doc_parser import extract_text_from_pdf_bytes, parse_cas_text, parse_form16_text  # noqa: E402
from autoca.backend.engine_pool import CppEngineRegistry, EngineError  # noqa: E402
from autoca.backend.eri_adapter import MockEriSandbox, validate_itr_preflight  # noqa: E402
from autoca.backend.export_html import EXPORT_CSP, render_a4_report  # noqa: E402
from autoca.backend.importers import (  # noqa: E402
    DEMO_BROKER_CSV,
    DEMO_FIFO_TRADEBOOK_CSV,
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
from autoca.backend.presets import list_presets  # noqa: E402
from autoca.backend.store_v3 import AuthError, AutoCAStoreV3  # noqa: E402

MAX_HEADER_BYTES = 16384
MAX_BODY_BYTES = 8_388_608  # 8 MB for base64 PDFs & broker CSV imports
SESSION_COOKIE = "ac_sid"

API_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

UI_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)

MIME_MAP = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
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

    def __init__(self, addr: tuple[str, int], registry: CppEngineRegistry, store: AutoCAStoreV3, web_dir: Path = WEB_DIR) -> None:
        self.registry = registry
        self.pool = registry  # backwards-compatible close handle
        self.store = store
        self.web_dir = web_dir
        self.req_total = 0
        self.err_total = 0
        self.eri_sandbox = MockEriSandbox()
        super().__init__(addr, _Handler)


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
                if u is None and require:
                    raise AuthError(401, "UNAUTHENTICATED", "Invalid or expired session token")
                return u, tok, "bearer"
            if require:
                raise AuthError(401, "UNAUTHENTICATED", "Malformed Authorization header")
        ck = self._extract_cookie(SESSION_COOKIE)
        if ck:
            u = self.server.store.authenticate(ck)
            if u is not None:
                return u, ck, "cookie"
        if require:
            raise AuthError(401, "UNAUTHENTICATED", "Sign in required for this endpoint")
        return None, None, None

    def _enforce_csrf(self, src: str | None) -> None:
        if src == "cookie" and self.command in ("POST", "PUT", "PATCH", "DELETE"):
            if not (self._hdr("X-Requested-With") or self._hdr("X-CSRF-Token")):
                raise AuthError(403, "CSRF_REQUIRED", "Custom CSRF header required on cookie-authenticated mutations")

    def _set_cookie(self, tok: str, clear: bool = False) -> str:
        if clear:
            return f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"
        return f"{SESSION_COOKIE}={tok}; Path=/; HttpOnly; SameSite=Strict"

    def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None, *, is_api: bool = True) -> None:
        try:
            self.send_response(status)
            hdrs = dict(API_HEADERS) if is_api else {
                "Content-Security-Policy": UI_CSP,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Cache-Control": "no-store",
            }
            hdrs["Content-Type"] = ctype
            if extra:
                hdrs.update(extra)
            for k, v in hdrs.items():
                self.send_header(k, v)
            req_conn = (self.headers.get("Connection") or "").lower() if self.headers else ""
            if req_conn == "close" or hdrs.get("Connection") == "close":
                self.close_connection = True
                if "Connection" not in hdrs:
                    self.send_header("Connection", "close")
            else:
                self.send_header("Keep-Alive", "timeout=5, max=100")
            if status != 204:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body and status != 204 and self.command != "HEAD":
                self.wfile.write(body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.close_connection = True

    def _json(self, status: int, obj: Any, extra: dict[str, str] | None = None) -> None:
        self._send(status, json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _err(self, status: int, code: str, message: str) -> None:
        self._send(
            status,
            json.dumps({"ok": False, "code": code, "message": message[:400]}, separators=(",", ":")).encode("utf-8"),
            "application/problem+json; charset=utf-8",
            {"Connection": "close"} if status in (400, 408, 413, 431) else None,
        )

    def handle_one_request(self) -> None:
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
        if not cls or not cls[0].strip().isdigit():
            self._err(400, "BAD_REQUEST", "Valid Content-Length required")
            return None
        cl = int(cls[0].strip())
        if cl > MAX_BODY_BYTES:
            self._err(413, "BODY_TOO_LARGE", "Body exceeds 2 MB limit")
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
            svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="4" fill="#0b4f4a"/><text x="4" y="12" font-size="11" font-family="sans-serif" font-weight="bold" fill="#fff">A</text></svg>'
            self._send(200, svg, "image/svg+xml", is_api=False)
            return True
        rel = "index.html" if path in ("/", "/index.html") else unquote(path.lstrip("/"))
        if ".." in rel or "\\" in rel or "\x00" in rel:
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
        self._send(200, target.read_bytes(), MIME_MAP.get(target.suffix.lower(), "application/octet-stream"), is_api=False)
        return True

    def _compute_bundle(self, body: dict[str, Any]) -> dict[str, Any]:
        period = str(body.get("period") or "FY2025-26")
        payload = body.get("return_data") if "return_data" in body else body
        if not isinstance(payload, dict):
            raise ValueError("return_data must be a JSON object")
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
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        qs = parse_qs(parsed.query)
        raw = self._read_body()
        if raw is None:
            return
        if self._serve_static(path):
            return
        try:
            # --- Public Health, Metrics & Meta ---
            self.server.req_total += 1
            if path == "/health" and self.command == "GET":
                kms_info = self.server.store.kms.describe() if self.server.store.kms is not None else {"provider": "LOCAL_SQLITE_RAW_DEK", "cloud_kms_configured": False}
                self._json(200, {"status": "ok", "service": "autoca-v7", "kms": kms_info})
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
            if path == "/api/v2/stats" and self.command == "GET":
                self._json(200, {"status": "NOT_REPRESENTATIVE", "claims": {"approved": False, "filing_ready": False}, "engines": self.server.registry.stats()})
                return
            if path == "/api/v2/presets" and self.command == "GET":
                self._json(200, {"presets": list_presets()})
                return

            # --- Auth ---
            if path == "/api/v2/auth/register" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = self.server.store.register(
                    email=str(body.get("email") or ""),
                    password=str(body.get("password") or ""),
                    display_name=str(body.get("display_name") or "Taxpayer"),
                    account_kind=str(body.get("account_kind") or "INDIVIDUAL"),
                    workspace_name=body.get("workspace_name"),
                )
                self._json(201, {"ok": True, **res}, {"Set-Cookie": self._set_cookie(res["access_token"])})
                return
            if path == "/api/v2/auth/login" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = self.server.store.login(str(body.get("email") or ""), str(body.get("password") or ""))
                self._json(200, {"ok": True, **res}, {"Set-Cookie": self._set_cookie(res["access_token"])})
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
                    self._json(200, {"authenticated": False, "user": None})
                else:
                    self._json(200, {"authenticated": True, "user": {k: v for k, v in u.items() if k != "token_hash"}})
                return

            # --- Public Core Engine, Optimizer, Importers, Planners & Notice Doctor (F9 Free Preview) ---
            if path == "/api/v2/compute" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                res = self._compute_bundle(body)
                self._json(200 if res.get("ok") else 422, res)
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
            if path == "/api/v2/import/document-pdf" and self.command == "POST":
                body = parse_strict_json_bytes(raw, max_bytes=MAX_BODY_BYTES)
                kind = str(body.get("doc_kind") or "FORM16").strip().upper()
                raw_text = str(body.get("raw_text") or "").strip()
                method = "direct_text"
                if not raw_text:
                    b64 = str(body.get("pdf_base64") or "").strip()
                    if "," in b64 and b64.startswith("data:"):
                        b64 = b64.split(",", 1)[1]
                    pdf_bytes = base64.b64decode(b64.encode("ascii")) if b64 else b""
                    ext = extract_text_from_pdf_bytes(pdf_bytes)
                    if not ext["ok"]:
                        self._json(422, {"ok": False, "error": ext["code"], "message": ext["message"]})
                        return
                    raw_text = ext["text"]
                    method = str(ext["method"])
                parsed_doc = parse_cas_text(raw_text) if kind == "CAS" else parse_form16_text(raw_text)
                self._json(200, {"ok": True, "extract_method": method, "doc_kind": kind, "imported": parsed_doc})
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
                    allow_synthetic_pan=bool(body.get("sandbox_submit", False)),
                )
                sandbox_res = None
                if body.get("sandbox_submit"):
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
                res = verify_signoff_record(body, str(body.get("expected_output_sha256") or ""))
                self._json(200, {"ok": True, "validation": res})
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
                ctc = Decimal(str(body.get("gross_ctc") or "0.00"))
                rent = Decimal(str(body.get("rent_paid_annual") or "0.00"))
                metro = bool(body.get("metro_city", True))
                period = str(body.get("period") or "FY2025-26")
                self._json(200, optimize_ctc_structure(ctc, metro, rent, self.server.registry.get(period)))
                return
            if path == "/api/v2/plan/itru" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                addl_tax = Decimal(str(body.get("additional_tax_payable") or "0.00"))
                addl_int = Decimal(str(body.get("additional_interest") or "0.00"))
                months = int(body.get("months_after_ay_end") if body.get("months_after_ay_end") is not None else 0)
                reducing = bool(body.get("is_reducing_liability_or_refund", False))
                self._json(200, estimate_itru_140b(addl_tax, addl_int, months, is_reducing_liability_or_refund=reducing))
                return
            if path == "/api/v2/export/itr-draft" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, bundle)
                    return
                payload = body.get("return_data") if "return_data" in body else body
                self._json(200, build_draft_itr_schedule_json(payload, bundle))
                return
            if path == "/api/v2/export/preview" and self.command == "POST":
                body = parse_strict_json_bytes(raw)
                bundle = self._compute_bundle(body)
                if not bundle.get("ok"):
                    self._json(422, bundle)
                    return
                bundle["id"] = "preview"
                bundle["label"] = str(body.get("label") or "Live Draft Preview")[:120]
                self._send(200, render_a4_report(bundle).encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": EXPORT_CSP})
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
                    meta = self.server.store.save_return(tid, uid, label, bundle, client_id=body.get("client_id"))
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
                        self._json(200, rec)
                        return
                    if self.command == "DELETE":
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
                        self._json(200, rec)
                        return
                    if fmt == "itr_draft":
                        self._json(200, build_draft_itr_schedule_json({}, rec))
                        return
                    self._send(200, render_a4_report(rec).encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": EXPORT_CSP})
                    return

            # --- Authenticated CA Firm Workspace, Audit Chain & DPDP ---
            if path == "/api/v2/clients":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                if self.command == "GET":
                    self._json(200, {"items": self.server.store.list_clients(u["tenant_id"])})
                    return
                if self.command == "POST":
                    body = parse_strict_json_bytes(raw)
                    cli = self.server.store.create_client(
                        tenant_id=u["tenant_id"],
                        actor_uid=u["id"],
                        display_name=str(body.get("display_name") or "New Client"),
                        pan=body.get("pan"),
                        category=str(body.get("category") or "SALARIED"),
                        status=str(body.get("status") or "INTAKE"),
                        notes=str(body.get("notes") or ""),
                    )
                    self._json(201, {"ok": True, "client": cli})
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
                        upd = self.server.store.update_client_status(u["tenant_id"], u["id"], cid, str(body.get("status") or ""))
                        if upd is None:
                            self._err(404, "NOT_FOUND", "Client not found")
                            return
                        self._json(200, {"ok": True, "client": upd})
                        return
                    if self.command == "DELETE":
                        if not self.server.store.delete_client(u["tenant_id"], u["id"], cid):
                            self._err(404, "NOT_FOUND", "Client not found")
                            return
                        self._send(204, b"", "application/json")
                        return
            if path == "/api/v2/firm/dashboard" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, {"ok": True, "kpis": self.server.store.firm_dashboard_kpis(u["tenant_id"])})
                return
            if path == "/api/v2/audit/verify" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, {"ok": True, "audit": self.server.store.verify_audit_chain(u["tenant_id"])})
                return
            if path == "/api/v2/me/export" and self.command == "GET":
                u, _tok, _src = self._auth_user(require=True)
                assert u is not None
                self._json(200, self.server.store.export_tenant_data(u["tenant_id"]))
                return
            if path == "/api/v2/me/erase" and self.command == "DELETE":
                u, _tok, src = self._auth_user(require=True)
                assert u is not None
                self._enforce_csrf(src)
                res = self.server.store.erase_tenant_account(u["tenant_id"], u["id"])
                self._json(200, {"ok": True, **res}, {"Set-Cookie": self._set_cookie("", clear=True)})
                return

            self._err(404, "NOT_FOUND", "Endpoint not found")
        except AuthError as exc:
            self._err(exc.status, exc.code, exc.message)
        except ValueError as exc:
            self._err(422, "VALIDATION_FAILED", str(exc))
        except EngineError as exc:
            self._err(503, "ENGINE_UNAVAILABLE", str(exc))
        except Exception:
            self.server.err_total += 1
            self._err(500, "INTERNAL", "Internal server error")


def create_server(host: str = "127.0.0.1", port: int = 8795, db_path: str = ":memory:", pool_size: int = 2, pbkdf2_iterations: int = 210_000) -> AutoCAHTTPServer:
    reg = CppEngineRegistry(size_per_period=pool_size)
    reg.warm()
    store = AutoCAStoreV3(db_path=db_path, pbkdf2_iterations=pbkdf2_iterations)
    return AutoCAHTTPServer((host, port), reg, store, web_dir=WEB_DIR)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AutoCA v3 server (127.0.0.1 only)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--db", default=":memory:")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)
    srv = create_server(host=args.host, port=args.port, db_path=args.db, pool_size=args.workers)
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
