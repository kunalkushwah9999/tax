#!/usr/bin/env python3
"""Read-only post-deploy HTTP/HTTPS smoke verifier for ReduceTaxPe (stdlib only, zero secrets/PII).

Checks:
  1. GET /health -> 200 JSON status='ok'
  2. GET /ready -> 200 JSON status='ready', cpp_engine='up'
  3. GET / -> 200 HTML with CSP, X-Frame-Options, nosniff, Referrer-Policy, COOP, CORP, Policies
  4. GET /styles/app.css (Accept-Encoding: gzip) -> 200, gzip + Vary + ETag; conditional If-None-Match -> 304
  5. GET /api/v2/presets (Accept-Encoding: gzip) -> 200, NO Content-Encoding (BREACH defense), Cache-Control: no-store
  6. Optional --expect-hsts verifies Strict-Transport-Security on HTTPS deployments behind Nginx
"""
from __future__ import annotations

import argparse
import gzip
import http.client
import json
import ssl
import sys
from typing import Any
from urllib.parse import urlparse

REQUIRED_BASE_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "x-permitted-cross-domain-policies": "none",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
}


def _fetch(
    base_url: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_s: float = 10.0,  # not money
    allow_http: bool = False,
) -> tuple[int, dict[str, str], bytes]:
    parsed = urlparse(base_url)
    scheme = parsed.scheme.lower()
    if scheme == "http" and not allow_http:
        raise ValueError("Refusing plain HTTP target without --allow-http (use HTTPS in production)")
    if scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Invalid base URL: {base_url!r}")
    port = parsed.port or (443 if scheme == "https" else 80)
    if scheme == "https":
        ctx = ssl.create_default_context()
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(parsed.hostname, port, timeout=timeout_s, context=ctx)
    else:
        conn = http.client.HTTPConnection(parsed.hostname, port, timeout=timeout_s)
    try:
        conn.request("GET", path, headers=dict(headers or {}))
        resp = conn.getresponse()
        body = resp.read(2_097_152)
        rh = {k.lower(): v for k, v in resp.getheaders()}
        return int(resp.status), rh, body
    finally:
        conn.close()


def run_smoke_check(
    base_url: str,
    *,
    allow_http: bool = False,
    expect_hsts: bool = False,
    timeout_s: float = 10.0,  # not money
) -> dict[str, Any]:
    """Execute read-only checks and return structured pass/fail report (never mutates server state)."""
    base = base_url.rstrip("/")
    checks: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    # 1. /health
    st, rh, body = _fetch(base, "/health", timeout_s=timeout_s, allow_http=allow_http)
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        doc = {}
    record("health", st == 200 and doc.get("status") == "ok", f"status={st} body_status={doc.get('status')}")

    # 2. /ready
    st_r, _rh_r, body_r = _fetch(base, "/ready", timeout_s=timeout_s, allow_http=allow_http)
    try:
        doc_r = json.loads(body_r.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        doc_r = {}
    record("ready", st_r == 200 and doc_r.get("status") == "ready" and doc_r.get("cpp_engine") == "up", f"status={st_r} engine={doc_r.get('cpp_engine')}")

    # 3. / (HTML + security headers)
    st_h, rh_h, body_h = _fetch(base, "/", timeout_s=timeout_s, allow_http=allow_http)
    hdr_ok = all(rh_h.get(k, "").lower() == v.lower() for k, v in REQUIRED_BASE_HEADERS.items())
    csp_ok = "default-src 'self'" in rh_h.get("content-security-policy", "")
    coop_ok = rh_h.get("cross-origin-opener-policy", "") in ("same-origin", "same-origin-allow-popups")
    record("index_html_and_headers", st_h == 200 and b"ReduceTaxPe" in body_h and hdr_ok and csp_ok and coop_ok, f"status={st_h} base_hdrs={hdr_ok} csp={csp_ok} coop={coop_ok}")

    if expect_hsts:
        hsts = rh_h.get("strict-transport-security", "")
        record("hsts", "max-age=" in hsts.lower(), f"hsts={hsts or 'missing'}")

    # 4. /styles/app.css (gzip + ETag + 304)
    st_c, rh_c, body_c = _fetch(base, "/styles/app.css", headers={"Accept-Encoding": "gzip"}, timeout_s=timeout_s, allow_http=allow_http)
    etag = rh_c.get("etag", "")
    gz_ok = False
    if st_c == 200 and rh_c.get("content-encoding", "").lower() == "gzip":
        try:
            gz_ok = b"ReduceTaxPe" in gzip.decompress(body_c)
        except OSError:
            gz_ok = False
    record("static_gzip_and_etag", st_c == 200 and gz_ok and bool(etag) and "accept-encoding" in rh_c.get("vary", "").lower(), f"status={st_c} gz={gz_ok} etag={bool(etag)}")

    if etag:
        st_304, _rh_304, body_304 = _fetch(base, "/styles/app.css", headers={"If-None-Match": etag}, timeout_s=timeout_s, allow_http=allow_http)
        record("static_304_not_modified", st_304 == 304 and len(body_304) == 0, f"status={st_304} bytes={len(body_304)}")
    else:
        record("static_304_not_modified", False, "skipped: missing ETag")

    # 5. /api/v2/presets (no-store + NO gzip for BREACH defense)
    st_a, rh_a, _body_a = _fetch(base, "/api/v2/presets", headers={"Accept-Encoding": "gzip"}, timeout_s=timeout_s, allow_http=allow_http)
    no_gz = "content-encoding" not in rh_a
    no_store = rh_a.get("cache-control", "").lower() == "no-store"
    record("api_no_gzip_no_store", st_a == 200 and no_gz and no_store, f"status={st_a} no_gzip={no_gz} no_store={no_store}")

    # 6. Path traversal probe must return 404
    st_t, _rh_t, _body_t = _fetch(base, "/%252e%252e/backend/server.py", timeout_s=timeout_s, allow_http=allow_http)
    record("traversal_blocked", st_t == 404, f"status={st_t}")

    passed = sum(1 for c in checks if c["ok"])
    return {
        "ok": passed == len(checks),
        "target": base,
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only post-deploy smoke check for ReduceTaxPe")
    ap.add_argument("base_url", help="Target origin, e.g. https://tax.example.invalid")
    ap.add_argument("--allow-http", action="store_true", help="Permit plain http:// (local/CI smoke only)")
    ap.add_argument("--expect-hsts", action="store_true", help="Require Strict-Transport-Security header")
    ap.add_argument("--timeout", type=float, default=10.0, help="Per-request timeout seconds")  # not money
    args = ap.parse_args(argv)
    try:
        report = run_smoke_check(args.base_url, allow_http=args.allow_http, expect_hsts=args.expect_hsts, timeout_s=args.timeout)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
