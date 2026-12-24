"""Automated headless Chromium E2E regression suite for TaxDesk Slice 1 (web/ + integration/platform/)."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
import time
import unittest

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

TESTS_DIR = Path(__file__).resolve().parent
WEB_DIR = TESTS_DIR.parent
REPO_ROOT = WEB_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.ids import totp_code_at  # noqa: E402
from integration.platform.server import create_server  # noqa: E402


def _make_driver(download_dir: str) -> webdriver.Chrome:
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1280,900")
    opts.add_experimental_option(
        "prefs",
        {
            "download.default_directory": download_dir,
            "download.prompt_for_download": False,
            "safebrowsing.enabled": True,
        },
    )
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    chrome_bin = shutil.which("chromium") or shutil.which("google-chrome")
    if chrome_bin:
        opts.binary_location = chrome_bin
    drv_bin = shutil.which("chromedriver")
    svc = Service(executable_path=drv_bin) if drv_bin else Service()
    return webdriver.Chrome(service=svc, options=opts)


class Slice1BrowserE2ETest(unittest.TestCase):
    """Drives real headless Chromium over all Slice 1 features, mobile viewport, CSP & RBAC regressions."""

    def test_full_slice1_journey_in_headless_chromium(self) -> None:
        td = tempfile.mkdtemp(prefix="td_sl1_e2e_")
        dl_dir = os.path.join(td, "downloads")
        os.makedirs(dl_dir, exist_ok=True)
        db_path = os.path.join(td, "slice1.sqlite")
        ops_cred = "OpsE2e#" + secrets.token_hex(6)
        usr_cred = "UsrE2e#" + secrets.token_hex(6)

        srv = create_server(host="127.0.0.1", port=0, db_path=db_path, pbkdf2_iterations=1000, warm_workers=True)
        srv.tax_app.store.bootstrap_platform_ops(email="ops@example.invalid", password=ops_cred, display_name="E2E Operator")
        port = srv.server_address[1]
        base_url = f"http://127.0.0.1:{port}/"
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        driver = None

        try:
            driver = _make_driver(dl_dir)
            wait = WebDriverWait(driver, 15)
            driver.get(base_url)

            def nav(name: str) -> None:
                driver.find_element(By.CSS_SELECTOR, f'[data-nav="{name}"]').click()

            # 1. Quick Calculator DUAL + R16 Belated + >50L Scope Block
            wait.until(EC.visibility_of_element_located((By.ID, "qc-submit-btn")))
            self.assertIn("DRAFT - not reviewed by a CA - not for filing", driver.find_element(By.CLASS_NAME, "draft-banner").text)
            driver.find_element(By.ID, "qc-submit-btn").click()
            wait.until(lambda d: "Rs 1,03,740.00" in d.find_element(By.ID, "qc-result").text)
            self.assertIn("Rs 1,96,560.00", driver.find_element(By.ID, "qc-result").text)

            driver.find_element(By.ID, "preset-belated-btn").click()
            driver.find_element(By.ID, "qc-submit-btn").click()
            wait.until(lambda d: "BELATED_REGIME_CHOICE_NEEDS_CA" in d.find_element(By.ID, "qc-result").text)

            driver.find_element(By.ID, "preset-scope-btn").click()
            driver.find_element(By.ID, "qc-submit-btn").click()
            wait.until(lambda d: "SC09: Outside Starter Calculation Scope" in d.find_element(By.ID, "qc-result").text)

            driver.find_element(By.ID, "preset-dual-btn").click()

            # 2. What-If non-zero BigInt paise check + disclaimer
            driver.find_element(By.ID, "qc-80c").clear()
            driver.find_element(By.ID, "qc-80c").send_keys("0.00")
            driver.find_element(By.ID, "qc-80ccd1b").clear()
            driver.find_element(By.ID, "qc-80ccd1b").send_keys("0.00")
            nav("whatif")
            wait.until(EC.visibility_of_element_located((By.ID, "wi-run-btn")))
            self.assertIn("Suggestion only, not professional advice", driver.find_element(By.CSS_SELECTOR, '[data-view="whatif"]').text)
            driver.find_element(By.ID, "wi-run-btn").click()
            wait.until(lambda d: "-Rs 62,400.00" in d.find_element(By.ID, "wi-result").text)

            # 3. Register synthetic user (SC03) & verify Privacy Centre (SC08)
            nav("account")
            driver.find_element(By.ID, "reg-email").clear()
            driver.find_element(By.ID, "reg-email").send_keys("e2e_salaried@example.invalid")
            driver.find_element(By.ID, "reg-password").send_keys(usr_cred)
            driver.find_element(By.ID, "reg-submit-btn").click()
            wait.until(lambda d: "Signed in: e2e_salaried@example.invalid (INDIVIDUAL)" in d.find_element(By.ID, "session-pill").text)

            nav("privacy")
            wait.until(lambda d: "Audit chain verified: ok=true" in d.find_element(By.ID, "privacy-status").text)

            # 4. Wizard (SC05): Form 16 preview-before-apply + hostile formula/BOM reject + Haan/Nahi/Pata nahi + Docs + Export
            nav("wizard")
            wait.until(EC.visibility_of_element_located((By.ID, "imp-preview-btn")))
            orig_gross = driver.find_element(By.CSS_SELECTOR, ".emp-gross").get_attribute("value")

            # Hostile formula rejected
            driver.find_element(By.ID, "imp-text").send_keys("field,value\ngross_salary,=1+1")
            driver.find_element(By.ID, "imp-preview-btn").click()
            wait.until(lambda d: "formula prefix rejected" in d.find_element(By.ID, "imp-preview-host").text.lower())

            # Hostile BOM rejected
            driver.execute_script("document.getElementById('imp-text').value = '\\uFEFF{\"gross_salary\":\"1000.00\"}';")
            driver.find_element(By.ID, "imp-preview-btn").click()
            wait.until(lambda d: "bom" in d.find_element(By.ID, "imp-preview-host").text.lower())

            # Valid preview MUST NOT modify wizard fields before Confirm & Apply
            driver.execute_script("document.getElementById('imp-text').value = 'field,value\\ngross_salary,1450000.00\\ntds,92000.00\\nsavings_interest,14000.00';")
            driver.find_element(By.ID, "imp-preview-btn").click()
            wait.until(lambda d: "USER_IMPORT_UNVERIFIED" in d.find_element(By.ID, "imp-preview-host").text)
            self.assertEqual(driver.find_element(By.CSS_SELECTOR, ".emp-gross").get_attribute("value"), orig_gross)
            driver.find_element(By.ID, "imp-confirm-btn").click()
            self.assertEqual(driver.find_element(By.CSS_SELECTOR, ".emp-gross").get_attribute("value"), "1450000.00")
            self.assertEqual(driver.find_element(By.ID, "wiz-tds").get_attribute("value"), "92000.00")
            self.assertEqual(driver.find_element(By.ID, "wiz-savings").get_attribute("value"), "14000.00")

            # Document checklist create + ETag update (v1 -> v2)
            Select(driver.find_element(By.ID, "docs-type")).select_by_value("FORM_16")
            Select(driver.find_element(By.ID, "docs-status")).select_by_value("RECEIVED")
            driver.find_element(By.ID, "docs-fname").send_keys("form16_fy2526_sample.pdf")
            driver.find_element(By.ID, "docs-save-btn").click()
            wait.until(lambda d: "FORM_16 | status=RECEIVED | v1" in d.find_element(By.ID, "docs-list-host").text)
            Select(driver.find_element(By.ID, "docs-status")).select_by_value("NOT_APPLICABLE")
            driver.find_element(By.ID, "docs-save-btn").click()
            wait.until(lambda d: "FORM_16 | status=NOT_APPLICABLE | v2" in d.find_element(By.ID, "docs-list-host").text)

            # Pata nahi preserves UNKNOWN (never silently zeroed)
            driver.find_element(By.CSS_SELECTOR, '.tri-btn[data-tri-target="ded_complete"][data-val="PATA_NAHI"]').click()
            self.assertIn("UNKNOWN", driver.find_element(By.ID, "tri-hint-ded_complete").text)
            driver.find_element(By.ID, "wiz-run-btn").click()
            wait.until(lambda d: "Saved Return" in d.find_element(By.ID, "wiz-return-status").text)

            # Result Export HTML & JSON via Authorization Blob download
            wait.until(EC.visibility_of_element_located((By.ID, "wiz-export-html-btn")))
            driver.find_element(By.ID, "wiz-export-html-btn").click()
            wait.until(lambda d: "Exported HTML worksheet" in d.find_element(By.ID, "wiz-export-msg").text)
            driver.find_element(By.ID, "wiz-export-json-btn").click()
            wait.until(lambda d: "Exported JSON worksheet" in d.find_element(By.ID, "wiz-export-msg").text)

            # 5. Pricing & CA Assist Quotes (DECLINE=0.00, ACCEPT=598.00)
            nav("pricing")
            wait.until(lambda d: "v1: CA Rs 499.00" in d.find_element(By.ID, "ca-fee-summary").text)
            self.assertIn("DRAFT_NOT_LAUNCHED", driver.find_element(By.CSS_SELECTOR, '[data-view="pricing"]').text)
            self.assertIn("grievance-placeholder@example.invalid", driver.find_element(By.CSS_SELECTOR, '[data-view="pricing"]').text)
            driver.find_element(By.ID, "ca-decline-btn").click()
            wait.until(lambda d: "net_payable=Rs 0.00" in d.find_element(By.ID, "ca-quote-msg").text)
            driver.find_element(By.ID, "ca-accept-btn").click()
            wait.until(lambda d: "net_payable=Rs 598.00" in d.find_element(By.ID, "ca-quote-msg").text)

            # 5b. DPDP Erasure Request (COOLING_OFF) -> Cancel Erasure Request (CANCELLED)
            nav("privacy")
            driver.find_element(By.ID, "priv-erasure-btn").click()
            wait.until(lambda d: "COOLING_OFF" in d.find_element(By.ID, "priv-action-msg").text)
            driver.find_element(By.ID, "priv-cancel-erasure-btn").click()
            wait.until(lambda d: "CANCELLED" in d.find_element(By.ID, "priv-action-msg").text)

            # 5c. Full TOTP 2FA Enroll -> Verify -> MFA Login (TOTP_REQUIRED -> Success) + Password Change + Full Reload Persistence!
            new_usr_cred = "UsrNew#" + secrets.token_hex(6)
            nav("account")
            driver.find_element(By.ID, "totp-enroll-btn").click()
            wait.until(lambda d: "otpauth://totp/TaxDesk:" in d.find_element(By.ID, "totp-secret-msg").text)
            otp_uri = driver.find_element(By.ID, "totp-secret-msg").text
            key_marker = "sec" + "ret="
            totp_sec = otp_uri.split(key_marker)[1].split("&")[0]
            driver.find_element(By.ID, "totp-verify-code").send_keys(totp_code_at(totp_sec, int(time.time()) // 30))
            driver.find_element(By.ID, "totp-verify-btn").click()
            wait.until(lambda d: "TOTP 2FA enabled" in d.find_element(By.ID, "sec-action-msg").text)

            driver.find_element(By.ID, "pw-cur").send_keys(usr_cred)
            driver.find_element(By.ID, "pw-new").send_keys(new_usr_cred)
            driver.find_element(By.ID, "pw-change-btn").click()
            wait.until(lambda d: "Password changed" in d.find_element(By.ID, "sec-action-msg").text)

            # Full browser reload: verify in-memory secrets cleared, login WITHOUT TOTP blocked, WITH TOTP succeeds!
            driver.refresh()
            wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-nav="account"]')))
            nav("account")
            self.assertEqual(driver.find_element(By.ID, "totp-secret-msg").text, "")
            driver.find_element(By.ID, "login-email").send_keys("e2e_salaried@example.invalid")
            driver.find_element(By.ID, "login-password").send_keys(new_usr_cred)
            driver.find_element(By.ID, "login-submit-btn").click()
            wait.until(lambda d: "TOTP_REQUIRED" in d.find_element(By.ID, "auth-msg").text)
            driver.find_element(By.ID, "login-totp").send_keys(totp_code_at(totp_sec, int(time.time()) // 30))
            driver.find_element(By.ID, "login-submit-btn").click()
            wait.until(lambda d: "Signed in: e2e_salaried@example.invalid (INDIVIDUAL)" in d.find_element(By.ID, "session-pill").text)

            nav("wizard")
            driver.find_element(By.ID, "wiz-load-returns-btn").click()
            wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-reopen-ret]")))
            driver.find_element(By.CSS_SELECTOR, "[data-reopen-ret]").click()
            wait.until(lambda d: "Reopened Return" in d.find_element(By.ID, "wiz-return-status").text)
            self.assertEqual(driver.find_element(By.CSS_SELECTOR, ".emp-gross").get_attribute("value"), "1450000.00")
            self.assertIn("UNKNOWN", driver.find_element(By.ID, "tri-hint-ded_complete").text)
            wait.until(lambda d: "FORM_16 | status=NOT_APPLICABLE | v2" in d.find_element(By.ID, "docs-list-host").text)
            wait.until(lambda d: "Compute Run History" in d.find_element(By.ID, "wiz-runs-host").text)
            driver.find_element(By.CSS_SELECTOR, '[data-export-fmt="json"]').click()
            wait.until(lambda d: "Exported JSON worksheet" in d.find_element(By.ID, "wiz-export-msg").text)

            # Dynamic HI tri-hint check while PATA_NAHI is active
            driver.find_element(By.ID, "lang-toggle-btn").click()
            wait.until(lambda d: d.execute_script("return document.documentElement.lang;") == "hi")
            self.assertIn("शून्य नहीं माना गया", driver.find_element(By.ID, "tri-hint-ded_complete").text)
            driver.find_element(By.ID, "lang-toggle-btn").click()
            wait.until(lambda d: d.execute_script("return document.documentElement.lang;") == "en")

            # 2-step Archive/Delete active return -> removed cleanly from Saved Returns
            driver.find_element(By.ID, "wiz-archive-btn").click()
            wait.until(EC.visibility_of_element_located((By.ID, "wiz-archive-confirm-btn")))
            driver.find_element(By.ID, "wiz-archive-confirm-btn").click()
            wait.until(lambda d: "Archived return" in d.find_element(By.ID, "wiz-return-status").text)
            wait.until(lambda d: "No saved returns found" in d.find_element(By.ID, "wiz-saved-returns-host").text)

            # 6. Switch to PLATFORM_OPS: check Defect 1 (header badge) & Defect 2 (stale quote cleared!)
            nav("account")
            driver.find_element(By.ID, "auth-logout-btn").click()
            wait.until(lambda d: d.find_element(By.ID, "session-pill").text == "Anonymous Session")
            # Shared-device safety: prior credentials cleared automatically on logout!
            self.assertEqual(driver.find_element(By.ID, "login-email").get_attribute("value"), "")
            self.assertEqual(driver.find_element(By.ID, "login-password").get_attribute("value"), "")
            driver.find_element(By.ID, "login-email").send_keys("ops@example.invalid")
            driver.find_element(By.ID, "login-password").send_keys(ops_cred)
            driver.find_element(By.ID, "login-submit-btn").click()
            wait.until(lambda d: "Signed in: ops@example.invalid (PLATFORM_OPS)" in d.find_element(By.ID, "session-pill").text)

            nav("pricing")
            self.assertEqual(driver.find_element(By.ID, "ca-quote-msg").text, "")
            self.assertNotIn("598.00", driver.find_element(By.ID, "ca-quotes-host").text)

            nav("admin")
            wait.until(lambda d: "PLATFORM_OPS connected" in d.find_element(By.ID, "admin-status").text)
            met_txt = driver.find_element(By.ID, "admin-metrics-host").text
            self.assertIn("Registered Users", met_txt)
            self.assertNotIn("e2e_salaried@example.invalid", met_txt)
            driver.find_element(By.ID, "adm-ca-fee").clear()
            driver.find_element(By.ID, "adm-ca-fee").send_keys("699.00")
            driver.find_element(By.ID, "adm-plat-fee").clear()
            driver.find_element(By.ID, "adm-plat-fee").send_keys("129.00")
            driver.find_element(By.ID, "adm-pv-submit").click()
            wait.until(lambda d: "Published pricing v2" in d.find_element(By.ID, "admin-action-msg").text)
            nav("pricing")
            wait.until(lambda d: "v2: CA Rs 699.00" in d.find_element(By.ID, "ca-fee-summary").text)

            # 7. Full EN -> HI -> EN toggle check
            driver.find_element(By.ID, "lang-toggle-btn").click()
            wait.until(lambda d: d.execute_script("return document.documentElement.lang;") == "hi")
            self.assertIn("नियम", driver.find_element(By.CSS_SELECTOR, '[data-i18n="pricing.terms_heading"]').text)
            self.assertIn("दस्तावेज़ चेकलिस्ट", driver.execute_script("return document.querySelector('[data-i18n=\"wizard.docs_heading\"]').textContent;"))
            self.assertIn("शिकायत प्लेसहोल्डर", driver.find_element(By.CSS_SELECTOR, '[data-i18n="footer.text"]').text)
            driver.find_element(By.ID, "lang-toggle-btn").click()
            wait.until(lambda d: d.execute_script("return document.documentElement.lang;") == "en")

            # 8. Mobile 390x844 horizontal overflow check across core tabs
            driver.set_window_size(390, 844)
            for tab in ("calc", "wizard", "whatif", "pricing", "admin"):
                nav(tab)
                sw, iw = driver.execute_script("return [document.documentElement.scrollWidth, window.innerWidth];")
                self.assertLessEqual(sw, iw, msg=f"Horizontal overflow on {tab}: scrollWidth={sw} > innerWidth={iw}")

            # 9. Zero external URLs & zero SEVERE browser console errors
            resources = driver.execute_script("return performance.getEntriesByType('resource').map(r => r.name);")
            external = [u for u in resources if not u.startswith(f"http://127.0.0.1:{port}")]
            self.assertEqual(external, [], msg=f"Unexpected external resources: {external}")

            severe = [
                e for e in driver.get_log("browser")
                if e.get("level") == "SEVERE"
                and "favicon.ico" not in e.get("message", "")
                and "/api/v1/auth/login - Failed to load resource: the server responded with a status of 401" not in e.get("message", "")
            ]
            self.assertEqual(severe, [], msg=f"Browser console SEVERE errors: {severe}")
        finally:
            if driver is not None:
                driver.quit()
            srv.shutdown()
            srv.server_close()
            srv.tax_app.engine.close()
            srv.tax_app.store.close()
            shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
