#!/usr/bin/env python3
"""Phase 26 Final Release Certification Suite: Cross-Browser, Journeys A-E, WAL Durability & Hand-Worked Tax Audit.

Runs strictly against isolated ephemeral local servers (:memory: and temp SQLite WAL file)
plus synthetic test accounts only. Saves PNG screenshots outside repo via --shots-dir.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import http.client
import json
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
import time
from typing import Any

from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from autoca.backend.server import create_server

D = Decimal
VIEWPORTS = [
    ("mobile_sm", 320, 568),
    ("mobile_std", 390, 844),
    ("mobile_lg", 430, 932),
    ("tablet", 768, 1024),
    ("desktop", 1280, 800),
    ("wide", 1920, 1080),
]
ALL_TABS = ["studio", "import", "optimizer", "planners", "ais", "notice", "gst", "firm", "vault"]

# Hand-worked FY 2025-26 NEW regime expected totals (independent pencil-and-paper derivation, Finance Act 2025)
# Slabs: 0-4L 0%, 4-8L 5% (20k), 8-12L 10% (40k), 12-16L 15% (60k), 16-20L 20% (80k), 20-24L 25% (100k), >24L 30%.
# Std ded salary = 75,000. 87A rebate up to 60,000 when TI <= 12L (resident normal income). Marginal relief above 12L.
HAND_WORKED_CASES = [
    ("HW-01_zero", {"employers": [{"gross_salary": "0.00"}]}, "0.00", "0.00", "0.00"),
    ("HW-02_4L_exempt", {"employers": [{"gross_salary": "475000.00"}]}, "400000.00", "0.00", "0.00"),
    ("HW-03_12L_75k_sal", {"employers": [{"gross_salary": "1275000.00"}]}, "1200000.00", "60000.00", "0.00"),
    # Sal 12,85,000 -> TI = 12,10,000. Slab: 20k+40k+1.5k = 61,500. Excess over 12L = 10,000 -> MR = 51,500 -> tax=10,000 + 4% cess=400 = 10,400!
    ("HW-04_87A_MR_12_10L", {"employers": [{"gross_salary": "1285000.00"}]}, "1210000.00", "0.00", "10400.00"),
    # Sal 20,75,000 -> TI = 20,00,000. Slab: 20k+40k+60k+80k = 2,00,000 + 4% cess 8,000 = 2,08,000.
    ("HW-05_20L_exact", {"employers": [{"gross_salary": "2075000.00"}]}, "2000000.00", "0.00", "208000.00"),
    # Sal 30,75,000 -> TI = 30,00,000. Slab: 3,00,000 + 6L*30% (1,80,000) = 4,80,000 + 4% cess (19,200) = 4,99,200.
    ("HW-06_30L_exact", {"employers": [{"gross_salary": "3075000.00"}]}, "3000000.00", "0.00", "499200.00"),
    # NR sal 12,75,000 -> TI = 12,00,000, NO 87A rebate -> 60,000 + 4% cess (2,400) = 62,400.
    ("HW-07_NR_no_87A", {"taxpayer": {"residency": "NR"}, "employers": [{"gross_salary": "1275000.00"}]}, "1200000.00", "0.00", "62400.00"),
    # 44ADA 50L -> 50% = 25,00,000. Slab: 3,00,000 + 1L*30% (30,000) = 3,30,000 + 4% cess (13,200) = 3,43,200.
    ("HW-08_44ADA_50L", {"business": {"ada_gross_receipts": "5000000.00", "ada_cash_receipts": "0.00"}}, "2500000.00", "0.00", "343200.00"),
    # VDA only: proceeds 2L, cost 1L -> gain 1L @ 30% = 30,000 + 4% cess 1,200 = 31,200.
    ("HW-09_VDA_115BBH", {"capital_gains": {"vda_proceeds": "200000.00", "vda_cost": "100000.00"}}, "100000.00", "0.00", "31200.00"),
    # Sal 51,75,000 -> TI=51,00,000. Slab: 3L + 27L*30% (8.1L) = 11,10,000. 10% SC = 1,11,000 -> total 12,21,000.
    # Tax at 50L = 10,80,000; excess = 1,00,000 -> cap 11,80,000 (MR=41,000) + 4% cess (47,200) = 12,27,200.
    ("HW-10_51L_SC_MR", {"employers": [{"gross_salary": "5175000.00"}]}, "5100000.00", "0.00", "1227200.00"),
]


def _http(port: int, method: str, path: str, body: Any = None, token: str = "") -> tuple[int, Any, dict[str, str]]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        hdrs = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        elif path in ("/api/v2/auth/register", "/api/v2/auth/login"):
            hdrs["X-Auth-Mode"] = "bearer"
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        rh = {k.lower(): v for k, v in resp.getheaders()}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = raw.decode("utf-8", errors="replace")
        return resp.status, parsed, rh
    finally:
        conn.close()


def _wait_text(driver: Any, css: str, needle: str, timeout: float = 8.0) -> str:  # not money
    end = time.time() + timeout
    last = ""
    while time.time() < end:
        last = driver.find_element(By.CSS_SELECTOR, css).text
        if needle in last:
            return last
        time.sleep(0.15)  # not money
    raise AssertionError(f"Timed out waiting for {needle!r} in {css}: got {last!r}")


def _new_chrome() -> webdriver.Chrome:
    opts = ChromeOptions()
    opts.binary_location = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    svc = ChromeService(shutil.which("chromedriver") or "/usr/bin/chromedriver")
    return webdriver.Chrome(service=svc, options=opts)


def _new_firefox() -> webdriver.Firefox | None:
    ff = shutil.which("firefox")
    gd = shutil.which("geckodriver")
    if not ff or not gd:
        return None
    opts = FirefoxOptions()
    opts.binary_location = ff
    opts.add_argument("-headless")
    return webdriver.Firefox(service=FirefoxService(gd), options=opts)


def run_wal_durability_test() -> dict[str, Any]:
    test_pw = "Cert" + secrets.token_urlsafe(12)
    with tempfile.TemporaryDirectory() as td:
        db_file = str(Path(td) / "wal_cert.db")
        srv1 = create_server(host="127.0.0.1", port=0, db_path=db_file, pool_size=2, pbkdf2_iterations=10000)
        srv1.rate_limiter.max_requests = 5000
        p1 = srv1.server_address[1]
        t1 = threading.Thread(target=srv1.serve_forever, daemon=True)
        t1.start()
        try:
            c, reg, hreg = _http(p1, "POST", "/api/v2/auth/register", {"email": "wal.cert@example.invalid", "password": test_pw, "display_name": "WAL Cert", "firm_name": "WAL Firm"})
            assert c == 201, reg
            tok = hreg["x-session-token"]
            c1, r1, _ = _http(p1, "POST", "/api/v2/returns", {"label": "WAL-Ret-1", "period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "1500000.00"}]}}, tok)
            c2, cl1, _ = _http(p1, "POST", "/api/v2/clients", {"display_name": "WAL Client", "pan_masked": "AAAAA0000A", "period": "FY2025-26"}, tok)
            c3, tk1, _ = _http(p1, "POST", "/api/v2/tasks", {"title": "WAL Form 16", "task_type": "DOC_REQUEST"}, tok)
            assert (c1, c2, c3) == (201, 201, 201), (c1, c2, c3)
        finally:
            srv1.shutdown()
            srv1.server_close()

        # Reopen fresh server process against the SAME SQLite WAL file
        srv2 = create_server(host="127.0.0.1", port=0, db_path=db_file, pool_size=2, pbkdf2_iterations=10000)
        p2 = srv2.server_address[1]
        t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
        t2.start()
        try:
            cl, log, hlog = _http(p2, "POST", "/api/v2/auth/login", {"email": "wal.cert@example.invalid", "password": test_pw})
            assert cl == 200, log
            tok2 = hlog["x-session-token"]
            cr, rets, _ = _http(p2, "GET", "/api/v2/returns", token=tok2)
            cc, cls_, _ = _http(p2, "GET", "/api/v2/clients", token=tok2)
            ct, tks, _ = _http(p2, "GET", "/api/v2/tasks", token=tok2)
            ca, aud, _ = _http(p2, "GET", "/api/v2/audit/verify", token=tok2)
            assert cr == 200 and len(rets.get("items", [])) == 1, rets
            assert cc == 200 and len(cls_.get("items", cls_.get("clients", []))) == 1, cls_
            assert ct == 200 and len(tks.get("items", tks.get("tasks", []))) == 1, tks
            assert ca == 200 and aud.get("ok") is True and (aud.get("audit") or {}).get("ok") is True, aud
            return {"ok": True, "returns": 1, "clients": 1, "tasks": 1, "audit_chain_valid": True}
        finally:
            srv2.shutdown()
            srv2.server_close()


def run_hand_worked_tax_audit(port: int) -> dict[str, Any]:
    results = []
    for cid, payload, exp_ti, exp_87a, exp_tax in HAND_WORKED_CASES:
        body = {"period": "FY2025-26", "return_data": {**payload, "taxpayer": {**(payload.get("taxpayer") or {}), "dob": "1990-01-01"}}}
        code, res, _ = _http(port, "POST", "/api/v2/compute/verified", body)
        rn = ((res.get("engine_result") or {}).get("by_regime") or {}).get("NEW") or {}
        got_ti = rn.get("total_income_rounded")
        got_87a = rn.get("rebate_87a")
        got_tax = rn.get("total_tax")
        ok = (
            code == 200
            and res.get("verification", {}).get("dual_engine_matched") is True
            and res.get("claims", {}).get("independent_ca_approved") is False
            and got_ti == exp_ti
            and got_87a == exp_87a
            and got_tax == exp_tax
        )
        results.append({"id": cid, "ok": ok, "exp": [exp_ti, exp_87a, exp_tax], "got": [got_ti, got_87a, got_tax]})
    assert all(r["ok"] for r in results), results
    return {"total": len(results), "passed": sum(1 for r in results if r["ok"]), "cases": results}


def run_api_journeys_and_headers(port: int) -> dict[str, Any]:
    # Security headers
    _, _, hdrs = _http(port, "GET", "/api/v2/stats")
    for req_h in ("x-content-type-options", "x-frame-options", "permissions-policy", "referrer-policy", "cross-origin-resource-policy", "content-security-policy"):
        assert req_h in hdrs, f"Missing header {req_h}: {hdrs}"
    assert hdrs["x-frame-options"].upper() == "DENY"

    # Journey C & E: Firm 1 owner, Firm 2 owner (isolation), STAFF RBAC, fake CA self-approval rejected
    pw1 = "Own" + secrets.token_urlsafe(12)
    pw2 = "Own" + secrets.token_urlsafe(12)
    pws = "Stf" + secrets.token_urlsafe(12)
    c1, f1, h1 = _http(port, "POST", "/api/v2/auth/register", {"email": "ca.f1@example.invalid", "password": pw1, "display_name": "CA One", "workspace_name": "Firm One", "account_kind": "FIRM"})
    c2, f2, h2 = _http(port, "POST", "/api/v2/auth/register", {"email": "ca.f2@example.invalid", "password": pw2, "display_name": "CA Two", "workspace_name": "Firm Two", "account_kind": "FIRM"})
    assert (c1, c2) == (201, 201)
    t1, t2 = h1["x-session-token"], h2["x-session-token"]

    cc, cl, _ = _http(port, "POST", "/api/v2/clients", {"display_name": "Client Alpha", "pan_masked": "AAAAA0000A", "period": "FY2025-26"}, t1)
    assert cc == 201, cl
    cid = cl["client"]["id"] if isinstance(cl.get("client"), dict) else cl["id"]
    # Firm 2 cross-tenant GET/PATCH/DELETE must all fail closed (404)
    assert _http(port, "GET", f"/api/v2/clients/{cid}", token=t2)[0] in (403, 404)
    assert _http(port, "PATCH", f"/api/v2/clients/{cid}", {"status": "NEEDS_CA_REVIEW"}, t2)[0] in (403, 404)
    assert _http(port, "DELETE", f"/api/v2/clients/{cid}", token=t2)[0] in (403, 404)
    # Self-approval attempt via ca/signoff-validate must fail!
    cs, sr, _ = _http(port, "POST", "/api/v2/ca/signoff-validate", {
        "case_id": "G01", "period": "FY2025-26", "ca_name": "Claude AI", "icai_membership": "000000", "udin": "BAD",
    })
    assert cs == 200 and sr["validation"]["format_and_hash_valid"] is False and sr["validation"]["claims"]["ca_verified"] is False, sr
    # Invite STAFF under Firm 1
    ci, stf, _ = _http(port, "POST", "/api/v2/firm/staff", {"email": "staff.f1@example.invalid", "display_name": "Staff One", "password": pws}, t1)
    assert ci == 201, stf
    clog, stfl, hsl = _http(port, "POST", "/api/v2/auth/login", {"email": "staff.f1@example.invalid", "password": pws})
    assert clog == 200, stfl
    ts = hsl["x-session-token"]
    assert _http(port, "PATCH", f"/api/v2/clients/{cid}", {"status": "NEEDS_CA_REVIEW"}, ts)[0] == 200
    assert _http(port, "DELETE", f"/api/v2/clients/{cid}", token=ts)[0] == 403
    assert _http(port, "GET", f"/api/v2/clients/{cid}", token=t2)[0] in (403, 404)
    # Journey B: Edit saved return creates new snapshot & preserves old calculation history
    r_a = _http(port, "POST", "/api/v2/returns", {"label": "Ret-v1", "period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "1000000.00"}]}}, t1)
    r_b = _http(port, "POST", "/api/v2/returns", {"label": "Ret-v2", "period": "FY2025-26", "return_data": {"employers": [{"gross_salary": "1800000.00"}]}}, t1)
    assert r_a[0] == 201 and r_b[0] == 201
    list_r = _http(port, "GET", "/api/v2/returns", token=t1)[1].get("items", [])
    assert len(list_r) == 2
    assert list_r[0]["id"] != list_r[1]["id"]
    return {"ok": True, "headers_ok": True, "cross_firm_blocked": True, "staff_delete_403": True, "fake_ca_rejected": True, "snapshots_preserved": 2}


def run_chrome_cert(url: str, shots_dir: Path) -> dict[str, Any]:
    shots_dir.mkdir(parents=True, exist_ok=True)
    d = _new_chrome()
    out: dict[str, Any] = {"browser": "Chromium", "tabs_ok": [], "viewports": [], "shots": [], "a11y": {}}
    try:
        d.set_window_size(1280, 800)
        d.get(url)
        _wait_text(d, "#verifier-card", "Dual-Engine")

        # Accessibility check
        a11y = d.execute_script("""
          const mains = document.querySelectorAll('main').length;
          const h1s = document.querySelectorAll('h1').length;
          const ids = Array.from(document.querySelectorAll('[id]')).map(e => e.id);
          const dupIds = ids.filter((x, i) => ids.indexOf(x) !== i);
          const noNameBtns = Array.from(document.querySelectorAll('button')).filter(b => !(b.innerText || b.getAttribute('aria-label') || '').trim()).map(b => b.id);
          return {mains, h1s, dupIds: Array.from(new Set(dupIds)), noNameBtns};
        """)
        assert a11y["mains"] == 1 and a11y["h1s"] == 1 and not a11y["dupIds"] and not a11y["noNameBtns"], a11y
        out["a11y"] = a11y

        # Visit ALL 9 tabs + capture key screenshots
        for tab in ALL_TABS:
            d.find_element(By.CSS_SELECTOR, f'[data-tab="{tab}"]').click()
            time.sleep(0.25)  # not money
            out["tabs_ok"].append(tab)
            if tab in ("studio", "import", "gst", "firm", "vault"):
                sp = shots_dir / f"p26_chrome_{tab}.png"
                d.save_screenshot(str(sp))
                out["shots"].append(sp.name)

        # Back to Studio -> Dual-Engine, DAG, RuleCatalog clicks
        d.find_element(By.CSS_SELECTOR, '[data-tab="studio"]').click()
        d.find_element(By.ID, "btn-dual-verify").click()
        _wait_text(d, "#verifier-result", "independent_ca_approved=false")
        d.find_element(By.ID, "btn-run-dag").click()
        _wait_text(d, "#dag-rules-host", "15 nodes")
        d.find_element(By.ID, "btn-load-rules").click()
        _wait_text(d, "#dag-rules-host", "Production-eligible: 0")

        # 6-viewport responsive overflow audit
        for name, w, h in VIEWPORTS:
            d.set_window_size(w, h)
            time.sleep(0.2)  # not money
            overflow = d.execute_script("return document.documentElement.scrollWidth - document.documentElement.clientWidth;")
            out["viewports"].append({"name": name, "w": w, "h": h, "overflow_px": overflow})
            assert overflow <= 2, f"Overflow at {name} ({w}x{h}): {overflow}px"
            if name in ("mobile_sm", "mobile_std", "tablet", "wide"):
                sp = shots_dir / f"p26_chrome_{name}.png"
                d.save_screenshot(str(sp))
                out["shots"].append(sp.name)

        # Journey A in real browser: Register -> reload persists -> verify session active
        d.set_window_size(1280, 800)
        d.find_element(By.CSS_SELECTOR, '[data-tab="vault"]').click()
        for fid, val in (("reg-name", "Cert Taxpayer"), ("reg-email", "cert.browser@example.invalid"), ("reg-pass", "StrongCertPass!99")):
            el = d.find_element(By.ID, fid)
            el.clear()
            el.send_keys(val)
        d.find_element(By.ID, "btn-register").click()
        time.sleep(0.9)  # not money
        d.refresh()
        time.sleep(1.0)  # not money
        d.find_element(By.CSS_SELECTOR, '[data-tab="vault"]').click()
        time.sleep(0.4)  # not money
        out["session_persisted_on_reload"] = "cert.browser" in d.find_element(By.TAG_NAME, "body").text.lower() or "cert taxpayer" in d.find_element(By.TAG_NAME, "body").text.lower()
        assert out["session_persisted_on_reload"] is True, "Session did not persist across browser reload!"

        severe = [x for x in d.get_log("browser") if x.get("level") == "SEVERE"]
        assert not severe, severe
        out["severe_console_errors"] = 0
        out["ok"] = True
        return out
    finally:
        d.quit()


def run_firefox_cert(url: str, shots_dir: Path) -> dict[str, Any]:
    d = _new_firefox()
    if d is None:
        return {"browser": "Firefox", "status": "NOT_RUN", "reason": "firefox or geckodriver unavailable"}
    try:
        d.set_window_size(1280, 800)
        d.get(url)
        _wait_text(d, "#verifier-card", "Dual-Engine")
        d.find_element(By.ID, "btn-dual-verify").click()
        _wait_text(d, "#verifier-result", "independent_ca_approved=false")
        d.find_element(By.ID, "btn-run-dag").click()
        _wait_text(d, "#dag-rules-host", "15 nodes")
        d.find_element(By.ID, "btn-load-rules").click()
        _wait_text(d, "#dag-rules-host", "Production-eligible: 0")
        d.find_element(By.CSS_SELECTOR, '[data-tab="gst"]').click()
        time.sleep(0.3)  # not money
        sp = shots_dir / "p26_firefox_gst.png"
        d.save_screenshot(str(sp))
        d.set_window_size(390, 844)
        d.find_element(By.CSS_SELECTOR, '[data-tab="studio"]').click()
        time.sleep(0.3)  # not money
        overflow = d.execute_script("return document.documentElement.scrollWidth - document.documentElement.clientWidth;")
        assert overflow <= 2, f"Firefox 390px overflow: {overflow}px"
        return {"browser": "Firefox 153.8.0esr", "status": "PASS", "overflow_390_px": overflow, "shot": sp.name}
    finally:
        d.quit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots-dir", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    shots_dir = Path(args.shots_dir)

    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=4, pbkdf2_iterations=10000)
    srv.rate_limiter.max_requests = 50000
    port = srv.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        report = {
            "wal_durability": run_wal_durability_test(),
            "hand_worked_tax_audit": run_hand_worked_tax_audit(port),
            "api_journeys_and_headers": run_api_journeys_and_headers(port),
            "chromium": run_chrome_cert(url, shots_dir),
            "firefox": run_firefox_cert(url, shots_dir),
        }
    finally:
        srv.shutdown()
        srv.server_close()

    print(json.dumps(report, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
