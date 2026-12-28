"""End-to-end automated Selenium Chromium browser QA for AutoCA v4 live server."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402

SHOTS_DIR = Path(os.environ.get("AUTOCA_SHOTS_DIR") or (TESTS_DIR.parent / "data" / "browser_shots"))


def main() -> int:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=1000)
    port = srv.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    checks: list[dict[str, object]] = []

    def _rec(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})
        if not ok:
            raise AssertionError(f"Browser check failed: {name} ({detail})")

    opts = Options()
    opts.binary_location = "/usr/bin/chromium"
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1440,900")
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    dl_tmp = tempfile.TemporaryDirectory(prefix="autoca_bqa_dl_")
    opts.add_experimental_option(
        "prefs",
        {
            "download.default_directory": dl_tmp.name,
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "safebrowsing.enabled": True,
        },
    )

    driver = None
    try:
        driver = webdriver.Chrome(service=Service("/usr/bin/chromedriver"), options=opts)
        wait = WebDriverWait(driver, 8)

        # 1. Initial Studio + Checklist
        driver.get(base_url)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#hero-card .hero-big")))
        _rec("studio_loaded_salaried", "AUTO_SOLVED" in driver.find_element(By.ID, "escalation-card").text)
        _rec("dynamic_checklist_visible", "Form 16" in driver.find_element(By.ID, "checklist-section").text)
        _rec("desktop_no_overflow", not driver.execute_script("return document.documentElement.scrollWidth > document.documentElement.clientWidth;"))

        # 2. Switch period -> TY 2026-27 (ITA 2025)
        Select(driver.find_element(By.ID, "period-select")).select_by_value("TY2026-27")
        wait.until(lambda d: "ITA_2025" in d.find_element(By.ID, "engine-pill").text)
        _rec("multi_act_ty2627_switch", True, driver.find_element(By.ID, "engine-pill").text)
        driver.save_screenshot(str(SHOTS_DIR / "01_studio_ty2627.png"))

        # 2b. Exercise v4 fields (buyback dual-act switch, s.89(1), Form 67, TCS) & dynamic checklist
        cg_acc = driver.find_element(By.ID, "in-cg-bb-proc").find_element(By.XPATH, "./ancestor::details")
        driver.execute_script("arguments[0].open = true;", cg_acc)
        cr_acc = driver.find_element(By.ID, "in-cr-rel89").find_element(By.XPATH, "./ancestor::details")
        driver.execute_script("arguments[0].open = true;", cr_acc)
        for fid, val in (
            ("in-cg-bb-proc", "250000.00"),
            ("in-cg-bb-cost", "100000.00"),
            ("in-cr-rel89", "12000.00"),
            ("in-cr-ftc", "8000.00"),
            ("in-cr-tcs", "5000.00"),
        ):
            el = driver.find_element(By.ID, fid)
            el.clear()
            el.send_keys(val)
        bb_chk = driver.find_element(By.ID, "in-cg-bb-ltcg")
        if not bb_chk.is_selected():
            bb_chk.click()
        driver.find_element(By.ID, "btn-compute").click()
        wait.until(lambda d: "Form 10E" in d.find_element(By.ID, "checklist-section").text)
        chk_txt = driver.find_element(By.ID, "checklist-section").text
        _rec("v4_fields_and_dynamic_checklist", ("Form 10E" in chk_txt and "Form 67" in chk_txt and "27D" in chk_txt), chk_txt[:140])

        # 2c. Prometheus /metrics endpoint returns 200 with zero PII
        mc = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        mc.request("GET", "/metrics")
        mr = mc.getresponse()
        mbody = mr.read().decode("utf-8")
        mc.close()
        _rec("metrics_endpoint_zero_pii", mr.status == 200 and "autoca_requests_total" in mbody and "@" not in mbody)

        # 3. Smart Import tab (FIFO Tradebook -> Auto-Apply to Tax Studio!)
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='import']").click()
        driver.find_element(By.ID, "btn-demo-fifo").click()
        driver.find_element(By.ID, "btn-parse-broker").click()
        wait.until(lambda d: "FIFO_TRADEBOOK" in d.find_element(By.ID, "imp-broker-result").text)
        _rec("smart_import_fifo", "90,000.00" in driver.find_element(By.ID, "imp-broker-result").text)
        driver.save_screenshot(str(SHOTS_DIR / "02_smart_import.png"))

        # 4. Advance Tax & CTC tab
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='planners']").click()
        wait.until(lambda d: "Annual Tax Saved" in d.find_element(By.ID, "ctc-result").text)
        _rec("planners_ctc_and_advtax", True, driver.find_element(By.ID, "ctc-result").text[:90])

        # 5. Auth (Create CA Firm Workspace!) + CA Firm Desk client + Audit Chain Verify!
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='vault']").click()
        driver.find_element(By.ID, "reg-pass").send_keys("StrongFirmPass!99")
        driver.find_element(By.ID, "btn-register").click()
        wait.until(lambda d: "Private tenant vault active" in d.find_element(By.ID, "auth-msg").text)
        _rec("auth_firm_register_cookie", "FIRM_OWNER" in driver.find_element(By.ID, "auth-pill").text)

        driver.find_element(By.CSS_SELECTOR, "button[data-tab='firm']").click()
        # Step 2b set s.89(1) & FTC, so preflight MUST block first until Form 10E & Form 67 are confirmed!
        driver.find_element(By.ID, "btn-run-preflight").click()
        wait.until(lambda d: "FORM_10E_MISSING" in d.find_element(By.ID, "preflight-result").text)
        _rec("v7_eri_preflight_blocks_missing_forms", "FORM_67_MISSING" in driver.find_element(By.ID, "preflight-result").text)
        driver.find_element(By.ID, "pf-10e").click()
        driver.find_element(By.ID, "pf-67").click()
        driver.find_element(By.ID, "btn-run-preflight").click()
        wait.until(lambda d: "MOCK-ERI-" in d.find_element(By.ID, "preflight-result").text)
        _rec("v7_eri_preflight_sandbox", True)
        driver.find_element(By.ID, "btn-load-signoff").click()
        wait.until(lambda d: "DRAFT_UNAPPROVED" in d.find_element(By.ID, "signoff-result").text)
        _rec("v7_ca_signoff_packet_honest", "ca_verified=false" in driver.find_element(By.ID, "signoff-result").text)
        wait.until(EC.visibility_of_element_located((By.ID, "firm-workspace")))
        driver.find_element(By.ID, "cli-name").send_keys("Riya Sharma")
        driver.find_element(By.ID, "btn-add-client").click()
        wait.until(lambda d: "Riya Sharma" in d.find_element(By.ID, "firm-clients-list").text)
        driver.find_element(By.ID, "btn-verify-audit").click()
        wait.until(lambda d: "OK=true" in d.find_element(By.ID, "audit-status").text)
        _rec("ca_firm_client_and_audit_chain", True, "Riya Sharma added + hash chain OK=true")

        # v8: Compliance Calendar, CA Tasks & GST/TDS Suite
        _rec("v8_compliance_calendar_visible", "GSTR-3B" in driver.find_element(By.ID, "compliance-calendar-host").text)
        driver.find_element(By.ID, "tsk-title").send_keys("Verify Form 16 Part B")
        driver.find_element(By.ID, "btn-add-task").click()
        wait.until(lambda d: "Verify Form 16 Part B" in d.find_element(By.ID, "firm-tasks-list").text)
        _rec("v8_ca_task_created", True)

        # v9: Least-privilege STAFF member creation
        driver.find_element(By.ID, "staff-name").send_keys("Neha Article")
        driver.find_element(By.ID, "staff-email").send_keys("neha@example.invalid")
        driver.find_element(By.ID, "staff-pass").send_keys("Test_Staff_Pass!99")
        driver.find_element(By.ID, "btn-add-staff").click()
        wait.until(lambda d: "STAFF account created" in d.find_element(By.ID, "staff-status").text)
        _rec("v9_staff_rbac_invite", True)

        driver.find_element(By.CSS_SELECTOR, "button[data-tab='gst']").click()
        driver.find_element(By.ID, "btn-load-demo-gst").click()
        wait.until(lambda d: "VALID GSTIN" in d.find_element(By.ID, "gstin-result").text)
        wait.until(lambda d: "Rule 88A ITC Utilization Trace" in d.find_element(By.ID, "gst-suite-result").text)
        _rec("v8_gst_mod36_gstr1_2b_3b_rule88a", True)
        driver.find_element(By.ID, "btn-run-tds").click()
        wait.until(lambda d: "194J_PROF" in d.find_element(By.ID, "tds-result").text)
        _rec("v8_tds_fa2025_calc", True)
        driver.save_screenshot(str(SHOTS_DIR / "03_ca_firm_desk.png"))

        # 6. AIS / Auto-Fix Mismatch / Notice Doctor auto-sync / What-If Sim / ITR-U / Hindi Toggle
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='ais']").click()
        driver.find_element(By.ID, "btn-load-demo-ais").click()
        wait.until(lambda d: "UNDER_REPORTED" in d.find_element(By.ID, "ais-result").text)
        _rec("ais_sync_tab", True)
        driver.find_element(By.ID, "btn-autofix-ais").click()
        wait.until(lambda d: "All checked income and TDS lines align" in d.find_element(By.ID, "ais-result").text)
        _rec("v6_ais_autofix_clean", True)

        driver.find_element(By.CSS_SELECTOR, "button[data-tab='optimizer']").click()
        driver.find_element(By.ID, "btn-run-sim").click()
        wait.until(lambda d: "Simulated Tax:" in d.find_element(By.ID, "sim-result").text)
        _rec("v6_tax_saver_whatif_sim", True, driver.find_element(By.ID, "sim-result").text[:90])

        driver.find_element(By.CSS_SELECTOR, "button[data-tab='planners']").click()
        driver.find_element(By.ID, "btn-run-itru").click()
        wait.until(lambda d: "60%" in d.find_element(By.ID, "itru-result").text)
        _rec("v6_itru_140b_60pct", True)

        driver.find_element(By.CSS_SELECTOR, "button[data-tab='notice']").click()
        Select(driver.find_element(By.ID, "not-type")).select_by_value("148")
        # v6 bugfix check: selecting 148 auto-updates action plan box without needing to click Generate first!
        wait.until(lambda d: "MANDATORY_CA" in d.find_element(By.ID, "notice-result").text)
        _rec("notice_doctor_148_autosync", True)

        # v5: Notice Doctor CA Handoff Brief / Draft Reply generation
        driver.find_element(By.ID, "not-din").send_keys("ITBA/TEST/2026/99")
        driver.find_element(By.ID, "btn-draft-reply").click()
        wait.until(EC.visibility_of_element_located((By.ID, "notice-draft-preview")))
        draft_val = driver.find_element(By.ID, "notice-draft-preview").get_attribute("value") or ""
        _rec("v5_notice_ca_brief_draft", "CA_HANDOFF_BRIEF" in draft_val or "strictly refuses" in draft_val, draft_val[:120])

        # v5: Job Switcher (2nd employer) + BFLA s.80 belated guard
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='studio']").click()
        s2_acc = driver.find_element(By.ID, "in-sal2-gross").find_element(By.XPATH, "./ancestor::details")
        driver.execute_script("arguments[0].open = true;", s2_acc)
        bf_acc = driver.find_element(By.ID, "in-bf-stcl").find_element(By.XPATH, "./ancestor::details")
        driver.execute_script("arguments[0].open = true;", bf_acc)
        s2 = driver.find_element(By.ID, "in-sal2-gross")
        s2.clear()
        s2.send_keys("600000.00")
        stcl = driver.find_element(By.ID, "in-bf-stcl")
        stcl.clear()
        stcl.send_keys("50000.00")
        ontime = driver.find_element(By.ID, "in-bf-ontime")
        if ontime.is_selected():
            ontime.click()
        driver.find_element(By.ID, "btn-compute").click()
        wait.until(lambda d: "s.80 BFLA Guard" in d.find_element(By.ID, "compliance-card").text)
        _rec("v5_job_switcher_and_bfla_s80_guard", True)

        # Phase 21: Live Dual-Engine Cross-Check & Escalation Metrics card
        driver.find_element(By.ID, "btn-dual-verify").click()
        wait.until(lambda d: "DUAL_ENGINE_MATCH" in d.find_element(By.ID, "verifier-result").text and "processed (live)" in d.find_element(By.ID, "verifier-metrics-host").text.lower())
        v_txt = driver.find_element(By.ID, "verifier-result").text
        m_txt = driver.find_element(By.ID, "verifier-metrics-host").text
        _rec(
            "p21_live_verifier_card_and_metrics",
            ("DUAL_ENGINE_MATCH_EXTENDED" in v_txt) and ("independent_ca_approved=false" in v_txt) and ("processed (live)" in m_txt.lower()),
            v_txt[:120],
        )

        driver.find_element(By.ID, "lang-btn").click()
        _rec("hindi_toggle", "स्मार्ट इम्पोर्ट" in driver.find_element(By.ID, "tab-lbl-import").text)
        driver.find_element(By.ID, "lang-btn").click()

        # 7. Save Private Return -> Vault shows ITR Draft + A4 links -> Erase Account (DPDP)
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='studio']").click()
        driver.find_element(By.ID, "btn-save").click()
        wait.until(EC.presence_of_element_located((By.LINK_TEXT, "ITR Draft")))
        _rec("vault_private_save_and_itr_draft", True)
        driver.find_element(By.ID, "btn-dpdp-erase").click()
        wait.until(lambda d: "permanently erased" in d.find_element(By.ID, "auth-msg").text)
        _rec("dpdp_account_erasure", True)

        # 8. Mobile 390x844
        driver.set_window_size(390, 844)
        driver.find_element(By.CSS_SELECTOR, "button[data-tab='studio']").click()
        _rec("mobile_390_no_overflow", not driver.execute_script("return document.documentElement.scrollWidth > document.documentElement.clientWidth;"))
        driver.save_screenshot(str(SHOTS_DIR / "04_mobile_v3.png"))

        # 9. Zero console/CSP errors & zero external URLs
        logs = driver.get_log("browser")
        severe = [e for e in logs if e.get("level") == "SEVERE" and "favicon" not in str(e.get("message", ""))]
        _rec("zero_console_csp_errors", len(severe) == 0, str(severe))
        ext = [u for u in driver.execute_script("return performance.getEntriesByType('resource').map(e => e.name);") if not u.startswith(base_url)]
        _rec("zero_external_requests", len(ext) == 0, str(ext))

        print(json.dumps({"ok": True, "checks_passed": len(checks), "shots_dir": str(SHOTS_DIR), "checks": checks}, indent=2))
        return 0
    finally:
        if driver is not None:
            driver.quit()
        dl_tmp.cleanup()
        srv.shutdown()
        srv.server_close()
        srv.registry.close()
        srv.store.close()


if __name__ == "__main__":
    raise SystemExit(main())
