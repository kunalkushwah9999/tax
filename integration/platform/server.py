"""Hardened stdlib ThreadingHTTPServer wrapper for TaxDesk (HTTP + same-origin static UI)."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from typing import Any

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import API_SECURITY_HEADERS, EngineWorkerPool, HttpResponse, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402
from integration.platform.strict_json import PARAMS  # noqa: E402


class _HeaderLimitExceeded(Exception):
    """Raised when incoming request line + headers exceed http.max_header_bytes."""


class _BoundedHeaderReader:
    """Byte-counting reader enforcing cumulative header budget before parse_headers allocates."""

    def __init__(self, rfile: Any, remaining: int) -> None:
        self._rfile = rfile
        self._remaining = remaining

    def readline(self, size: int = -1) -> bytes:
        cap = self._remaining + 1 if size < 0 else min(size, self._remaining + 1)
        data = self._rfile.readline(cap)
        self._remaining -= len(data)
        if self._remaining < 0:
            raise _HeaderLimitExceeded()
        return data

    def read(self, size: int = -1) -> bytes:
        cap = self._remaining + 1 if size < 0 else min(size, self._remaining + 1)
        data = self._rfile.read(cap)
        self._remaining -= len(data)
        if self._remaining < 0:
            raise _HeaderLimitExceeded()
        return data


def _edge_problem(status: int, code: str, title: str, detail: str) -> HttpResponse:
    hdrs = dict(API_SECURITY_HEADERS)
    hdrs["Content-Type"] = "application/problem+json; charset=utf-8"
    hdrs["Connection"] = "close"
    hdrs["X-Request-Id"] = "req_edge_0001"
    payload = {
        "type": f"urn:taxdesk:error:{code}",
        "title": title,
        "status": status,
        "code": code,
        "detail": detail[:500],
        "request_id": "req_edge_0001",
    }
    return HttpResponse(status, hdrs, json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


class TaxDeskHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 128

    def __init__(
        self,
        server_address: tuple[str, int],
        app: TaxDeskApp,
        *,
        trust_proxy: bool = False,
        allowed_hosts: frozenset[str] | None = None,
    ) -> None:
        self.tax_app = app
        self.trust_proxy = trust_proxy
        self.allowed_hosts = allowed_hosts if allowed_hosts is not None else frozenset({"127.0.0.1", "localhost", "::1"})
        super().__init__(server_address, _RequestHandler)


def _extract_hostname(host_hdr: str) -> str | None:
    s = host_hdr.strip().lower()
    if not s or any(ch in s for ch in " \t/@\\"):
        return None
    if s.startswith("["):
        end = s.find("]")
        if end <= 1:
            return None
        rest = s[end + 1 :]
        if rest:
            port_s = rest[1:]
            if not rest.startswith(":") or not port_s.isascii() or not port_s.isdigit():
                return None
            if not (1 <= int(port_s) <= 65535):
                return None
        return s[1:end]
    if ":" in s:
        h, _, p = s.rpartition(":")
        if not h or not p.isascii() or not p.isdigit() or ":" in h:
            return None
        if not (1 <= int(p) <= 65535):
            return None
        return h
    return s


class _RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "TaxDesk"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress default noisy stderr logging with raw paths/queries (API_CONVENTIONS section 9)
        return

    def setup(self) -> None:
        super().setup()
        self.request.settimeout(int(PARAMS["http.read_timeout_ms"]) / 1000.0)  # not money

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        err_code = "NOT_IMPLEMENTED" if code == 501 else ("METHOD_NOT_ALLOWED" if code == 405 else "BAD_REQUEST")
        self.close_connection = True
        self._send(_edge_problem(int(code), err_code, message or "Request Error", explain or message or "Invalid HTTP request"))

    def handle_one_request(self) -> None:
        max_hdr = int(PARAMS["http.max_header_bytes"])
        try:
            self.raw_requestline = self.rfile.readline(max_hdr + 1)
            if len(self.raw_requestline) > max_hdr:
                self.requestline = ""
                self.request_version = ""
                self.command = ""
                self.close_connection = True
                self._send(_edge_problem(431, "HEADER_TOO_LARGE", "Request Header Fields Too Large", "Request line exceeds max_header_bytes"))
                return
            if not self.raw_requestline:
                self.close_connection = True
                return
            orig_rfile = self.rfile
            self.rfile = _BoundedHeaderReader(orig_rfile, max_hdr - len(self.raw_requestline))
            try:
                parsed_ok = self.parse_request()
            except _HeaderLimitExceeded:
                self.headers = None
                self.close_connection = True
                self._send(_edge_problem(431, "HEADER_TOO_LARGE", "Request Header Fields Too Large", "Request headers exceed max_header_bytes"))
                return
            finally:
                self.rfile = orig_rfile
            if not parsed_ok:
                return
            mname = "do_" + self.command
            if not hasattr(self, mname):
                self.send_error(405, "Method Not Allowed", f"Unsupported method {self.command}")
                return
            getattr(self, mname)()
            self.wfile.flush()
        except TimeoutError:
            self.close_connection = True
            self._send(_edge_problem(408, "REQUEST_TIMEOUT", "Request Timeout", "Client read timed out"))
            return
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.close_connection = True
            return

    def _handle_method(self, method: str) -> None:
        # Reject duplicate Host headers and foreign DNS-rebinding Host headers
        host_list = self.headers.get_all("Host") or []
        if len(host_list) > 1:
            self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Multiple Host headers not allowed"))
            return
        if host_list:
            hostname = _extract_hostname(host_list[0])
            if hostname is None or hostname not in self.server.allowed_hosts:
                self._send(_edge_problem(421, "MISDIRECTED_HOST", "Misdirected Request", "Host header not permitted on loopback server"))
                return
        # Reject ANY Transfer-Encoding and duplicate Content-Length BEFORE reading socket
        if self.headers.get_all("Transfer-Encoding"):
            self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Transfer-Encoding header not allowed"))
            return
        cl_list = self.headers.get_all("Content-Length") or []
        if len(cl_list) > 1:
            self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Multiple Content-Length headers not allowed"))
            return

        max_allowed = int(PARAMS["http.max_body_bytes.client_import_csv"])
        body = b""
        if method in ("GET", "HEAD", "DELETE"):
            if cl_list:
                raw_cl = cl_list[0].strip()
                if not raw_cl.isascii() or not raw_cl.isdigit() or int(raw_cl) != 0:
                    self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Unexpected Content-Length on bodyless method"))
                    return
        elif method in ("POST", "PUT", "PATCH"):
            if not cl_list or not cl_list[0].strip().isascii() or not cl_list[0].strip().isdigit():
                self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Valid Content-Length required"))
                return
            cl = int(cl_list[0].strip())
            if cl > max_allowed:
                self._send(_edge_problem(413, "BODY_TOO_LARGE", "Payload Too Large", "Content-Length exceeds limit"))
                return
            if cl > 0:
                try:
                    body = self.rfile.read(cl)
                except TimeoutError:
                    self._send(_edge_problem(408, "REQUEST_TIMEOUT", "Request Timeout", "Request body read timed out"))
                    return
                if len(body) != cl:
                    self._send(_edge_problem(400, "BAD_REQUEST", "Bad Request", "Incomplete request body"))
                    return

        req_headers = {k: v for k, v in self.headers.items()}
        if getattr(self.server, "trust_proxy", False):
            ip = req_headers.get("X-Real-IP") or self.client_address[0]
        else:
            ip = self.client_address[0]
        try:
            resp = self.server.tax_app.handle(method, self.path, req_headers, body, client_ip=ip)
        except Exception:
            resp = _edge_problem(500, "INTERNAL", "Internal Server Error", "Internal error; quote request_id")
        self._send(resp)

    def _send(self, resp: HttpResponse) -> None:
        try:
            self.send_response(resp.status)
            conn_hdr = (resp.headers.get("Connection") or "").lower()
            req_conn = (self.headers.get("Connection") or "").lower() if self.headers else ""
            closing = conn_hdr == "close" or req_conn == "close"
            for k, v in resp.headers.items():
                self.send_header(k, v)
            if closing:
                self.close_connection = True
                if "connection" not in {k.lower() for k in resp.headers}:
                    self.send_header("Connection", "close")
            else:
                self.send_header("Keep-Alive", "timeout=5, max=100")
            if resp.status != 204:
                self.send_header("Content-Length", str(len(resp.body)))
            self.end_headers()
            if resp.body and resp.status != 204:
                self.wfile.write(resp.body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.close_connection = True

    def do_GET(self) -> None:
        self._handle_method("GET")

    def do_HEAD(self) -> None:
        self._handle_method("HEAD")

    def do_POST(self) -> None:
        self._handle_method("POST")

    def do_PUT(self) -> None:
        self._handle_method("PUT")

    def do_PATCH(self) -> None:
        self._handle_method("PATCH")

    def do_DELETE(self) -> None:
        self._handle_method("DELETE")


def create_server(host: str = "127.0.0.1", port: int = 8790, db_path: str = ":memory:", *, pbkdf2_iterations: int | None = None, warm_workers: bool = True) -> TaxDeskHTTPServer:
    store = TaxDeskStore(db_path=db_path, pbkdf2_iterations=pbkdf2_iterations)
    pool = EngineWorkerPool(repo_root=REPO_ROOT)
    if warm_workers:
        pool.warm_all()
    app = TaxDeskApp(store=store, engine_pool=pool)
    return TaxDeskHTTPServer((host, port), app)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run TaxDesk S4/S5 HTTP + UI server (127.0.0.1 only).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--db", default=":memory:")
    args = parser.parse_args(argv)
    srv = create_server(host=args.host, port=args.port, db_path=args.db, warm_workers=True)
    print(f"TAXDESK_LISTENING http://{srv.server_address[0]}:{srv.server_address[1]}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        srv.tax_app.engine.close()
        srv.tax_app.store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
