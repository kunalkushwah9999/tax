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
    handle_pg_webhook,
    integrations_readiness,
    send_smtp_notice,
    send_whatsapp_alert,
    submit_gstr_via_gsp,
    submit_itr_via_cbdt_eri,
    submit_tds_via_traces,
    verify_cloud_kms_uri,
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

    def test_whatsapp_consent_smtp_masking_and_kms_uri(self) -> None:
        w_env = {
            "WHATSAPP_ENABLED": "true",
            "WABA_PHONE_NUMBER_ID": "123456",
            "WABA_TOKEN": "synth_tok_only",
            "WABA_TEMPLATE_LANG": "en",
        }
        self.assertEqual(send_whatsapp_alert("0000000000", "due_reminder", consent_granted=False, env=w_env)["code"], "EXPLICIT_CONSENT_REQUIRED")
        r_wa = send_whatsapp_alert("0000000000", "due_reminder", consent_granted=True, env=w_env)
        self.assertFalse(r_wa["external_call_made"])
        self.assertEqual(r_wa["to_masked"], "***0000")

        r_sm = send_smtp_notice("alice@example.invalid", "Draft notice", env={})
        self.assertEqual(r_sm["to_masked"], "a***@example.invalid")
        self.assertNotIn("alice@example.invalid", json.dumps(r_sm))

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
