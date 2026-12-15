"""Hardened stdlib ThreadingHTTPServer wrapper for TaxDesk (HTTP + same-origin static UI)."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from typing import Any

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import EngineWorkerPool, HttpResponse, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402
from integration.platform.strict_json import PARAMS  # noqa: E402


class TaxDeskHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, server_address: tuple[str, int], app: TaxDeskApp) -> None:
        self.tax_app = app
        super().__init__(server_address, _RequestHandler)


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

    def _handle_method(self, method: str) -> None:
        req_headers = {k: v for k, v in self.headers.items()}
        # Reject chunked transfer encoding and oversize Content-Length BEFORE reading socket
        te = (req_headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            self._send(HttpResponse(400, {"Content-Type": "application/problem+json", "Cache-Control": "no-store", "Connection": "close"}, b'{"type":"urn:taxdesk:error:BAD_REQUEST","title":"Bad Request","status":400,"code":"BAD_REQUEST","detail":"Chunked transfer encoding not allowed","request_id":"req_edge_0001"}'))
            return

        max_allowed = int(PARAMS["http.max_body_bytes.client_import_csv"])
        raw_cl = req_headers.get("Content-Length")
        body = b""
        if method in ("POST", "PUT", "PATCH"):
            if raw_cl is None or not raw_cl.strip().isdigit():
                self._send(HttpResponse(400, {"Content-Type": "application/problem+json", "Cache-Control": "no-store", "Connection": "close"}, b'{"type":"urn:taxdesk:error:BAD_REQUEST","title":"Bad Request","status":400,"code":"BAD_REQUEST","detail":"Valid Content-Length required","request_id":"req_edge_0001"}'))
                return
            cl = int(raw_cl.strip())
            if cl > max_allowed:
                self._send(HttpResponse(413, {"Content-Type": "application/problem+json", "Cache-Control": "no-store", "Connection": "close"}, b'{"type":"urn:taxdesk:error:BODY_TOO_LARGE","title":"Payload Too Large","status":413,"code":"BODY_TOO_LARGE","detail":"Content-Length exceeds limit","request_id":"req_edge_0001"}'))
                return
            if cl > 0:
                body = self.rfile.read(cl)

        ip = req_headers.get("X-Real-IP") or self.client_address[0]
        resp = self.server.tax_app.handle(method, self.path, req_headers, body, client_ip=ip)
        self._send(resp)

    def _send(self, resp: HttpResponse) -> None:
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


def create_server(host: str = "127.0.0.1", port: int = 8790, db_path: str = ":memory:", *, pbkdf2_iterations: int | None = None, warm_workers: bool = False) -> TaxDeskHTTPServer:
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
