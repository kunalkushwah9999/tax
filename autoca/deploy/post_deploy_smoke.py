"""Zero-PII post-deploy smoke verifier for ReduceTaxPe (safe for localhost or live HTTPS).

Checks health, dual C++20 engines, PWA/SEO endpoints, template leak block, security headers,
normal + complex orchestration routes (draft-only), Dukaan GST, 415 guard & 401 AuthZ gates.
Writes zero database records and prints zero secrets.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
import sys
from typing import Any
import urllib.error
import urllib.request


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        return None


def _req(base: str, method: str, path: str, body: dict[str, Any] | bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    url = base.rstrip("/") + path
    hdrs = dict(headers or {})
    raw: bytes | None = None
    if body is not None:
        raw = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw, method=method, headers=hdrs)
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(req, timeout=10) as resp:  # not money
            return int(resp.status), {k.lower(): v for k, v in resp.headers.items()}, resp.read(262144)
    except urllib.error.HTTPError as exc:
        try:
            return int(exc.code), {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}, exc.read(65536)
        finally:
            exc.close()


def run_smoke(base_url: str) -> dict[str, Any]:
    base = base_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("base_url must start with http:// or https://")
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    # 1. Liveness & readiness (both C++20 engines)
    st_h, _, raw_h = _req(base, "GET", "/health")
    check("health_200", st_h == 200 and b'"ok"' in raw_h, f"HTTP {st_h}")
    st_r, _, raw_r = _req(base, "GET", "/ready")
    check("ready_200", st_r == 200 and b"FY2025-26" in raw_r and b"TY2026-27" in raw_r, f"HTTP {st_r}")

    # 2. UI, security headers, PWA/SEO & template leak block
    st_ui, rh_ui, body_ui = _req(base, "GET", "/")
    check("ui_200_brand", st_ui == 200 and b"ReduceTaxPe" in body_ui, f"HTTP {st_ui}")
    check("hdr_nosniff", rh_ui.get("x-content-type-options") == "nosniff", str(rh_ui.get("x-content-type-options")))
    check("hdr_xfo_deny", rh_ui.get("x-frame-options") == "DENY", str(rh_ui.get("x-frame-options")))
    check("hdr_csp", "default-src 'self'" in rh_ui.get("content-security-policy", ""), "csp check")
    check("hdr_referrer", rh_ui.get("referrer-policy") == "no-referrer", str(rh_ui.get("referrer-policy")))
    if base.startswith("https://"):
        check("hdr_hsts_https", "max-age=" in rh_ui.get("strict-transport-security", ""), "hsts check")
    for pth in ("/sw.js", "/manifest.webmanifest", "/robots.txt", "/sitemap.xml"):
        st_p, _, _ = _req(base, "GET", pth)
        check(f"static_{pth}", st_p == 200, f"HTTP {st_p}")
    st_tpl, _, _ = _req(base, "GET", "/.well-known/assetlinks.json.template")
    check("template_blocked_404", st_tpl == 404, f"HTTP {st_tpl}")

    # 3. Normal & complex draft-only tax routing checks (zero DB writes)
    for label, payload, exp_route, exp_status in (
        ("normal_salaried", {"period": "FY2025-26", "filing_type": "ORIGINAL", "deductions_claimed": {"80C": "50000.00"}}, "AUTO_DRAFT_VERIFIED_MATH", "CALCULATED_UNAPPROVED"),
        ("belated_h8", {"period": "FY2025-26", "filing_type": "BELATED"}, "AUTO_DRAFT_VERIFIED_MATH", "CALCULATED_UNAPPROVED"),
        ("hni_div_f05", {"period": "FY2025-26", "dividend_income": "150000.00", "total_income_est": "25000000.00"}, "ORDER_DEPENDENT_REVIEW", "CALCULATED_UNAPPROVED"),
        ("audit_44ab", {"period": "FY2025-26", "business_bp_input": {"period": "FY2025-26", "act": "ITA_1961", "net_profit_books": "2500000.00", "turnover": "120000000.00"}}, "CA_REQUIRED_BY_LAW", "EXPERT_REVIEW_REQUIRED"),
        ("notice_148", {"period": "FY2025-26", "notice_input": {"period": "FY2025-26", "act": "ITA_1961", "section": "148"}}, "CA_REQUIRED_BY_LAW", "EXPERT_REVIEW_REQUIRED"),
        ("ty2627_gated", {"period": "TY2026-27"}, "CA_REQUIRED_BY_LAW", "SCOPE_BLOCKED"),
    ):
        st_o, rh_o, raw_o = _req(base, "POST", "/api/v2/orchestrate/deep-check", payload)
        ok_o = False
        if st_o == 200:
            doc = json.loads(raw_o.decode("utf-8"))
            ok_o = (
                doc.get("route") == exp_route
                and doc.get("status") == exp_status
                and doc.get("draft_only") is True
                and all(v is False for v in (doc.get("claims") or {}).values())
                and "no-store" in rh_o.get("cache-control", "").lower()
            )
            if label == "belated_h8":
                ok_o = ok_o and bool((doc.get("tax_optimizer") or {}).get("belated_guard_applied"))
        check(f"orch_{label}", ok_o, f"HTTP {st_o}")

    # 4. Dukaan GST Rule 88A draft-only check
    st_g, _, raw_g = _req(base, "POST", "/api/v2/gst/dukaan-monthly", {
        "month_label": "Smoke",
        "sales_taxable": "500000.00",
        "gst_rate_pct": "18",
        "itc_books_total": "60000.00",
        "itc_in_2b": "45000.00",
        "inter_state": False,
    })
    ok_g = False
    if st_g == 200:
        dg = json.loads(raw_g.decode("utf-8"))
        ok_g = Decimal(str(dg.get("itc_cash_at_risk", "-1"))) == Decimal("15000.00") and dg.get("filed_with_gstn") is False
    check("gst_dukaan_draft", ok_g, f"HTTP {st_g}")

    # 5. Edge security guards (415 non-JSON & 401 anonymous owner routes)
    st_415, _, _ = _req(base, "POST", "/api/v2/orchestrate/deep-check", b'{"period":"FY2025-26"}', {"Content-Type": "text/plain"})
    check("sec_content_type_415", st_415 == 415, f"HTTP {st_415}")
    st_ir, _, _ = _req(base, "GET", "/api/v2/integrations/readiness")
    check("sec_integrations_401", st_ir == 401, f"HTTP {st_ir}")
    st_sm, _, _ = _req(base, "GET", "/api/v2/saas/metrics")
    check("sec_saas_metrics_401", st_sm == 401, f"HTTP {st_sm}")

    passed = sum(1 for c in checks if c["ok"])
    failed = [c for c in checks if not c["ok"]]
    return {
        "base_url": base,
        "total": len(checks),
        "passed": passed,
        "failed": len(failed),
        "ok": len(failed) == 0,
        "production_approved": False,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Zero-PII post-deploy smoke test for ReduceTaxPe.")
    ap.add_argument("base_url", nargs="?", default="http://127.0.0.1:8795")
    args = ap.parse_args(argv)
    rep = run_smoke(args.base_url)
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
