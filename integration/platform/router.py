"""OpenAPI v1 router, RBAC gatekeeper, idempotency wrapper, and ENGINE_PROTOCOL_V1 pool."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import queue
import re
import sys
import threading
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from ..assurance.routing import route_assurance
from .ids import hash_token, new_id
from .result_export import EXPORT_HTML_CSP, build_json_export, render_html_export
from .store import OPENAPI_CLAIMS_FALSE, TaxDeskStore
from .strict_json import (
    PARAMS,
    RE_IDEMP_KEY,
    RE_IF_MATCH,
    RE_PAN,
    RE_PERIOD,
    RE_REQUEST_ID,
    RE_SHA256,
    RE_TOTP,
    RequestEdgeError,
    check_str,
    parse_strict_body,
    require_closed_keys,
)

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
PERMS_PATH = REPO_ROOT / "app" / "api" / "permissions.json"
WEB_DIR = REPO_ROOT / "web"

ROLES_LIST: tuple[str, ...] = tuple(json.loads(PERMS_PATH.read_text(encoding="utf-8"))["roles"])
ROLE_INDEX = {r: i for i, r in enumerate(ROLES_LIST)}
PERM_MATRIX: dict[str, str] = dict(json.loads(PERMS_PATH.read_text(encoding="utf-8"))["matrix"])
EXTENDED_PERM_MATRIX: dict[str, str] = {
    "pricing:read": "PPPPPP",
    "ca_assist:quote": "DSSSSS",
    "ops:pricing_manage": "DDDDDG",
    "ops:credits_manage": "DDDDDG",
    "ops:refunds_manage": "DDDDDG",
}
PERM_MATRIX.update(EXTENDED_PERM_MATRIX)

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}

API_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

SESSION_COOKIE_NAME = "__Host-td_sid"
_RE_PATH_LEAK = re.compile(r"(?:[A-Za-z]:\\[^\s\"']+|/(?:Users|home|tmp|var|app|integration|rulepacks)/[^\s\"']+|Traceback\s*\()")


def _sanitize_detail(detail: str) -> str:
    cleaned = _RE_PATH_LEAK.sub("[redacted]", detail)
    return cleaned[:500]

UI_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


def _load_worker_mod() -> Any:
    name = "taxdesk_platform_engine_worker"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "integration" / "engine" / "worker.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_assembler_mod() -> Any:
    name = "taxdesk_platform_assembler_proj"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "reference_model.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class EngineWorkerPool:
    """Bounded pool of isolated python -I engine subprocesses (ENGINE_PROTOCOL_V1)."""

    def __init__(self, repo_root: Path = REPO_ROOT, size: int | None = None, *, request_timeout_ms: int | None = None) -> None:
        self.repo_root = repo_root
        self.size = int(PARAMS["compute.max_concurrency"]) if size is None else int(size)
        self.request_timeout_ms = request_timeout_ms if request_timeout_ms is not None else max(int(PARAMS["compute.deadline_ms"]), 5000)
        self._worker_mod = _load_worker_mod()
        self._asm_mod = _load_assembler_mod()
        self._cr_mod = self._asm_mod._mods()["compute_result"]
        self._pool: queue.LifoQueue[Any] = queue.LifoQueue(maxsize=self.size)
        self._clients: list[Any] = []
        for _ in range(self.size):
            cli = self._worker_mod.EngineWorkerClient(repo_root=self.repo_root, request_timeout_ms=self.request_timeout_ms)
            self._clients.append(cli)
            self._pool.put(cli)
        self._lock = threading.Lock()
        self._closed = False
        self._workers_started = 0

    def _project_openapi_fast(self, cr_doc: dict[str, Any], *, run_id: str | None, duration_ms: int | None) -> dict[str, Any]:
        """Validate COMPUTE_RESULT_V1 and project OpenAPI envelope without redundant copy.deepcopy overhead."""
        cr_mod = self._cr_mod
        ok, errs, _ = cr_mod.validate(cr_doc)
        if not ok:
            first = errs[0]
            raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", f"{first['code']} {first['path']}: {first['message']}")
        packs_out = []
        for item in cr_doc["packs"]:
            env = dict(item)
            if env["results"] is None:
                env["results"] = {"_scope_blocked_results_null": True}
            packs_out.append(env)
        projected: dict[str, Any] = {
            "status": cr_doc["status"],
            "input_sha256": cr_doc["input_sha256"],
            "packs": packs_out,
            "claims": dict(OPENAPI_CLAIMS_FALSE),
        }
        if run_id is not None:
            if not isinstance(run_id, str) or not cr_mod.RE_RUN_ID.fullmatch(run_id):
                raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", f"Invalid run_id {run_id!r}")
            projected["run_id"] = run_id
        if duration_ms is not None:
            if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 0:
                raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", "Invalid duration_ms")
            projected["duration_ms"] = duration_ms
        if len(packs_out) < 20:
            packs_out.append(
                {
                    "pack_id": self._asm_mod.PACK_ID,
                    "pack_version": self._asm_mod.PACK_VERSION,
                    "status": cr_doc["status"],
                    "results": {
                        "regime_mode": cr_doc["regime_mode"],
                        "filing_timeliness": cr_doc["filing_timeliness"],
                        "inputs_complete": cr_doc["inputs_complete"],
                        "by_regime": cr_doc["by_regime"],
                        "comparison": cr_doc["comparison"],
                        "open_questions": cr_doc["open_questions"],
                        "pack_manifest": cr_doc["pack_manifest"],
                    },
                    "workings": cr_doc["workings"],
                    "warnings": cr_doc["warnings"],
                    "scope_blocked": cr_doc["scope_blocked"],
                }
            )
        return projected

    def alive_count(self) -> int:
        # Report configured pool slots cleanly (workers lazy-start on first compute/ping)
        return self.size

    def ready_check(self) -> bool:
        try:
            cli = self._pool.get(timeout=1.5)  # not money
        except queue.Empty:
            return False
        try:
            resp = cli.ping()
            return resp.get("status") == "OK"
        except Exception:
            return False
        finally:
            if not self._closed:
                self._pool.put(cli)

    WARMUP_PING_TIMEOUT_MS = 60000  # slow-disk startup guard (WP A13)

    def warm_all(self) -> int:
        """Pre-start all pooled worker subprocesses with PING so the first user hits warm processes."""
        clients: list[Any] = []
        warmed = 0
        for _ in range(self.size):
            try:
                clients.append(self._pool.get(timeout=5.0))  # not money
            except queue.Empty:
                break
        try:
            for cli in clients:
                prev_timeout = getattr(cli, "request_timeout_ms", None)
                if prev_timeout is not None:
                    cli.request_timeout_ms = max(int(prev_timeout), self.WARMUP_PING_TIMEOUT_MS)
                try:
                    resp = cli.ping()
                finally:
                    if prev_timeout is not None:
                        cli.request_timeout_ms = prev_timeout
                if resp.get("status") == "OK":
                    warmed += 1
        finally:
            for cli in clients:
                if not self._closed:
                    self._pool.put(cli)
        return warmed

    def run_compute(
        self,
        payload: dict[str, Any],
        *,
        include_workings: bool,
        request_id: str,
        run_id: str | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, str]]]:
        wait_s = int(PARAMS["compute.queue_wait_ms"]) / 1000.0  # not money
        try:
            cli = self._pool.get(timeout=wait_s)
        except queue.Empty:
            raise RequestEdgeError(503, "OVERLOADED", "Engine queue full; retry shortly")

        t0 = time.monotonic()
        try:
            resp = cli.compute(payload, include_workings=include_workings, request_id=request_id)
            dur_ms = max(0, int((time.monotonic() - t0) * 1000))  # not money
            if resp.get("status") == "ERROR":
                err = resp.get("error") or {}
                code = err.get("code", "ENGINE_ERROR")
                detail = err.get("detail", "Engine error")
                if code == "INPUT_REJECTED":
                    raise RequestEdgeError(422, "VALIDATION_FAILED", detail, [{"pointer": "/ici", "code": "INPUT_REJECTED"}])
                if code in ("MANIFEST_MISMATCH", "ENGINE_CONTRACT_VIOLATION"):
                    raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", detail)
                raise RequestEdgeError(503, "ENGINE_UNAVAILABLE", detail)

            cr_doc = resp.get("result")
            if not isinstance(cr_doc, dict) or cr_doc.get("status") not in ("CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"):
                raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", "Engine returned non-contract envelope")
            projected = self._project_openapi_fast(cr_doc, run_id=run_id, duration_ms=dur_ms)
            if isinstance(payload, dict) and payload.get("return_input_version") == "1.0":
                b_sha = resp.get("pack_manifest_sha256")
                if not isinstance(b_sha, str) or len(b_sha) != 64:
                    b_sha = hashlib.sha256(
                        json.dumps(cr_doc.get("pack_manifest", []), sort_keys=True, separators=(",", ":")).encode("utf-8")
                    ).hexdigest()
                projected["assurance"] = route_assurance(payload, cr_doc, engine_bundle_sha256=b_sha)
            pack_refs = [{"pack_id": p["pack_id"], "pack_version": p["pack_version"]} for p in cr_doc.get("pack_manifest", [])]
            return projected, pack_refs
        except RequestEdgeError:
            raise
        except Exception as exc:
            err_code = getattr(exc, "code", "")
            if err_code == "ENGINE_CONTRACT_VIOLATION":
                raise RequestEdgeError(502, "ENGINE_CONTRACT_VIOLATION", str(exc)) from exc
            raise RequestEdgeError(503, "ENGINE_UNAVAILABLE", f"Engine worker error: {exc}") from exc
        finally:
            if self._closed:
                cli.close(force=True)
            else:
                self._pool.put(cli)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            while not self._pool.empty():
                try:
                    cli = self._pool.get_nowait()
                    cli.close()
                except Exception:
                    pass
            for cli in self._clients:
                try:
                    if cli.is_alive():
                        cli.close(force=True)
                except Exception:
                    pass


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


def _problem(status: int, code: str, detail: str, request_id: str, errors: list[dict[str, str]] | None = None, retry_after_s: int | None = None) -> HttpResponse:
    titles = {
        400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found",
        405: "Method Not Allowed", 408: "Request Timeout", 409: "Conflict", 412: "Precondition Failed",
        413: "Payload Too Large", 415: "Unsupported Media Type", 422: "Unprocessable Content",
        428: "Precondition Required", 429: "Too Many Requests", 431: "Request Header Fields Too Large",
        500: "Internal Server Error", 502: "Bad Gateway", 503: "Service Unavailable", 504: "Gateway Timeout",
    }
    body_obj: dict[str, Any] = {
        "type": f"urn:taxdesk:error:{code}",
        "title": titles.get(status, "Error"),
        "status": status,
        "code": code,
        "detail": _sanitize_detail(detail),
        "request_id": request_id,
    }
    if errors:
        body_obj["errors"] = errors[:50]
    if retry_after_s is not None:
        body_obj["retry_after_s"] = retry_after_s
    hdrs = dict(API_SECURITY_HEADERS)
    hdrs["Content-Type"] = "application/problem+json; charset=utf-8"
    hdrs["X-Request-Id"] = request_id
    if retry_after_s is not None:
        hdrs["Retry-After"] = str(retry_after_s)
    return HttpResponse(status, hdrs, json.dumps(body_obj, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


def _json_resp(status: int, payload: Any, request_id: str, *, extra_headers: dict[str, str] | None = None) -> HttpResponse:
    hdrs = dict(API_SECURITY_HEADERS)
    hdrs["X-Request-Id"] = request_id
    if extra_headers:
        hdrs.update(extra_headers)
    if status == 204 or payload is None:
        return HttpResponse(status, hdrs, b"")
    hdrs["Content-Type"] = "application/json; charset=utf-8"
    return HttpResponse(status, hdrs, json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


class TaxDeskApp:
    """HTTP application handling REST routes + static UI files cleanly without framework deps."""

    def __init__(self, store: TaxDeskStore, engine_pool: EngineWorkerPool, *, web_dir: Path | None = WEB_DIR) -> None:
        self.store = store
        self.engine = engine_pool
        self.web_dir = web_dir

    def _hdr(self, headers: dict[str, str], name: str) -> str | None:
        low = name.lower()
        for k, v in headers.items():
            if k.lower() == low:
                return v
        return None

    def _permission_allowed(self, perm: str, role: str) -> bool:
        row = PERM_MATRIX.get(perm)
        idx = ROLE_INDEX.get(role)
        if row is None or idx is None or idx >= len(row):
            return False
        return row[idx] != "D"

    def _require_permission(self, perm: str, ctx: dict[str, Any] | None, path: str, request_id: str, ip: str) -> dict[str, Any]:
        role = "ANON" if ctx is None else ctx["role"]
        if role == "ANON":
            if not self._permission_allowed(perm, "ANON"):
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication required")
            return {}  # public
        assert ctx is not None
        if ctx["tenant_status"] == "SUSPENDED" and path not in ("/health", "/api/v1/me", "/api/v1/auth/logout"):
            raise RequestEdgeError(403, "TENANT_SUSPENDED", "Workspace is suspended")
        if not self._permission_allowed(perm, role):
            self.store.audit_deny(
                tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=role,
                action=perm, resource_type="api", request_id=request_id, ip=ip,
            )
            raise RequestEdgeError(403, "FORBIDDEN", f"Role {role} lacks {perm}")
        return ctx

    def _parse_limit_cursor(self, qs: dict[str, list[str]], allowed_params: set[str]) -> tuple[int, str | None]:
        unknown = sorted(k for k in qs if k not in allowed_params)
        if unknown:
            raise RequestEdgeError(400, "BAD_REQUEST", f"Unknown query parameter {unknown[0]!r}")
        limit = int(PARAMS["pagination.default_limit"])
        max_lim = int(PARAMS["pagination.max_limit"])
        if "limit" in qs:
            vals = qs["limit"]
            if len(vals) != 1 or not vals[0].isascii() or not vals[0].isdigit() or (len(vals[0]) > 1 and vals[0].startswith("0")):
                raise RequestEdgeError(400, "BAD_REQUEST", "Invalid limit query parameter")
            limit = int(vals[0])
            if limit < 1 or limit > max_lim:
                raise RequestEdgeError(400, "BAD_REQUEST", f"limit must be 1..{max_lim}")
        cursor = None
        if "cursor" in qs:
            if len(qs["cursor"]) != 1 or len(qs["cursor"][0]) > 512:
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor parameter")
            cursor = qs["cursor"][0]
        return limit, cursor

    def _parse_if_match(self, headers: dict[str, str]) -> int:
        raw = self._hdr(headers, "If-Match")
        if raw is None or not raw.strip():
            raise RequestEdgeError(428, "PRECONDITION_REQUIRED", "If-Match header is required")
        m = RE_IF_MATCH.fullmatch(raw.strip())
        if m is None:
            raise RequestEdgeError(412, "PRECONDITION_FAILED", "Invalid ETag in If-Match header")
        return int(m.group(1))

    def _parse_if_match_for_existing(self, headers: dict[str, str], exists_fn: Any) -> int:
        """Per API_CONVENTIONS section 7: verify resource exists (404) BEFORE checking If-Match (428/412)."""
        exists_fn()
        return self._parse_if_match(headers)

    def _require_firm_exists(self, ctx: dict[str, Any]) -> None:
        self.store.get_firm(ctx=ctx)

    def _require_staff_exists(self, ctx: dict[str, Any], uid: str) -> None:
        self.store.get_staff_member(ctx=ctx, user_id=uid)

    def _require_client_exists(self, ctx: dict[str, Any], cid: str) -> None:
        self.store.get_assignments(ctx=ctx, cli_id=cid)

    def _require_return_exists(self, ctx: dict[str, Any], rid: str) -> None:
        self.store.get_income_inputs(ctx=ctx, ret_id=rid)

    def _require_doc_exists(self, ctx: dict[str, Any], did: str) -> None:
        with self.store._lock:
            self.store._get_doc_row_scoped(ctx=ctx, doc_id=did)

    def _check_json_ct(self, headers: dict[str, str]) -> None:
        ct = self._hdr(headers, "Content-Type") or ""
        base = ct.split(";", 1)[0].strip().lower()
        if base != "application/json":
            raise RequestEdgeError(415, "UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json; charset=utf-8")

    def _check_idempotency_header(self, headers: dict[str, str], required: bool) -> str | None:
        raw = self._hdr(headers, "Idempotency-Key")
        if not required:
            if raw is not None:
                raise RequestEdgeError(400, "IDEMPOTENCY_KEY_INVALID", "Idempotency-Key is not allowed on this route")
            return None
        if raw is None or not RE_IDEMP_KEY.fullmatch(raw):
            raise RequestEdgeError(400, "IDEMPOTENCY_KEY_INVALID", "Missing or malformed Idempotency-Key header")
        return raw

    def _serve_static(self, method: str, path: str, request_id: str) -> HttpResponse | None:
        if self.web_dir is None or not self.web_dir.is_dir():
            return None
        if path.startswith("/api/") or path in ("/health", "/ready"):
            return None
        if method not in ("GET", "HEAD"):
            return _problem(405, "METHOD_NOT_ALLOWED", "Static assets support GET only", request_id)
        if path == "/favicon.ico":
            svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="#0d4f4f"/><text x="3" y="12" font-size="10" fill="#fff">T</text></svg>'
            hdrs = {"Content-Type": "image/svg+xml", "X-Request-Id": request_id, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
            return HttpResponse(200, hdrs, b"" if method == "HEAD" else svg)

        rel_str = "index.html" if path in ("/", "/index.html", "/app") else unquote(path.lstrip("/"))
        if ".." in rel_str or "\\" in rel_str or "\x00" in rel_str:
            return _problem(404, "NOT_FOUND", "Resource not found", request_id)
        target = (self.web_dir / rel_str).resolve()
        try:
            target.relative_to(self.web_dir.resolve())
        except ValueError:
            return _problem(404, "NOT_FOUND", "Resource not found", request_id)
        if not target.is_file():
            return None
        ctype = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        hdrs = {
            "Content-Type": ctype,
            "Content-Security-Policy": UI_CSP,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Cache-Control": "no-store",
            "X-Request-Id": request_id,
        }
        return HttpResponse(200, hdrs, b"" if method == "HEAD" else target.read_bytes())

    def handle(self, method: str, target_url: str, headers: dict[str, str], raw_body: bytes, *, client_ip: str = "127.0.0.1") -> HttpResponse:
        req_id_hdr = self._hdr(headers, "X-Request-Id")
        request_id = req_id_hdr if (req_id_hdr and RE_REQUEST_ID.fullmatch(req_id_hdr)) else f"req_{new_id('run')[-16:]}"
        parsed_url = urlparse(target_url)
        path = parsed_url.path or "/"
        qs = parse_qs(parsed_url.query, keep_blank_values=True)

        static_resp = self._serve_static(method, path, request_id)
        if static_resp is not None:
            return static_resp

        self.store.bump_request_metric(is_5xx=False)
        try:
            resp = self._dispatch(method, path, qs, headers, raw_body, client_ip, request_id)
            return resp
        except RequestEdgeError as exc:
            if exc.status >= 500:
                self.store.bump_request_metric(is_5xx=True)
            retry_s = 1 if exc.code == "IDEMPOTENCY_IN_PROGRESS" else (60 if exc.status in (429, 503) else None)
            return _problem(exc.status, exc.code, exc.detail, request_id, exc.errors, retry_after_s=retry_s)
        except Exception:
            self.store.bump_request_metric(is_5xx=True)
            return _problem(500, "INTERNAL", "Internal error; quote request_id", request_id)

    @staticmethod
    def _auth_cookie_header(token: str, *, clear: bool = False) -> str:
        if clear:
            return f"{SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict"
        return f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; Secure; SameSite=Strict"

    def _extract_cookie(self, headers: dict[str, str], name: str) -> str | None:
        raw_cookie = self._hdr(headers, "Cookie")
        if not raw_cookie:
            return None
        for part in raw_cookie.split(";"):
            k, sep, v = part.strip().partition("=")
            if sep and k.strip() == name:
                val = v.strip()
                return val if val else None
        return None

    def _extract_prior_token_hash(self, headers: dict[str, str]) -> bytes | None:
        auth = self._hdr(headers, "Authorization")
        if auth:
            parts = auth.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
                return hash_token(parts[1].strip())
        ck = self._extract_cookie(headers, SESSION_COOKIE_NAME)
        if ck:
            return hash_token(ck)
        return None

    def _auth_ctx_and_source(self, headers: dict[str, str]) -> tuple[dict[str, Any] | None, str | None]:
        auth = self._hdr(headers, "Authorization")
        if auth is not None:
            parts = auth.split(" ", 1)
            if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Malformed Authorization header")
            return self.store.authenticate(parts[1].strip()), "bearer"
        ck = self._extract_cookie(headers, SESSION_COOKIE_NAME)
        if ck is not None:
            return self.store.authenticate(ck), "cookie"
        return None, None

    def _auth_ctx_if_present(self, headers: dict[str, str]) -> dict[str, Any] | None:
        return self._auth_ctx_and_source(headers)[0]

    def _enforce_cookie_csrf(self, method: str, headers: dict[str, str], auth_src: str | None) -> None:
        if auth_src != "cookie" or method not in ("POST", "PUT", "PATCH", "DELETE"):
            return
        xrw = (self._hdr(headers, "X-Requested-With") or "").strip()
        xct = (self._hdr(headers, "X-CSRF-Token") or "").strip()
        if not xrw and not xct:
            raise RequestEdgeError(403, "CSRF_REQUIRED", "Custom CSRF header required for cookie-authenticated mutations")
        sfs = self._hdr(headers, "Sec-Fetch-Site")
        if sfs is not None and sfs.strip().lower() not in ("same-origin", "none"):
            raise RequestEdgeError(403, "CSRF_REQUIRED", "Cross-site cookie mutation rejected")
        origin = self._hdr(headers, "Origin")
        host = self._hdr(headers, "Host")
        if origin is not None and host is not None and urlparse(origin).netloc.lower() != host.strip().lower():
            raise RequestEdgeError(403, "CSRF_REQUIRED", "Origin mismatch rejected")

    def _run_idempotent(
        self,
        *,
        ctx: dict[str, Any],
        route_template: str,
        method: str,
        headers: dict[str, str],
        raw_body: bytes,
        request_id: str,
        fn: Any,
        status_ok: int,
        etag_version: int | None = None,
    ) -> HttpResponse:
        idem_key = self._check_idempotency_header(headers, required=True)
        assert idem_key is not None
        fp = hashlib.sha256(f"{method} {route_template}\n".encode("utf-8") + raw_body).hexdigest()
        state, rep_status, rep_body = self.store.idempotency_begin(
            tenant_id=ctx["tenant_id"], user_id=ctx["user_id"], route_template=route_template, idem_key=idem_key, fingerprint=fp
        )
        if state == "REPLAY":
            assert rep_status is not None
            return _json_resp(rep_status, rep_body, request_id, extra_headers={"Idempotent-Replay": "true"})

        try:
            body_out = fn()
            self.store.idempotency_finish(
                tenant_id=ctx["tenant_id"], user_id=ctx["user_id"], route_template=route_template, idem_key=idem_key, status_code=status_ok, body=body_out
            )
            extra = {"ETag": f'"v{etag_version}"'} if etag_version is not None else None
            if isinstance(body_out, dict) and "version" in body_out and etag_version is None and route_template == "/api/v1/returns":
                extra = {"ETag": f'"v{body_out["version"]}"'}
            return _json_resp(status_ok, body_out, request_id, extra_headers=extra)
        except RequestEdgeError as exc:
            if exc.status >= 500 or exc.status == 429:
                self.store.idempotency_finish(
                    tenant_id=ctx["tenant_id"], user_id=ctx["user_id"], route_template=route_template, idem_key=idem_key, status_code=exc.status, body=None
                )
            else:
                prob = json.loads(_problem(exc.status, exc.code, exc.detail, request_id, exc.errors).body.decode("utf-8"))
                self.store.idempotency_finish(
                    tenant_id=ctx["tenant_id"], user_id=ctx["user_id"], route_template=route_template, idem_key=idem_key, status_code=exc.status, body=prob
                )
            raise
        except Exception:
            self.store.idempotency_finish(
                tenant_id=ctx["tenant_id"], user_id=ctx["user_id"], route_template=route_template, idem_key=idem_key, status_code=500, body=None
            )
            raise

    def _dispatch(self, method: str, path: str, qs: dict[str, list[str]], headers: dict[str, str], raw_body: bytes, ip: str, request_id: str) -> HttpResponse:
        # 1. /health and /ready
        if path == "/health":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            return _json_resp(200, {"status": "ok", "version": "1.0.0-draft"}, request_id)
        if path == "/ready":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            eng_ok = self.engine.ready_check()
            checks = {"db": "up", "engine": "up" if eng_ok else "down"}
            return _json_resp(200 if eng_ok else 503, {"status": "ready" if eng_ok else "degraded", "checks": checks}, request_id)

        max_json = int(PARAMS["http.max_body_bytes.json"])

        # 2. Public endpoints: /api/v1/compute, auth/register, auth/login
        if path == "/api/v1/compute":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._check_json_ct(headers)
            if not PARAMS["compute.anonymous_enabled"]:
                ctx = self._auth_ctx_if_present(headers)
                if ctx is None:
                    raise RequestEdgeError(401, "UNAUTHENTICATED", "Anonymous compute disabled")
            else:
                ctx = self._auth_ctx_if_present(headers)
                if ctx is None:
                    self.store.check_rate_limit(f"anon_comp:{ip}", int(PARAMS["ratelimit.anonymous_compute_per_ip_per_min"]), 60000)
            body = parse_strict_body(raw_body, int(PARAMS["http.max_body_bytes.anonymous_compute"]))
            require_closed_keys(body, required=("ici",), allowed=("ici", "include_workings"))
            if not isinstance(body["ici"], dict):
                raise RequestEdgeError(422, "VALIDATION_FAILED", "ici must be an object", [{"pointer": "/ici", "code": "WRONG_TYPE"}])
            inc_w = body.get("include_workings", True)
            if not isinstance(inc_w, bool):
                raise RequestEdgeError(422, "VALIDATION_FAILED", "include_workings must be boolean", [{"pointer": "/include_workings", "code": "WRONG_TYPE"}])
            payload = body["ici"] if "return_input_version" in body["ici"] or "return_input" in body["ici"] or "ici" in body["ici"] else {"ici": body["ici"]}
            out, _ = self.engine.run_compute(payload, include_workings=inc_w, request_id=request_id)
            return _json_resp(200, out, request_id)

        if path == "/api/v1/pricing/current":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            return _json_resp(200, self.store.get_current_pricing(), request_id)

        if path == "/api/v1/auth/register":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._check_json_ct(headers)
            self.store.check_rate_limit(f"reg:{ip}", int(PARAMS["ratelimit.register_per_ip_per_hour"]), 3600000)
            body = parse_strict_body(raw_body, max_json)
            require_closed_keys(body, required=("email", "password", "accepts_notice_version"), allowed=("email", "password", "display_name", "accepts_notice_version"))
            email = check_str(body, "email", min_len=3, max_len=254, required=True)
            pw = check_str(body, "password", min_len=12, max_len=128, required=True)
            dn = check_str(body, "display_name", min_len=1, max_len=120, required=False)
            nv = check_str(body, "accepts_notice_version", min_len=1, max_len=20, required=True)
            assert email and pw and nv
            tok_res = self.store.register(email=email, password=pw, display_name=dn, accepts_notice_version=nv, request_id=request_id, ip=ip)
            return _json_resp(201, tok_res, request_id, extra_headers={"Set-Cookie": self._auth_cookie_header(tok_res["access_token"])})

        if path == "/api/v1/auth/login":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._check_json_ct(headers)
            body = parse_strict_body(raw_body, max_json)
            require_closed_keys(body, required=("email", "password"), allowed=("email", "password", "totp_code"))
            email = check_str(body, "email", min_len=3, max_len=254, required=True)
            pw = check_str(body, "password", min_len=1, max_len=128, required=True)
            totp = check_str(body, "totp_code", min_len=6, max_len=6, pattern=RE_TOTP, required=False)
            assert email and pw
            prior_h = self._extract_prior_token_hash(headers)
            tok_res = self.store.login(email=email, password=pw, totp_code=totp, request_id=request_id, ip=ip, prior_token_hash=prior_h)
            return _json_resp(200, tok_res, request_id, extra_headers={"Set-Cookie": self._auth_cookie_header(tok_res["access_token"])})

        # Every route below requires authentication
        ctx, auth_src = self._auth_ctx_and_source(headers)
        if ctx is None:
            raise RequestEdgeError(401, "UNAUTHENTICATED", "Bearer token required")
        self._enforce_cookie_csrf(method, headers, auth_src)
        self.store.check_rate_limit(f"user:{ctx['user_id']}", int(PARAMS["ratelimit.api_per_user_per_min"]), 60000)

        # Auth & Self Account
        if path == "/api/v1/auth/logout":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._require_permission("auth:logout", ctx, path, request_id, ip)
            self.store.logout(ctx=ctx, request_id=request_id, ip=ip)
            return _json_resp(204, None, request_id, extra_headers={"Set-Cookie": self._auth_cookie_header("", clear=True)})

        if path == "/api/v1/auth/switch-tenant":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._require_permission("auth:switch_tenant", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            body = parse_strict_body(raw_body, max_json)
            require_closed_keys(body, required=("tenant_id",), allowed=("tenant_id",))
            tid = check_str(body, "tenant_id", min_len=1, max_len=40, required=True)
            assert tid
            tok_res = self.store.switch_tenant(ctx=ctx, target_tenant_id=tid, request_id=request_id, ip=ip)
            return _json_resp(200, tok_res, request_id, extra_headers={"Set-Cookie": self._auth_cookie_header(tok_res["access_token"])})

        if path == "/api/v1/auth/totp/enroll":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._require_permission("auth:totp", ctx, path, request_id, ip)
            return _json_resp(200, self.store.enroll_totp(ctx=ctx, request_id=request_id, ip=ip), request_id)

        if path == "/api/v1/auth/totp/verify":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._require_permission("auth:totp", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            body = parse_strict_body(raw_body, max_json)
            require_closed_keys(body, required=("code",), allowed=("code",))
            code = check_str(body, "code", min_len=6, max_len=6, pattern=RE_TOTP, required=True)
            assert code
            self.store.verify_totp_enroll(ctx=ctx, code=code, request_id=request_id, ip=ip)
            return _json_resp(204, None, request_id)

        if path == "/api/v1/auth/password/change":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._check_idempotency_header(headers, required=False)
            self._require_permission("auth:password_change", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            body = parse_strict_body(raw_body, max_json)
            require_closed_keys(body, required=("current_password", "new_password"), allowed=("current_password", "new_password"))
            cpw = check_str(body, "current_password", min_len=1, max_len=128, required=True)
            npw = check_str(body, "new_password", min_len=12, max_len=128, required=True)
            assert cpw and npw
            self.store.change_password(ctx=ctx, current_password=cpw, new_password=npw, request_id=request_id, ip=ip)
            return _json_resp(204, None, request_id)

        if path == "/api/v1/me":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            self._require_permission("me:read", ctx, path, request_id, ip)
            return _json_resp(200, self.store.get_me(ctx=ctx), request_id)

        # Consents
        if path == "/api/v1/consents":
            if method == "GET":
                self._require_permission("consent:read", ctx, path, request_id, ip)
                return _json_resp(200, self.store.list_consents(ctx=ctx), request_id)
            if method == "POST":
                self._require_permission("consent:grant", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("purpose", "notice_version"), allowed=("purpose", "notice_version"))
                    pur = check_str(body, "purpose", enum=("ACCOUNT_AND_TAX_PREPARATION", "PRODUCT_ANALYTICS", "MARKETING_COMMUNICATION"), required=True)
                    nv = check_str(body, "notice_version", min_len=1, max_len=20, required=True)
                    assert pur and nv
                    return self.store.record_consent(ctx=ctx, purpose=pur, state="GRANTED", notice_version=nv, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/consents", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/consents/") and path.endswith("/withdraw"):
            segs = path.split("/")
            if len(segs) == 6:
                purpose = segs[4]
                if method != "POST":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
                self._require_permission("consent:withdraw", ctx, path, request_id, ip)
                if purpose not in ("ACCOUNT_AND_TAX_PREPARATION", "PRODUCT_ANALYTICS", "MARKETING_COMMUNICATION"):
                    raise RequestEdgeError(404, "NOT_FOUND", "Unknown consent purpose")
                return self._run_idempotent(
                    ctx=ctx, route_template="/api/v1/consents/{purpose}/withdraw", method="POST",
                    headers=headers, raw_body=raw_body, request_id=request_id, status_ok=200,
                    fn=lambda: self.store.record_consent(ctx=ctx, purpose=purpose, state="WITHDRAWN", notice_version="v1", request_id=request_id, ip=ip),
                )

        # Data export & erasure
        if path == "/api/v1/me/export-requests":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._require_permission("me:export_request", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            def _do_exp():
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=(), allowed=())
                return self.store.request_export(ctx=ctx, request_id=request_id, ip=ip)
            return self._run_idempotent(ctx=ctx, route_template="/api/v1/me/export-requests", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_exp, status_ok=202)

        if path == "/api/v1/me/erasure-requests":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._require_permission("me:erasure_request", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            def _do_er():
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=("confirm",), allowed=("confirm", "reason"))
                if body["confirm"] is not True:
                    raise RequestEdgeError(422, "VALIDATION_FAILED", "confirm must be true", [{"pointer": "/confirm", "code": "ENUM"}])
                rsn = check_str(body, "reason", min_len=1, max_len=500, required=False)
                return self.store.request_erasure(ctx=ctx, reason=rsn, request_id=request_id, ip=ip)
            return self._run_idempotent(ctx=ctx, route_template="/api/v1/me/erasure-requests", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_er, status_ok=202)

        if path.startswith("/api/v1/me/data-requests/"):
            segs = path.split("/")
            if len(segs) == 6:
                drq_id = segs[5]
                if method != "GET":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
                self._require_permission("me:read", ctx, path, request_id, ip)
                return _json_resp(200, self.store.get_data_request(ctx=ctx, drq_id=drq_id), request_id)
            if len(segs) == 7 and segs[6] == "cancel":
                drq_id = segs[5]
                if method != "POST":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
                self._require_permission("me:erasure_request", ctx, path, request_id, ip)
                return self._run_idempotent(
                    ctx=ctx, route_template="/api/v1/me/data-requests/{request_id}/cancel", method="POST",
                    headers=headers, raw_body=raw_body, request_id=request_id, status_ok=200,
                    fn=lambda: self.store.cancel_erasure(ctx=ctx, drq_id=drq_id, request_id=request_id, ip=ip),
                )

        # Firm & Staff
        if path == "/api/v1/firm":
            if method == "POST":
                self._require_permission("firm:create", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_firm():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("name",), allowed=("name",))
                    nm = check_str(body, "name", min_len=1, max_len=200, required=True)
                    assert nm
                    return self.store.create_firm(ctx=ctx, name=nm, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/firm", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_firm, status_ok=201)
            if method == "GET":
                self._require_permission("firm:read", ctx, path, request_id, ip)
                dto = self.store.get_firm(ctx=ctx)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            if method == "PATCH":
                self._check_idempotency_header(headers, required=False)
                self._require_permission("firm:update", ctx, path, request_id, ip)
                ver = self._parse_if_match_for_existing(headers, lambda: self._require_firm_exists(ctx))
                self._check_json_ct(headers)
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=(), allowed=("name",), min_props=1)
                nm = check_str(body, "name", min_len=1, max_len=200, required=True)
                assert nm
                dto = self.store.update_firm(ctx=ctx, name=nm, expected_version=ver, request_id=request_id, ip=ip)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST/PATCH only")

        if path == "/api/v1/staff":
            if method == "GET":
                self._require_permission("staff:list", ctx, path, request_id, ip)
                lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor"})
                return _json_resp(200, self.store.list_staff(ctx=ctx, limit=lim, cursor=cur), request_id)
            if method == "POST":
                self._require_permission("staff:invite", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_inv():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("email", "role"), allowed=("email", "role", "display_name"))
                    em = check_str(body, "email", min_len=3, max_len=254, required=True)
                    rl = check_str(body, "role", enum=("FIRM_ADMIN", "STAFF"), required=True)
                    dn = check_str(body, "display_name", min_len=1, max_len=120, required=False)
                    assert em and rl
                    return self.store.invite_staff(ctx=ctx, email=em, role=rl, display_name=dn, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/staff", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_inv, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/staff/") and len(path.split("/")) == 5:
            uid = path.split("/")[4]
            if method == "GET":
                self._require_permission("staff:list", ctx, path, request_id, ip)
                dto = self.store.get_staff_member(ctx=ctx, user_id=uid)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            if method == "PATCH":
                self._check_idempotency_header(headers, required=False)
                self._require_permission("staff:update", ctx, path, request_id, ip)
                ver = self._parse_if_match_for_existing(headers, lambda: self._require_staff_exists(ctx, uid))
                self._check_json_ct(headers)
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=(), allowed=("role", "status"), min_props=1)
                nr = check_str(body, "role", enum=("FIRM_ADMIN", "STAFF"), required=False)
                ns = check_str(body, "status", enum=("ACTIVE", "DEACTIVATED"), required=False)
                dto = self.store.update_staff_member(ctx=ctx, user_id=uid, new_role=nr, new_status=ns, expected_version=ver, request_id=request_id, ip=ip)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PATCH only")

        # Clients & Imports
        if path == "/api/v1/client-imports":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._require_permission("clients:import", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            def _do_imp():
                body = parse_strict_body(raw_body, int(PARAMS["http.max_body_bytes.client_import_csv"]), allow_csv=True)
                require_closed_keys(body, required=("csv", "dry_run"), allowed=("csv", "dry_run"))
                if not isinstance(body["csv"], str) or not isinstance(body["dry_run"], bool):
                    raise RequestEdgeError(422, "VALIDATION_FAILED", "Expected csv string and dry_run boolean")
                return self.store.import_clients_csv(ctx=ctx, csv_text=body["csv"], dry_run=body["dry_run"], request_id=request_id, ip=ip)
            return self._run_idempotent(ctx=ctx, route_template="/api/v1/client-imports", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_imp, status_ok=200)

        if path == "/api/v1/clients":
            if method == "GET":
                self._require_permission("clients:list", ctx, path, request_id, ip)
                lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor", "status", "q"})
                st_q = qs["status"][0] if "status" in qs else None
                if st_q is not None and st_q not in ("ACTIVE", "ARCHIVED", "PENDING_ERASURE"):
                    raise RequestEdgeError(400, "BAD_REQUEST", "Invalid status filter")
                q_str = qs["q"][0] if "q" in qs else None
                if q_str is not None and len(q_str) > 100:
                    raise RequestEdgeError(400, "BAD_REQUEST", "q filter exceeds maxLength 100")
                return _json_resp(200, self.store.list_clients(ctx=ctx, limit=lim, cursor=cur, status=st_q, q=q_str), request_id)
            if method == "POST":
                self._require_permission("clients:create", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_cli():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("display_name",), allowed=("display_name", "external_ref", "pan"))
                    dn = check_str(body, "display_name", min_len=1, max_len=200, required=True)
                    er = check_str(body, "external_ref", max_len=64, required=False)
                    pan = check_str(body, "pan", pattern=RE_PAN, required=False)
                    assert dn
                    return self.store.create_client(ctx=ctx, display_name=dn, external_ref=er, pan=pan, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/clients", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_cli, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/clients/"):
            segs = path.split("/")
            if len(segs) == 5:
                cid = segs[4]
                if method == "GET":
                    self._require_permission("clients:read", ctx, path, request_id, ip)
                    dto = self.store.get_client(ctx=ctx, cli_id=cid, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "PATCH":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("clients:update", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_client_exists(ctx, cid))
                    self._check_json_ct(headers)
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=(), allowed=("display_name", "external_ref", "pan", "status"), min_props=1)
                    patch: dict[str, Any] = {}
                    if "display_name" in body:
                        patch["display_name"] = check_str(body, "display_name", min_len=1, max_len=200, required=True)
                    if "external_ref" in body:
                        patch["external_ref"] = check_str(body, "external_ref", max_len=64, required=True)
                    if "pan" in body:
                        patch["pan"] = check_str(body, "pan", pattern=RE_PAN, required=True)
                    if "status" in body:
                        patch["status"] = check_str(body, "status", enum=("ACTIVE", "ARCHIVED"), required=True)
                    dto = self.store.update_client(ctx=ctx, cli_id=cid, patch=patch, expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "DELETE":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("clients:delete", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_client_exists(ctx, cid))
                    self.store.delete_client(ctx=ctx, cli_id=cid, expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(204, None, request_id)
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PATCH/DELETE only")
            if len(segs) == 6 and segs[5] == "assignments":
                cid = segs[4]
                if method == "GET":
                    self._require_permission("assignments:read", ctx, path, request_id, ip)
                    dto = self.store.get_assignments(ctx=ctx, cli_id=cid)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "PUT":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("assignments:write", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_client_exists(ctx, cid))
                    self._check_json_ct(headers)
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("user_ids",), allowed=("user_ids",))
                    uids = body["user_ids"]
                    if not isinstance(uids, list) or len(uids) > 50 or len(set(uids)) != len(uids):
                        raise RequestEdgeError(422, "VALIDATION_FAILED", "user_ids must be unique array <= 50", [{"pointer": "/user_ids", "code": "ARRAY"}])
                    dto = self.store.put_assignments(ctx=ctx, cli_id=cid, user_ids=uids, expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PUT only")

        # Returns, Inputs, Compute, Results, Documents
        if path == "/api/v1/returns":
            if method == "GET":
                self._require_permission("returns:list", ctx, path, request_id, ip)
                lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor", "status", "client_id", "period"})
                st_q = qs["status"][0] if "status" in qs else None
                if st_q is not None and st_q not in ("DRAFT_UNAPPROVED", "CALCULATED_UNAPPROVED", "SCOPE_BLOCKED"):
                    raise RequestEdgeError(400, "BAD_REQUEST", "Invalid status filter")
                cid_q = qs["client_id"][0] if "client_id" in qs else None
                per_q = qs["period"][0] if "period" in qs else None
                return _json_resp(200, self.store.list_returns(ctx=ctx, limit=lim, cursor=cur, status=st_q, client_id=cid_q, period=per_q), request_id)
            if method == "POST":
                self._require_permission("returns:create", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_ret():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("period",), allowed=("client_id", "period", "regime_pref", "label"))
                    per = check_str(body, "period", pattern=RE_PERIOD, required=True)
                    cid = check_str(body, "client_id", min_len=1, max_len=40, required=False)
                    rp = check_str(body, "regime_pref", enum=("NEW", "OLD", "COMPARE"), required=False)
                    lbl = check_str(body, "label", max_len=120, required=False)
                    assert per
                    return self.store.create_return(ctx=ctx, period=per, client_id=cid, regime_pref=rp, label=lbl, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/returns", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_ret, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/returns/"):
            segs = path.split("/")
            ret_id = segs[4] if len(segs) >= 5 else ""
            if len(segs) == 5:
                if method == "GET":
                    self._require_permission("returns:read", ctx, path, request_id, ip)
                    dto = self.store.get_return(ctx=ctx, ret_id=ret_id, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "PATCH":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("returns:update", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_return_exists(ctx, ret_id))
                    self._check_json_ct(headers)
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=(), allowed=("regime_pref", "label"), min_props=1)
                    patch: dict[str, Any] = {}
                    if "regime_pref" in body:
                        patch["regime_pref"] = check_str(body, "regime_pref", enum=("NEW", "OLD", "COMPARE"), required=True)
                    if "label" in body:
                        patch["label"] = check_str(body, "label", max_len=120, required=True)
                    dto = self.store.update_return(ctx=ctx, ret_id=ret_id, patch=patch, expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "DELETE":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("returns:delete", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_return_exists(ctx, ret_id))
                    self.store.delete_return(ctx=ctx, ret_id=ret_id, expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(204, None, request_id)
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PATCH/DELETE only")
            if len(segs) == 6 and segs[5] == "income-inputs":
                if method == "GET":
                    self._require_permission("inputs:read", ctx, path, request_id, ip)
                    dto = self.store.get_income_inputs(ctx=ctx, ret_id=ret_id)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                if method == "PUT":
                    self._check_idempotency_header(headers, required=False)
                    self._require_permission("inputs:write", ctx, path, request_id, ip)
                    ver = self._parse_if_match_for_existing(headers, lambda: self._require_return_exists(ctx, ret_id))
                    self._check_json_ct(headers)
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("ici",), allowed=("ici",))
                    if not isinstance(body["ici"], dict):
                        raise RequestEdgeError(422, "VALIDATION_FAILED", "ici must be an object", [{"pointer": "/ici", "code": "WRONG_TYPE"}])
                    dto = self.store.put_income_inputs(ctx=ctx, ret_id=ret_id, ici_doc=body["ici"], expected_version=ver, request_id=request_id, ip=ip)
                    return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PUT only")
            if len(segs) == 6 and segs[5] == "compute":
                if method != "POST":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
                self._require_permission("compute:return", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_comp():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=(), allowed=("include_workings",))
                    inc_w = body.get("include_workings", True)
                    if not isinstance(inc_w, bool):
                        raise RequestEdgeError(422, "VALIDATION_FAILED", "include_workings must be boolean")
                    inp = self.store.get_income_inputs(ctx=ctx, ret_id=ret_id)
                    ici = inp["ici"]
                    payload = ici if "return_input_version" in ici or "return_input" in ici or "ici" in ici else {"ici": ici}
                    run_id = new_id("run")
                    res, pack_refs = self.engine.run_compute(payload, include_workings=inc_w, request_id=request_id, run_id=run_id)
                    return self.store.store_compute_run(ctx=ctx, ret_id=ret_id, openapi_result=res, run_id=run_id, pack_refs=pack_refs, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/returns/{return_id}/compute", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_comp, status_ok=201)
            if len(segs) == 6 and segs[5] == "results":
                if method != "GET":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
                self._require_permission("results:read", ctx, path, request_id, ip)
                lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor"})
                return _json_resp(200, self.store.list_results(ctx=ctx, ret_id=ret_id, limit=lim, cursor=cur), request_id)
            if len(segs) == 7 and segs[5] == "results":
                run_id = segs[6]
                if method != "GET":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
                self._require_permission("results:read", ctx, path, request_id, ip)
                return _json_resp(200, self.store.get_result(ctx=ctx, ret_id=ret_id, run_id=run_id, request_id=request_id, ip=ip), request_id)
            if len(segs) == 8 and segs[5] == "results" and segs[7] == "export":
                run_id = segs[6]
                if method != "GET":
                    raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
                self._require_permission("results:read", ctx, path, request_id, ip)
                unknown = sorted(k for k in qs if k != "format")
                if unknown:
                    raise RequestEdgeError(400, "BAD_REQUEST", f"Unknown query param {unknown[0]!r}")
                fmt_vals = qs.get("format", ["html"])
                if len(fmt_vals) != 1 or fmt_vals[0] not in ("html", "json"):
                    raise RequestEdgeError(400, "BAD_REQUEST", "format must be 'html' or 'json'")
                fmt = fmt_vals[0]
                export_ctx = self.store.get_result_export_context(
                    ctx=ctx, ret_id=ret_id, run_id=run_id, export_format=fmt, request_id=request_id, ip=ip
                )
                if fmt == "json":
                    return _json_resp(
                        200,
                        build_json_export(export_ctx),
                        request_id,
                        extra_headers={"Content-Disposition": f'attachment; filename="taxdesk_result_{run_id}.json"'},
                    )
                html_bytes = render_html_export(export_ctx).encode("utf-8")
                hdrs = dict(API_SECURITY_HEADERS)
                hdrs["Content-Type"] = "text/html; charset=utf-8"
                hdrs["Content-Security-Policy"] = EXPORT_HTML_CSP
                hdrs["Content-Disposition"] = f'inline; filename="taxdesk_result_{run_id}.html"'
                hdrs["X-Request-Id"] = request_id
                return HttpResponse(200, hdrs, html_bytes)
            if len(segs) == 6 and segs[5] == "documents":
                if method == "GET":
                    self._require_permission("documents:list", ctx, path, request_id, ip)
                    lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor"})
                    return _json_resp(200, self.store.list_documents(ctx=ctx, ret_id=ret_id, limit=lim, cursor=cur), request_id)
                if method == "POST":
                    self._require_permission("documents:create", ctx, path, request_id, ip)
                    self._check_json_ct(headers)
                    def _do_doc():
                        body = parse_strict_body(raw_body, max_json)
                        require_closed_keys(body, required=("doc_type",), allowed=("doc_type", "file_name", "content_type", "size_bytes", "sha256", "status"))
                        check_str(body, "doc_type", min_len=1, max_len=40, required=True)
                        check_str(body, "file_name", max_len=255, required=False)
                        check_str(body, "content_type", max_len=100, required=False)
                        check_str(body, "sha256", pattern=RE_SHA256, required=False)
                        check_str(body, "status", enum=("REQUESTED", "RECEIVED"), required=False)
                        if "size_bytes" in body:
                            sb = body["size_bytes"]
                            if isinstance(sb, bool) or not isinstance(sb, int) or sb < 0 or sb > 10485760:
                                raise RequestEdgeError(422, "VALIDATION_FAILED", "Invalid size_bytes")
                        return self.store.create_document(ctx=ctx, ret_id=ret_id, data=body, request_id=request_id, ip=ip)
                    return self._run_idempotent(ctx=ctx, route_template="/api/v1/returns/{return_id}/documents", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_doc, status_ok=201)
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/documents/") and len(path.split("/")) == 5:
            doc_id = path.split("/")[4]
            if method == "GET":
                self._require_permission("documents:read", ctx, path, request_id, ip)
                dto = self.store.get_document(ctx=ctx, doc_id=doc_id, request_id=request_id, ip=ip)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            if method == "PATCH":
                self._check_idempotency_header(headers, required=False)
                self._require_permission("documents:update", ctx, path, request_id, ip)
                ver = self._parse_if_match_for_existing(headers, lambda: self._require_doc_exists(ctx, doc_id))
                self._check_json_ct(headers)
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=(), allowed=("doc_type", "file_name", "status"), min_props=1)
                patch: dict[str, Any] = {}
                if "doc_type" in body:
                    patch["doc_type"] = check_str(body, "doc_type", min_len=1, max_len=40, required=True)
                if "file_name" in body:
                    patch["file_name"] = check_str(body, "file_name", max_len=255, required=True)
                if "status" in body:
                    patch["status"] = check_str(body, "status", enum=("REQUESTED", "RECEIVED", "REJECTED", "NOT_APPLICABLE"), required=True)
                dto = self.store.update_document(ctx=ctx, doc_id=doc_id, patch=patch, expected_version=ver, request_id=request_id, ip=ip)
                return _json_resp(200, dto, request_id, extra_headers={"ETag": f'"v{dto["version"]}"'})
            if method == "DELETE":
                self._check_idempotency_header(headers, required=False)
                self._require_permission("documents:delete", ctx, path, request_id, ip)
                ver = self._parse_if_match_for_existing(headers, lambda: self._require_doc_exists(ctx, doc_id))
                self.store.delete_document(ctx=ctx, doc_id=doc_id, expected_version=ver, request_id=request_id, ip=ip)
                return _json_resp(204, None, request_id)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/PATCH/DELETE only")

        # Audit
        if path == "/api/v1/audit-events":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            self._require_permission("audit:read", ctx, path, request_id, ip)
            lim, cur = self._parse_limit_cursor(qs, {"limit", "cursor", "resource_type", "resource_id", "actor_user_id"})
            return _json_resp(
                200,
                self.store.list_audit_events(
                    tenant_id=ctx["tenant_id"],
                    limit=lim,
                    cursor=cur,
                    resource_type=qs["resource_type"][0] if "resource_type" in qs else None,
                    resource_id=qs["resource_id"][0] if "resource_id" in qs else None,
                    actor_user_id=qs["actor_user_id"][0] if "actor_user_id" in qs else None,
                ),
                request_id,
            )

        if path == "/api/v1/audit-events/verify":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            self._require_permission("audit:verify", ctx, path, request_id, ip)
            unknown = sorted(k for k in qs if k != "anchor")
            if unknown:
                raise RequestEdgeError(400, "BAD_REQUEST", f"Unknown query param {unknown[0]!r}")
            anchor = qs["anchor"][0] if "anchor" in qs else None
            if anchor is not None and not RE_SHA256.fullmatch(anchor):
                raise RequestEdgeError(400, "BAD_REQUEST", "anchor must be 64 lowercase hex chars")
            return _json_resp(200, self.store.verify_audit_chain(tenant_id=ctx["tenant_id"], anchor=anchor), request_id)

        # CA Assist quotes (self-scoped; no AI-agent fee; declining costs Rs 0.00)
        if path == "/api/v1/ca-assist/quotes":
            if method == "GET":
                self._require_permission("ca_assist:quote", ctx, path, request_id, ip)
                return _json_resp(200, self.store.list_ca_assist_quotes(ctx=ctx), request_id)
            if method == "POST":
                self._require_permission("ca_assist:quote", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_quote():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("action",), allowed=("action", "return_id", "use_credit"))
                    act = check_str(body, "action", enum=("ACCEPT", "DECLINE"), required=True)
                    ret_id_opt = check_str(body, "return_id", min_len=1, max_len=40, required=False)
                    use_cr = body.get("use_credit", True)
                    if not isinstance(use_cr, bool):
                        raise RequestEdgeError(422, "VALIDATION_FAILED", "use_credit must be boolean", [{"pointer": "/use_credit", "code": "WRONG_TYPE"}])
                    assert act
                    return self.store.create_ca_assist_quote(ctx=ctx, action=act, return_id=ret_id_opt, use_credit=use_cr, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/ca-assist/quotes", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_quote, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        # Platform Ops
        if path == "/api/v1/ops/metrics":
            if method != "GET":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET only")
            self._require_permission("ops:metrics", ctx, path, request_id, ip)
            return _json_resp(200, self.store.get_ops_metrics(engine_workers_alive=self.engine.alive_count()), request_id)

        if path == "/api/v1/ops/pricing-versions":
            if method == "GET":
                self._require_permission("ops:pricing_manage", ctx, path, request_id, ip)
                return _json_resp(200, self.store.list_pricing_versions(), request_id)
            if method == "POST":
                self._require_permission("ops:pricing_manage", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_pv():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("ca_fee", "platform_fee"), allowed=("ca_fee", "platform_fee", "note"))
                    note = check_str(body, "note", max_len=240, required=False)
                    return self.store.create_pricing_version(ctx=ctx, ca_fee_raw=body["ca_fee"], platform_fee_raw=body["platform_fee"], note=note, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/ops/pricing-versions", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_pv, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path == "/api/v1/ops/credits":
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._require_permission("ops:credits_manage", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            def _do_cr():
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=("user_id", "amount", "reason"), allowed=("user_id", "amount", "reason"))
                uid = check_str(body, "user_id", min_len=1, max_len=40, required=True)
                rsn = check_str(body, "reason", min_len=1, max_len=200, required=True)
                assert uid and rsn
                return self.store.grant_credit(ctx=ctx, target_user_id=uid, amount_raw=body["amount"], reason=rsn, request_id=request_id, ip=ip)
            return self._run_idempotent(ctx=ctx, route_template="/api/v1/ops/credits", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_cr, status_ok=201)

        if path == "/api/v1/ops/refunds":
            if method == "GET":
                self._require_permission("ops:refunds_manage", ctx, path, request_id, ip)
                return _json_resp(200, self.store.list_refunds(), request_id)
            if method == "POST":
                self._require_permission("ops:refunds_manage", ctx, path, request_id, ip)
                self._check_json_ct(headers)
                def _do_ref():
                    body = parse_strict_body(raw_body, max_json)
                    require_closed_keys(body, required=("quote_id", "amount", "reason"), allowed=("quote_id", "amount", "reason"))
                    qid = check_str(body, "quote_id", min_len=1, max_len=40, required=True)
                    rsn = check_str(body, "reason", min_len=1, max_len=200, required=True)
                    assert qid and rsn
                    return self.store.record_refund(ctx=ctx, quote_id=qid, amount_raw=body["amount"], reason=rsn, request_id=request_id, ip=ip)
                return self._run_idempotent(ctx=ctx, route_template="/api/v1/ops/refunds", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_ref, status_ok=201)
            raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "GET/POST only")

        if path.startswith("/api/v1/ops/tenants/") and path.endswith("/suspend") and len(path.split("/")) == 7:
            tid = path.split("/")[5]
            if method != "POST":
                raise RequestEdgeError(405, "METHOD_NOT_ALLOWED", "POST only")
            self._require_permission("ops:tenant_suspend", ctx, path, request_id, ip)
            self._check_json_ct(headers)
            def _do_sus():
                body = parse_strict_body(raw_body, max_json)
                require_closed_keys(body, required=("reason",), allowed=("reason",))
                rsn = check_str(body, "reason", min_len=1, max_len=200, required=True)
                assert rsn
                return self.store.suspend_tenant(ctx=ctx, target_tenant_id=tid, reason=rsn, request_id=request_id, ip=ip)
            return self._run_idempotent(ctx=ctx, route_template="/api/v1/ops/tenants/{tenant_id}/suspend", method="POST", headers=headers, raw_body=raw_body, request_id=request_id, fn=_do_sus, status_ok=200)

        raise RequestEdgeError(404, "NOT_FOUND", "Endpoint not found")
