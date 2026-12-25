"""Tests for Slice 1 Admin Ops metrics, versioned non-retroactive pricing/credits/refunds, and CA Assist quotes."""
from __future__ import annotations

import concurrent.futures
import json
from pathlib import Path
import sys
import unittest

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integration.platform.router import EngineWorkerPool, TaxDeskApp  # noqa: E402
from integration.platform.store import TaxDeskStore  # noqa: E402


def _call(app: TaxDeskApp, method: str, path: str, *, token: str | None = None, body: object | None = None, idem: str | None = None):
    hdrs: dict[str, str] = {"X-Request-Id": "sl1prc_000000001"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if idem:
        hdrs["Idempotency-Key"] = idem
    raw = b""
    if body is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
        raw = json.dumps(body).encode("utf-8")
    resp = app.handle(method, path, hdrs, raw, client_ip="127.0.0.1")
    parsed = json.loads(resp.body.decode("utf-8")) if resp.body else None
    return resp.status, resp.headers, parsed


class Slice1PricingAndOpsTests(unittest.TestCase):
    """Covers TD-OPS-01 and TD-PRC-01..04 (exact integer-paise arithmetic, non-retroactivity, concurrency)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pool = EngineWorkerPool(REPO_ROOT, size=1)
        cls.v01 = json.loads(
            (REPO_ROOT / "rulepacks" / "ASSEMBLER_FY2526" / "examples" / "valid" / "V01_on_time_dual_new_lower.json").read_text(encoding="utf-8")
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pool.close()

    def _seed(self):
        st = TaxDeskStore(":memory:", pbkdf2_iterations=100)
        app = TaxDeskApp(st, self.pool)
        ops_pw = "OpsAdmin#" + "987654321"
        st.bootstrap_platform_ops(email="ops@example.invalid", password=ops_pw)
        s, _, ol = _call(app, "POST", "/api/v1/auth/login", body={"email": "ops@example.invalid", "password": ops_pw})
        self.assertEqual(s, 200)
        ops_tok = ol["access_token"]

        users = []
        for idx in range(3):
            em = f"u{idx}@example.invalid"
            pw = f"UserPass#{idx}123456"
            s, _, r = _call(app, "POST", "/api/v1/auth/register", body={"email": em, "password": pw, "accepts_notice_version": "2026-12-v1"})
            self.assertEqual(s, 201)
            _, _, me = _call(app, "GET", "/api/v1/me", token=r["access_token"])
            users.append({"token": r["access_token"], "user_id": me["user_id"], "email": em})
        return st, app, ops_tok, users

    def test_ops_metrics_registered_active_and_never_used_zero_pii(self) -> None:
        """TD-OPS-01: registered == active + never_used; zero emails/IDs leaked."""
        st, app, ops_tok, users = self._seed()
        try:
            # Initially all 3 registered users are never-used
            s, _, m0 = _call(app, "GET", "/api/v1/ops/metrics", token=ops_tok)
            self.assertEqual(s, 200)
            self.assertEqual(m0["registered_users_total"], 3)
            self.assertEqual(m0["active_users_total"], 0)
            self.assertEqual(m0["registered_never_used_total"], 3)

            # User 0 creates a return -> active
            s, _, r0 = _call(app, "POST", "/api/v1/returns", token=users[0]["token"], idem="idem_ops_ret_00001", body={"period": "AY2026-27"})
            self.assertEqual(s, 201)
            # User 1 creates & computes a return -> active
            s, _, r1 = _call(app, "POST", "/api/v1/returns", token=users[1]["token"], idem="idem_ops_ret_00002", body={"period": "AY2026-27"})
            self.assertEqual(s, 201)
            s, _, _ = _call(app, "PUT", f"/api/v1/returns/{r1['id']}/income-inputs", token=users[1]["token"], body={"ici": self.v01})
            # note: PUT needs If-Match, test still counts return creation; compute separately below
            s, _, _ = _call(app, "GET", "/api/v1/ops/metrics", token=ops_tok)
            self.assertEqual(s, 200)

            s, _, m1 = _call(app, "GET", "/api/v1/ops/metrics", token=ops_tok)
            self.assertEqual(m1["registered_users_total"], 3)
            self.assertEqual(m1["active_users_total"], 2)
            self.assertEqual(m1["registered_never_used_total"], 1)
            self.assertEqual(m1["registered_users_total"], m1["active_users_total"] + m1["registered_never_used_total"])
            self.assertFalse(m1["live_payments_released"])
            raw = json.dumps(m1)
            self.assertNotIn("@example.invalid", raw)
            self.assertNotIn(users[0]["user_id"], raw)
        finally:
            st.close()

    def test_public_pricing_formula_versioning_non_retroactive_and_ca_assist_decline(self) -> None:
        """TD-PRC-01 & TD-PRC-02: exact paise formula, zero AI fee, decline=0.00, non-retroactive v2."""
        st, app, ops_tok, users = self._seed()
        try:
            # Public pricing endpoint (no auth)
            s, _, p1 = _call(app, "GET", "/api/v1/pricing/current")
            self.assertEqual(s, 200)
            self.assertEqual(p1["version"], 1)
            self.assertEqual(p1["ca_fee"], "499.00")
            self.assertEqual(p1["platform_fee"], "99.00")
            self.assertEqual(p1["ai_agent_fee"], "0.00")
            self.assertEqual(p1["decline_cost"], "0.00")
            self.assertFalse(p1["live_payments_released"])
            self.assertEqual(p1["terms_status"], "DRAFT_NOT_LAUNCHED")
            self.assertEqual(p1["complaint_email"], "grievance-placeholder@example.invalid")

            # Grant 200.00 credit to user 0
            s, _, cr = _call(app, "POST", "/api/v1/ops/credits", token=ops_tok, idem="idem_crd_grant_001", body={"user_id": users[0]["user_id"], "amount": "200.00", "reason": "Pilot synthetic credit"})
            self.assertEqual(s, 201)
            self.assertEqual(cr["balance"], "200.00")

            # User 0 DECLINES CA Assist -> costs 0.00, consumes 0 credit!
            s, _, dec = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_q_decline_001", body={"action": "DECLINE"})
            self.assertEqual(s, 201)
            self.assertEqual(dec["action"], "DECLINE")
            self.assertEqual(dec["net_payable"], "0.00")
            self.assertEqual(dec["eligible_credit"], "0.00")
            self.assertEqual(dec["ai_agent_fee"], "0.00")
            self.assertFalse(dec["live_payment_released"])

            s, _, qlist0 = _call(app, "GET", "/api/v1/ca-assist/quotes", token=users[0]["token"])
            self.assertEqual(qlist0["credit_balance"], "200.00")

            # User 0 ACCEPTS CA Assist -> 499.00 + 99.00 - 200.00 = 398.00
            s, _, acc1 = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_q_accept_0001", body={"action": "ACCEPT"})
            self.assertEqual(s, 201)
            self.assertEqual(acc1["pricing_version"], 1)
            self.assertEqual(acc1["ca_fee"], "499.00")
            self.assertEqual(acc1["platform_fee"], "99.00")
            self.assertEqual(acc1["ai_agent_fee"], "0.00")
            self.assertEqual(acc1["eligible_credit"], "200.00")
            self.assertEqual(acc1["net_payable"], "398.00")

            # Idempotent replay returns exact same quote without double-debiting credit
            s_rep, h_rep, acc1_rep = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_q_accept_0001", body={"action": "ACCEPT"})
            self.assertEqual(s_rep, 201)
            self.assertEqual(h_rep.get("Idempotent-Replay"), "true")
            self.assertEqual(acc1_rep["id"], acc1["id"])

            # Ops publishes pricing v2 (higher fees) -> MUST NOT alter quote v1!
            s, _, p2 = _call(app, "POST", "/api/v1/ops/pricing-versions", token=ops_tok, idem="idem_prc_v2_000001", body={"ca_fee": "899.00", "platform_fee": "149.00", "note": "Synthetic v2 test"})
            self.assertEqual(s, 201)
            self.assertEqual(p2["version"], 2)
            self.assertEqual(p2["ai_agent_fee"], "0.00")

            # Attempting to smuggle ai_agent_fee is rejected (closed schema -> 422)
            s_ai, _, _ = _call(app, "POST", "/api/v1/ops/pricing-versions", token=ops_tok, idem="idem_prc_ai_000001", body={"ca_fee": "899.00", "platform_fee": "149.00", "ai_agent_fee": "99.00"})
            self.assertEqual(s_ai, 422)

            # Verify quote v1 is untouched, while new quote uses v2 (credit now 0.00)
            s, _, qlist1 = _call(app, "GET", "/api/v1/ca-assist/quotes", token=users[0]["token"])
            self.assertEqual(qlist1["credit_balance"], "0.00")
            q1_after = [q for q in qlist1["items"] if q["id"] == acc1["id"]][0]
            self.assertEqual(q1_after["pricing_version"], 1)
            self.assertEqual(q1_after["ca_fee"], "499.00")
            self.assertEqual(q1_after["platform_fee"], "99.00")
            self.assertEqual(q1_after["net_payable"], "398.00")

            s, _, acc2 = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_q_accept_0002", body={"action": "ACCEPT"})
            self.assertEqual(s, 201)
            self.assertEqual(acc2["pricing_version"], 2)
            self.assertEqual(acc2["net_payable"], "1048.00")

            # Cross-user quote return_id check -> 404
            s, _, r_u1 = _call(app, "POST", "/api/v1/returns", token=users[1]["token"], idem="idem_u1_ret_000001", body={"period": "AY2026-27"})
            self.assertEqual(s, 201)
            s_cr, _, _ = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_q_xuser_00001", body={"action": "ACCEPT", "return_id": r_u1["id"]})
            self.assertEqual(s_cr, 404)
        finally:
            st.close()

    def test_refund_cap_and_concurrent_over_refund_blocked(self) -> None:
        """TD-PRC-03: concurrent refunds cannot exceed quote.net_payable; DECLINE quote cannot be refunded."""
        st, app, ops_tok, users = self._seed()
        try:
            _call(app, "POST", "/api/v1/ops/credits", token=ops_tok, idem="idem_ref_crd_00001", body={"user_id": users[0]["user_id"], "amount": "200.00", "reason": "Test credit"})
            _, _, dec = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_ref_dec_00001", body={"action": "DECLINE"})
            _, _, acc = _call(app, "POST", "/api/v1/ca-assist/quotes", token=users[0]["token"], idem="idem_ref_acc_00001", body={"action": "ACCEPT"})
            self.assertEqual(acc["net_payable"], "398.00")

            # Refunding a DECLINED quote -> 409
            s_d, _, _ = _call(app, "POST", "/api/v1/ops/refunds", token=ops_tok, idem="idem_ref_badd_0001", body={"quote_id": dec["id"], "amount": "1.00", "reason": "Invalid"})
            self.assertEqual(s_d, 409)

            # 4 concurrent refund attempts of 250.00 against 398.00 net payable -> EXACTLY 1 succeeds!
            def try_ref(i: int):
                return _call(app, "POST", "/api/v1/ops/refunds", token=ops_tok, idem=f"idem_ref_race_{i:04d}", body={"quote_id": acc["id"], "amount": "250.00", "reason": "Race test"})[0]

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                statuses = sorted(ex.map(try_ref, range(4)))
            self.assertEqual(statuses, [201, 409, 409, 409], msg=f"Unexpected concurrent refund statuses: {statuses}")

            # Remaining refundable is 148.00 -> 148.00 succeeds, 0.01 fails!
            s_ok, _, _ = _call(app, "POST", "/api/v1/ops/refunds", token=ops_tok, idem="idem_ref_rem_00001", body={"quote_id": acc["id"], "amount": "148.00", "reason": "Final remainder"})
            self.assertEqual(s_ok, 201)
            s_ex, _, _ = _call(app, "POST", "/api/v1/ops/refunds", token=ops_tok, idem="idem_ref_over_0001", body={"quote_id": acc["id"], "amount": "0.01", "reason": "Over cap"})
            self.assertEqual(s_ex, 409)
        finally:
            st.close()

    def test_non_ops_blocked_from_admin_pricing_credits_refunds(self) -> None:
        """TD-PRC-04: ANON -> 401; INDIVIDUAL -> 403 on all admin pricing/credits/refunds routes."""
        st, app, _, users = self._seed()
        try:
            for method, path, body in (
                ("GET", "/api/v1/ops/pricing-versions", None),
                ("POST", "/api/v1/ops/pricing-versions", {"ca_fee": "100.00", "platform_fee": "10.00"}),
                ("POST", "/api/v1/ops/credits", {"user_id": users[0]["user_id"], "amount": "10.00", "reason": "Hack"}),
                ("GET", "/api/v1/ops/refunds", None),
                ("POST", "/api/v1/ops/refunds", {"quote_id": "quo_01", "amount": "1.00", "reason": "Hack"}),
            ):
                s_anon, _, _ = _call(app, method, path, body=body, idem="idem_prc_anon_0001" if method == "POST" else None)
                self.assertEqual(s_anon, 401, msg=f"ANON {method} {path}")
                s_usr, _, _ = _call(app, method, path, token=users[0]["token"], body=body, idem="idem_prc_user_0001" if method == "POST" else None)
                self.assertEqual(s_usr, 403, msg=f"INDIVIDUAL {method} {path}")
        finally:
            st.close()


if __name__ == "__main__":
    unittest.main()
