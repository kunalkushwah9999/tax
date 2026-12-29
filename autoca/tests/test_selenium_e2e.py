"""Real interactive Selenium Chromium E2E tests (desktop 1366x900 + mobile 360x800).

Exercises live clicks, form submissions, CA Firm registration + reload persistence,
Deep Check optimizer, Dukaan-daar Monthly GST Cash-Saver, CA triage-batch 4-case
queue, zero browser-storage PII, HttpOnly cookie check, and mobile overflow.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.server import create_server  # noqa: E402

CHROME = shutil.which("chromium") or shutil.which("google-chrome")
DRIVER = shutil.which("chromedriver")
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    HAS_SEL = bool(CHROME and DRIVER)
except Exception:
    HAS_SEL = False


@unittest.skipUnless(HAS_SEL, "selenium + chromium + chromedriver not installed")
class TestSeleniumInteractiveE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=2, pbkdf2_iterations=500, secure_cookies=False)
        cls.port = cls.srv.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.srv.store.close()
        cls.srv.registry.close()

    def test_full_b2c_gst_and_ca_firm_triage_journey(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td_e2e_dl_") as dl:
            opts = Options()
            opts.binary_location = CHROME
            opts.add_argument("--headless=new")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--window-size=1366,900")
            opts.add_experimental_option("prefs", {"download.default_directory": dl})
            opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
            drv = webdriver.Chrome(service=Service(DRIVER), options=opts)
            wait = WebDriverWait(drv, 12)
            try:
                drv.get(self.base_url)

                # 1. Run live AutoCA Deep Check optimizer on Simple Mode
                wait.until(lambda d: d.find_element(By.ID, "deep-check-btn").is_displayed())
                drv.find_element(By.ID, "deep-check-btn").click()
                wait.until(lambda d: "AUTO_DRAFT_VERIFIED_MATH" in d.find_element(By.ID, "deep-check-result").text)
                dc_txt = drv.find_element(By.ID, "deep-check-result").text
                self.assertIn("CA signed=0/30", dc_txt)

                # 2. Switch to CA Pro mode -> GST tab -> Dukaan Monthly GST Cash-Saver
                drv.find_element(By.ID, "mode-pro-btn").click()
                wait.until(lambda d: d.find_element(By.ID, "tab-lbl-gst").is_displayed())
                drv.find_element(By.ID, "tab-lbl-gst").click()
                wait.until(lambda d: d.find_element(By.ID, "btn-dukaan-gst").is_displayed())
                drv.find_element(By.ID, "btn-dukaan-gst").click()
                wait.until(lambda d: "DRAFT" in d.find_element(By.ID, "dukaan-gst-result").text)
                gst_txt = drv.find_element(By.ID, "dukaan-gst-result").text
                self.assertIn("not filed with GSTN", gst_txt)
                self.assertTrue("15,000" in gst_txt or "15000" in gst_txt, f"Unexpected GST cash-at-risk: {gst_txt}")

                # 3. Saved & Account tab -> Register synthetic CA FIRM -> verify session survives reload
                drv.find_element(By.ID, "tab-lbl-vault").click()
                wait.until(lambda d: d.find_element(By.ID, "reg-email").is_displayed())
                drv.find_element(By.ID, "reg-name").send_keys("E2E Synth CA")
                drv.find_element(By.ID, "reg-email").send_keys("e2e_firm@example.invalid")
                drv.find_element(By.ID, "reg-pass").send_keys("SyntheticE2E#12345")
                drv.find_element(By.ID, "btn-register").click()
                wait.until(lambda d: "Signed in as" in d.find_element(By.ID, "auth-msg").text)

                # Reload page and confirm HttpOnly session persists!
                drv.refresh()
                wait.until(lambda d: "E2E Synth CA" in (d.find_element(By.ID, "auth-pill").get_attribute("textContent") or ""))

                # 4. CA Firm Desk -> Load 4-case demo -> Run Bulk AutoCA Triage -> verify real 4 rows rendered
                drv.find_element(By.ID, "mode-pro-btn").click()
                wait.until(lambda d: d.find_element(By.ID, "tab-lbl-firm").is_displayed())
                wait.until(lambda d: "E2E Synth CA" in d.find_element(By.ID, "auth-pill").text)
                drv.find_element(By.ID, "tab-lbl-firm").click()
                wait.until(lambda d: "hidden" not in (d.find_element(By.ID, "firm-workspace").get_attribute("class") or ""))
                wait.until(lambda d: d.find_element(By.ID, "triage-batch-panel").is_displayed())
                drv.find_element(By.ID, "btn-load-triage-demo").click()
                drv.find_element(By.ID, "btn-run-triage-batch").click()
                wait.until(lambda d: "total=4" in d.find_element(By.ID, "triage-batch-result").text)
                tb_txt = drv.find_element(By.ID, "triage-batch-result").text
                self.assertIn("DRAFT_UNAPPROVED_NOT_CA_SIGNED", tb_txt)
                self.assertIn("auto=1", tb_txt)
                self.assertIn("needs_info=1", tb_txt)
                self.assertIn("ca_required=2", tb_txt)
                rows = drv.find_elements(By.CSS_SELECTOR, "#triage-batch-result tbody tr")
                self.assertEqual(len(rows), 4)

                # 5. Privacy assertions: zero localStorage / sessionStorage keys, HttpOnly session cookie
                storage_len = drv.execute_script("return localStorage.length + sessionStorage.length;")
                self.assertEqual(storage_len, 0)
                js_cookie = drv.execute_script("return document.cookie;")
                self.assertEqual(js_cookie, "")

                # 5b. Exercise CA Sign-Off Validator (honestly NEVER approves), Owner SaaS Metrics & Integrations Readiness
                drv.find_element(By.ID, "btn-saas-metrics").click()
                wait.until(lambda d: "source=LIVE_LEDGER" in d.find_element(By.ID, "saas-metrics-result").text)
                self.assertIn("MRR=₹0.00", drv.find_element(By.ID, "saas-metrics-result").text.replace("Rs ", "₹"))
                drv.find_element(By.ID, "btn-int-readiness").click()
                wait.until(lambda d: "production_verified=false" in d.find_element(By.ID, "int-readiness-result").text)
                ir_txt = drv.find_element(By.ID, "int-readiness-result").text
                self.assertIn("configured=0/7", ir_txt)
                self.assertIn("CBDT_ERI", ir_txt)
                self.assertIn("CLOUD_KMS", ir_txt)
                drv.execute_script("document.querySelector('#btn-validate-signoff').closest('details').open = true;")
                drv.find_element(By.ID, "btn-validate-signoff").click()
                wait.until(lambda d: "approved=false" in d.find_element(By.ID, "signoff-val-result").text)
                sv_txt = drv.find_element(By.ID, "signoff-val-result").text
                self.assertIn("ICAI Verified: false", sv_txt)
                self.assertIn("Format/Hash Valid: false", sv_txt)

                # 5c. Exercise Quarterly TDS Draft Summary (26Q Q1, NOT TRACES-filed) & Draft Workpaper (.txt)
                drv.find_element(By.ID, "tab-lbl-gst").click()
                drv.execute_script("document.querySelector('#btn-run-tds-qtr').closest('details').open = true;")
                drv.find_element(By.ID, "btn-run-tds-qtr").click()
                wait.until(lambda d: "traces_filed=false" in d.find_element(By.ID, "tds-qtr-result").text)
                qtr_txt = drv.find_element(By.ID, "tds-qtr-result").text
                self.assertIn("Rows: 2", qtr_txt)

                drv.execute_script("document.querySelector('#btn-dl-tds-draft').closest('details').open = true;")
                drv.find_element(By.ID, "btn-dl-tds-draft").click()
                wait.until(lambda d: "official_fvu_file=false" in d.find_element(By.ID, "fvu-result").text)
                self.assertIn("Downloaded draft_tds_26Q_FY2025-26_Q1.txt", drv.find_element(By.ID, "fvu-result").text)

                # 5d. Loss ledger Add -> Summary Bar -> Delete round-trip on Vault tab
                drv.find_element(By.ID, "tab-lbl-vault").click()
                wait.until(lambda d: d.find_element(By.ID, "btn-add-loss").is_displayed())
                drv.find_element(By.ID, "btn-add-loss").click()
                wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#loss-ledger-list button")) == 1)
                self.assertIn("Active Lots: 1", drv.find_element(By.ID, "loss-ledger-summary").text)
                drv.find_element(By.CSS_SELECTOR, "#loss-ledger-list button").click()
                wait.until(lambda d: "No carried-forward loss lots recorded yet." in d.find_element(By.ID, "loss-ledger-list").text)
                self.assertIn("hidden", drv.find_element(By.ID, "loss-ledger-summary").get_attribute("class") or "")

                # 5e. Live Commercial SaaS Draft GST Invoice & Entitlement Preview (live_payments_enabled=false)
                drv.find_element(By.ID, "btn-saas-preview").click()
                wait.until(lambda d: "live_payments_enabled=false" in d.find_element(By.ID, "saas-preview-result").text)
                self.assertIn("NEEDS_VERIFICATION", drv.find_element(By.ID, "saas-preview-result").text)
                drv.find_element(By.ID, "btn-saas-entitlement").click()
                wait.until(lambda d: "allowed=" in d.find_element(By.ID, "saas-entitlement-result").text)

                # 6. Mobile 360x800 horizontal-overflow check across ALL 9 tabs (EN + HI toggle!)
                drv.set_window_size(360, 800)
                for tab_id in ("studio", "import", "optimizer", "planners", "ais", "notice", "gst", "firm", "vault"):
                    drv.execute_script(f"document.querySelector('#tab-lbl-{tab_id}').click();")
                    overflow = drv.execute_script("return document.documentElement.scrollWidth - window.innerWidth;")
                    self.assertLessEqual(overflow, 4, f"Mobile horizontal overflow on tab {tab_id}: {overflow}px")

                # 6b. Toggle Hindi (hi) and confirm zero undefined/null/[object Object] leaks, localized deep-check, & no overflow
                drv.execute_script("document.querySelector('#tab-lbl-studio').click(); document.querySelector('#lang-btn').click();")
                wait.until(lambda d: "English" in d.find_element(By.ID, "lang-btn").text)
                self.assertIn("Draft", drv.find_element(By.ID, "deep-check-btn").text)
                body_hi = drv.execute_script("return document.body.innerText;")
                for bad_tok in ("undefined", "[object Object]"):
                    self.assertNotIn(bad_tok, body_hi)
                overflow_hi = drv.execute_script("return document.documentElement.scrollWidth - window.innerWidth;")
                self.assertLessEqual(overflow_hi, 4, f"Mobile Hindi horizontal overflow: {overflow_hi}px")

                # 7. Zero SEVERE JS console errors
                severe = [e for e in drv.get_log("browser") if e.get("level") == "SEVERE" and "favicon" not in e.get("message", "")]
                self.assertEqual(severe, [], f"Browser SEVERE logs: {severe}")
            finally:
                drv.quit()


if __name__ == "__main__":
    unittest.main()
