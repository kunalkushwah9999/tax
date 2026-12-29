"""Unit, fail-closed, consent, webhook & owner-only AuthZ tests for external_adapters.py."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.external_adapters import (  # noqa: E402
    create_pg_order,
    handle_pg_webhook,
    integrations_readiness,
    send_smtp_notice,
    send_whatsapp_alert,
    submit_gstr_via_gsp,
    submit_itr_via_cbdt_eri,
    submit_tds_via_traces,
    verify_cloud_kms_uri,
    verify_razorpay_payment_signature,
)
from autoca.backend.server import create_server  # noqa: E402


class TestExternalAdaptersFailClosed(unittest.TestCase):
    def test_empty_env_never_leaks_or_makes_calls(self) -> None:
        rep = integrations_readiness({})
        self.assertEqual(rep["total_adapters"], 7)
        self.assertEqual(rep["credentials_configured"], 0)
        self.assertEqual(rep["credentials_missing"], 7)
        self.assertFalse(rep["production_verified"])
        self.assertTrue(all(v is False for v in rep["claims"].values()))

        self.assertEqual(submit_itr_via_cbdt_eri({"x": 1}, {})["code"], "CREDENTIALS_REQUIRED")
        self.assertEqual(submit_gstr_via_gsp("GSTR1", "29AAAAA0000A1ZY", {})["code"], "CREDENTIALS_REQUIRED")
        self.assertEqual(submit_tds_via_traces("a" * 64, {})["code"], "CREDENTIALS_REQUIRED")
        self.assertEqual(verify_cloud_kms_uri({})["code"], "CREDENTIALS_REQUIRED")

        ph_env = {
            "CBDT_ERI_LICENSE_ID": "REPLACE_WITH_ERI_LICENSE",
            "CBDT_ERI_API_BASE_URL": "https://api.example.invalid/eri",
            "CBDT_ERI_CERT_PATH": "PLACEHOLDER_CERT_PATH",
        }
        ph_rep = integrations_readiness(ph_env)
        self.assertEqual(ph_rep["credentials_configured"], 0)
        cbdt = next(a for a in ph_rep["adapters"] if a["name"] == "CBDT_ERI")
        self.assertFalse(cbdt["configured"])
        self.assertEqual(len(cbdt["missing_env_vars"]), 3)

        # Plaintext HTTP, missing cert, and invalid TAN must fail closed even with LIVE flags on
        self.assertEqual(submit_itr_via_cbdt_eri({"x": 1}, {
            "LIVE_FILING_ENABLED": "true",
            "CBDT_ERI_LICENSE_ID": "ERI123",
            "CBDT_ERI_API_BASE_URL": "http://insecure.unit.test/eri",
            "CBDT_ERI_CERT_PATH": "/nonexistent/cert.pem",
        })["code"], "HTTPS_REQUIRED")
        self.assertEqual(submit_itr_via_cbdt_eri({"x": 1}, {
            "LIVE_FILING_ENABLED": "true",
            "CBDT_ERI_LICENSE_ID": "ERI123",
            "CBDT_ERI_API_BASE_URL": "https://eri.unit.test/v1",
            "CBDT_ERI_CERT_PATH": "/nonexistent/../cert.pem",
        })["code"], "CERT_FILE_MISSING")
        self.assertEqual(submit_gstr_via_gsp("GSTR1", "29AAAAA0000A1ZY", {
            "LIVE_GST_FILING_ENABLED": "true",
            "GSP_PROVIDER": "unitgsp",
            "GSP_CLIENT_ID": "cid",
            "GSP_CLIENT_SECRET": "csec",
            "GSP_BASE_URL": "http://insecure.unit.test/gst",
        })["code"], "HTTPS_REQUIRED")
        self.assertEqual(submit_tds_via_traces("a" * 64, {
            "LIVE_TDS_FILING_ENABLED": "true",
            "TRACES_TAN": "BAD_TAN",
            "TRACES_USER": "tuser",
            "TRACES_API_KEY": "tkey",
        })["code"], "INVALID_TAN_FORMAT")

    def test_whatsapp_consent_smtp_masking_and_kms_uri(self) -> None:
        w_env = {
            "WHATSAPP_ENABLED": "true",
            "WABA_PHONE_NUMBER_ID": "123456",
            "WABA_TOKEN": "synth_tok_only",
            "WABA_TEMPLATE_LANG": "en",
        }
        self.assertEqual(send_whatsapp_alert("0000000000", "due_reminder", consent_granted=False, env=w_env)["code"], "EXPLICIT_CONSENT_REQUIRED")
        captured_wa: dict = {}

        def _fake_wa_opener(req, timeout_s):
            captured_wa["url"] = req.full_url
            captured_wa["auth"] = req.get_header("Authorization")
            captured_wa["body"] = json.loads(req.data.decode("utf-8"))
            captured_wa["timeout"] = timeout_s
            return 200, json.dumps({"messages": [{"id": "wamid.synth1"}]}).encode("utf-8")

        r_wa = send_whatsapp_alert("0000000000", "due_reminder", consent_granted=True, env=w_env, http_opener=_fake_wa_opener)
        self.assertTrue(r_wa["ok"])
        self.assertTrue(r_wa["external_call_made"])
        self.assertEqual(r_wa["to_masked"], "***0000")
        self.assertEqual(r_wa["message_id"], "wamid.synth1")
        self.assertEqual(captured_wa["url"], "https://graph.facebook.com/v21.0/123456/messages")
        self.assertEqual(captured_wa["auth"], "Bearer synth_tok_only")
        self.assertEqual(captured_wa["body"]["template"]["name"], "due_reminder")

        r_sm = send_smtp_notice("alice@example.invalid", "Draft notice", env={})
        self.assertEqual(r_sm["to_masked"], "a***@example.invalid")
        self.assertNotIn("alice@example.invalid", json.dumps(r_sm))
        self.assertEqual(send_smtp_notice("alice@example.invalid", "Line1\r\nBcc: x@example.invalid", env={})["code"], "HEADER_INJECTION_BLOCKED")

        smtp_events: list[str] = []

        class _FakeSMTP:
            def __init__(self, host, port, timeout=10, context=None):
                smtp_events.append(f"init:{host}:{port}:{context is not None}")

            def ehlo(self):
                smtp_events.append("ehlo")

            def starttls(self, context=None):
                smtp_events.append(f"starttls:{context is not None}")

            def login(self, user, pwd):
                smtp_events.append(f"login:{user}")

            def send_message(self, msg):
                smtp_events.append(f"send:{msg['Subject']}")
                self.body = msg.get_content()

            def quit(self):
                smtp_events.append("quit")

        s_env = {
            "SMTP_ENABLED": "true",
            "SMTP_HOST": "smtp.unit-test.test",
            "SMTP_PORT": "587",
            "SMTP_USER": "mailer",
            "SMTP_PASSWORD": "unit-only-value",
            "SMTP_FROM": "noreply@unit-test.test",
        }
        r_sm_ok = send_smtp_notice("bob@example.invalid", "Test Notice", body="Hello", env=s_env, smtp_factory=_FakeSMTP)
        self.assertTrue(r_sm_ok["ok"])
        self.assertEqual(r_sm_ok["tls"], "STARTTLS")
        self.assertEqual(r_sm_ok["to_masked"], "b***@example.invalid")
        self.assertEqual(smtp_events, ["init:smtp.unit-test.test:587:False", "ehlo", "starttls:True", "ehlo", "login:mailer", "send:Test Notice", "quit"])
        self.assertEqual(send_smtp_notice("bob@example.invalid", "Bad port", env={**s_env, "SMTP_PORT": "99999"}, smtp_factory=_FakeSMTP)["code"], "INVALID_SMTP_PORT")

        def _boom_smtp(*args, **kwargs):
            raise OSError("unit-only-value leaked?")

        r_sm_err = send_smtp_notice("bob@example.invalid", "Err Notice", env=s_env, smtp_factory=_boom_smtp)
        self.assertEqual(r_sm_err["code"], "SMTP_SEND_FAILED")
        self.assertNotIn("unit-only-value", json.dumps(r_sm_err))

        k_bad = {"CLOUD_KMS_ENABLED": "true", "KMS_PROVIDER": "OCI_VAULT", "KMS_KEY_URI": "bad-uri"}
        self.assertEqual(verify_cloud_kms_uri(k_bad)["code"], "INVALID_KMS_PROVIDER_OR_URI")
        k_ok = {"CLOUD_KMS_ENABLED": "true", "KMS_PROVIDER": "OCI_VAULT", "KMS_KEY_URI": "ocid1.key.oc1.synth.abc"}
        r_k = verify_cloud_kms_uri(k_ok)
        self.assertEqual(r_k["code"], "KMS_SDK_TRANSPORT_PENDING_CLOUD_AUTH")
        self.assertNotIn("ocid1.key.oc1.synth.abc", json.dumps(r_k))

    def test_pg_webhook_flag_off_and_hmac_check(self) -> None:
        test_hmac_key = "unit-test-only-" + "hmac-val"
        base_env = {
            "PG_PROVIDER": "razorpay",
            "PG_KEY_ID": "synth_key_id",
            "PG_KEY_SECRET": "synth_key_sec",
            "PG_WEBHOOK_SECRET": test_hmac_key,
            "LIVE_PAYMENTS_ENABLED": "false",
        }
        raw = json.dumps({"event_id": "evt_10", "type": "PAYMENT_SUCCEEDED"}).encode("utf-8")
        sig = hmac.new(test_hmac_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        seen: set[str] = set()
        self.assertEqual(handle_pg_webhook(raw, sig, seen, base_env)["code"], "LIVE_FLAG_DISABLED")

        live_env = {**base_env, "LIVE_PAYMENTS_ENABLED": "true"}
        self.assertEqual(handle_pg_webhook(raw, "00" * 32, seen, live_env)["code"], "INVALID_SIGNATURE")
        self.assertEqual(handle_pg_webhook(raw, sig, seen, live_env)["code"], "VERIFIED")
        self.assertEqual(handle_pg_webhook(raw, sig, seen, live_env)["code"], "DUPLICATE_IGNORED")

        # Razorpay checkout signature verification & order creation guards
        good_sig = hmac.new(b"synth_key_sec", b"order_123|pay_456", hashlib.sha256).hexdigest()
        self.assertEqual(verify_razorpay_payment_signature("order_123", "pay_456", good_sig, base_env)["code"], "LIVE_FLAG_DISABLED")
        self.assertTrue(verify_razorpay_payment_signature("order_123", "pay_456", good_sig, live_env)["ok"])
        self.assertEqual(verify_razorpay_payment_signature("order_123", "pay_456", "11" * 32, live_env)["code"], "INVALID_PAYMENT_SIGNATURE")
        self.assertEqual(create_pg_order(True, "rcpt_1", env=live_env)["code"], "INVALID_AMOUNT_PAISE")  # type: ignore[arg-type]
        self.assertEqual(create_pg_order(float("199.5"), "rcpt_1", env=live_env)["code"], "INVALID_AMOUNT_PAISE")  # not money; asserts rejection

        def _fake_pg_opener(req, timeout_s):
            self.assertEqual(req.full_url, "https://api.razorpay.com/v1/orders")
            self.assertTrue(req.get_header("Authorization").startswith("Basic "))
            return 200, json.dumps({"id": "order_synth_1"}).encode("utf-8")

        r_ord = create_pg_order(49900, "rcpt_1", env=live_env, http_opener=_fake_pg_opener)
        self.assertTrue(r_ord["ok"])
        self.assertEqual(r_ord["order_id"], "order_synth_1")
        self.assertEqual(r_ord["amount_paise"], 49900)

    def test_integrations_readiness_endpoint_owner_only(self) -> None:
        srv = create_server(host="127.0.0.1", port=0, db_path=":memory:", pool_size=1, pbkdf2_iterations=500, secure_cookies=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            def _req(method: str, path: str, body: dict | None = None, cookie: str | None = None) -> tuple[int, dict, dict]:
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
                hdrs = {"Content-Type": "application/json", "X-Requested-With": "fetch"}
                if cookie:
                    hdrs["Cookie"] = cookie
                c.request(method, path, body=json.dumps(body).encode("utf-8") if body is not None else None, headers=hdrs)
                r = c.getresponse()
                txt = r.read().decode("utf-8")
                rh = {k.lower(): v for k, v in r.getheaders()}
                c.close()
                return r.status, rh, json.loads(txt)

            self.assertEqual(_req("GET", "/api/v2/integrations/readiness")[0], 401)
            _, hi, _ = _req("POST", "/api/v2/auth/register", {
                "email": "ind_int@example.invalid",
                "password": "SyntheticPassword#123",
                "display_name": "Ind",
                "account_kind": "INDIVIDUAL",
            })
            self.assertEqual(_req("GET", "/api/v2/integrations/readiness", cookie=hi["set-cookie"].split(";", 1)[0])[0], 403)
            _, hf, _ = _req("POST", "/api/v2/auth/register", {
                "email": "own_int@example.invalid",
                "password": "SyntheticPassword#123",
                "display_name": "Firm",
                "account_kind": "FIRM",
            })
            st, _, d = _req("GET", "/api/v2/integrations/readiness", cookie=hf["set-cookie"].split(";", 1)[0])
            self.assertEqual(st, 200)
            self.assertEqual(d["readiness"]["total_adapters"], 7)
            self.assertFalse(d["readiness"]["production_verified"])
        finally:
            srv.shutdown()
            srv.server_close()
            srv.store.close()
            srv.registry.close()


if __name__ == "__main__":
    unittest.main()
