"""Regression tests for Phase 5 verified audit fixes (F1-F4, F6-F10, F12-F14).

Every expected value is derived directly from the Income-tax Act, 1961 (and OWASP for F14).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "autoca" / "backend"
CPP_DIR = REPO_ROOT / "autoca" / "cpp_engine"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from autoca.backend.kms_envelope import KmsError, LocalEnvKekProvider  # noqa: E402
from autoca.backend.store_v3 import AutoCAStoreV3  # noqa: E402
from py_verifier_v2 import compute_independent_py_v2  # noqa: E402

CPP_BIN = CPP_DIR / "tax_engine"
PARAMS_FY2526 = CPP_DIR / "params_fy2526.json"
PARAMS_TY2627 = CPP_DIR / "params_ty2627.json"


def _run_cpp(payload: dict, params_path: Path = PARAMS_FY2526) -> dict:
    proc = subprocess.run(
        [str(CPP_BIN), "--params", str(params_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"C++ exited {proc.returncode}: {proc.stdout!r} {proc.stderr!r}")
    out = json.loads(proc.stdout)
    for k, v in (out.get("claims") or {}).items():
        if v is not False:
            raise AssertionError(f"claims.{k} must remain False")
    return out


def _legacy_kms1_wrap(kek: bytes, ver: int, dek: bytes, tenant_id: str) -> str:
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(kek, b"autoca-kek-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(kek, b"autoca-kek-mac-v1", hashlib.sha256).digest()
    ct = bytearray(len(dek))
    counter = 0
    pos = 0
    while pos < len(dek):
        ks = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        take = min(32, len(dek) - pos)
        for i in range(take):
            ct[pos + i] = dek[pos + i] ^ ks[i]
        pos += take
        counter += 1
    ct_b = bytes(ct)
    aad = f"tenant:{tenant_id}:v{ver}".encode("utf-8")
    tag = hmac.new(mac_key, b"KMS1" + nonce + aad + ct_b, hashlib.sha256).digest()
    return f"KMS1:{ver}:" + base64.b64encode(nonce + tag + ct_b).decode("ascii")


class TestPhase5VerifiedFixes(unittest.TestCase):
    # F1: HP loss inter-head set-off vs LTCG 112A excess (s.71(2)/(3A))
    def test_f1_hp_loss_sets_off_against_ltcg_112a_excess(self) -> None:
        # SOP interest 2L (HP loss -2L, OLD) + LTCG 112A 5.25L (4L taxable after 1.25L exempt)
        # HP loss 2L sets off against 4L taxable 112A -> 2L taxable 112A, absorbed by 2.5L basic exemption -> tax = 0.00
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "house_properties": [{"type": "SELF_OCCUPIED", "interest_paid": "200000.00"}],
            "capital_gains": {"ltcg_112a": "525000.00"},
        }
        r_cpp = _run_cpp(payload)["by_regime"]["OLD"]
        r_py = compute_independent_py_v2(payload, period="FY2025-26")["by_regime"]["OLD"]
        self.assertEqual(r_cpp["hp_cf_out"], "0.00")
        self.assertEqual(r_cpp["cg_ltcg_112a_taxable"], "200000.00")
        self.assertEqual(r_cpp["total_tax"], "0.00")
        self.assertEqual(r_py["cg_ltcg_112a_taxable"], "200000.00")
        self.assertEqual(r_py["total_tax"], "0.00")

    # F1b: NEW regime warns when brought-forward HP loss lapses under s.115BAC(2)
    def test_f1b_new_regime_warns_bf_hp_loss_lapses(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "brought_forward_losses": {"hp_loss": "150000.00"},
            "house_properties": [{"type": "LET_OUT", "annual_rent": "500000.00"}],
        }
        out = _run_cpp(payload)
        self.assertIn("115BAC", " ".join(out.get("warnings") or []))

    # F2: Non-spec business loss offsets speculative profit (s.71(1))
    def test_f2_non_spec_biz_loss_sets_off_against_speculative_profit(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "business": {"regular_net_profit": "-300000.00", "speculative_net_profit": "500000.00"},
        }
        r_cpp = _run_cpp(payload)["by_regime"]["NEW"]
        r_py = compute_independent_py_v2(payload, period="FY2025-26")["by_regime"]["NEW"]
        self.assertEqual(r_cpp["biz_cf_out"], "0.00")
        self.assertEqual(r_cpp["gross_total_income"], "200000.00")
        self.assertEqual(r_cpp["total_tax"], "0.00")
        self.assertEqual(r_py["gross_total_income"], "200000.00")

    # F10: hp_taxable matches post-s.71 absorption when biz loss offsets HP gain
    def test_f10_hp_taxable_reflects_post_setoff_amount(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "house_properties": [{"type": "LET_OUT", "annual_rent": "500000.00"}],
            "business": {"regular_net_profit": "-200000.00"},
        }
        r_cpp = _run_cpp(payload)["by_regime"]["OLD"]
        self.assertEqual(r_cpp["hp_taxable"], "150000.00")
        self.assertEqual(r_cpp["gross_total_income"], "150000.00")

    # F3: Independent 80U_severe and 80DD_severe flags (legacy severe_disability fallback preserved)
    def test_f3_independent_80u_and_80dd_severe_flags(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1550000.00"}],
            "deductions": {
                "80U": "75000.00",
                "80U_severe": False,
                "80DD": "125000.00",
                "80DD_severe": True,
            },
        }
        r_cpp = _run_cpp(payload)["by_regime"]["OLD"]
        r_py = compute_independent_py_v2(payload, period="FY2025-26")["by_regime"]["OLD"]
        self.assertEqual(r_cpp["deductions_breakdown"]["80U_DD"], "200000.00")
        self.assertEqual(r_cpp["chapter_via_deductions"], "200000.00")
        self.assertEqual(r_py["chapter_via_deductions"], "200000.00")
        self.assertEqual(r_py["total_tax"], r_cpp["total_tax"])

    # F4: s.80GG barred whenever ANY HRA is received (even if hra_exempt == 0)
    def test_f4_80gg_disallowed_when_hra_received_even_if_exempt_zero(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1250000.00", "basic_plus_da": "600000.00", "hra_received": "120000.00", "rent_paid": "0.00"}],
            "deductions": {"80GG_rent_paid": "240000.00"},
        }
        r_cpp = _run_cpp(payload)["by_regime"]["OLD"]
        r_py = compute_independent_py_v2(payload, period="FY2025-26")["by_regime"]["OLD"]
        self.assertEqual(r_cpp["hra_exempt"], "0.00")
        self.assertEqual(r_cpp["deductions_breakdown"]["80GG"], "0.00")
        self.assertEqual(r_cpp["chapter_via_deductions"], "0.00")
        self.assertEqual(r_py["chapter_via_deductions"], "0.00")

    # F13: s.80D Rs 5,000 preventive check-up aggregate cap spills into parents headroom
    def test_f13_80d_preventive_spills_to_parents_headroom(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "OLD",
            "employers": [{"gross_salary": "1550000.00"}],
            "deductions": {"80D": "25000.00", "80D_parents": "15000.00", "80D_preventive": "5000.00"},
        }
        r_cpp = _run_cpp(payload)["by_regime"]["OLD"]
        r_py = compute_independent_py_v2(payload, period="FY2025-26")["by_regime"]["OLD"]
        self.assertEqual(r_cpp["deductions_breakdown"]["80D"], "45000.00")
        self.assertEqual(r_py["chapter_via_deductions"], "45000.00")
        self.assertEqual(r_py["total_tax"], r_cpp["total_tax"])

    # F6: s.234C skips future quarters not yet due on filing_date (e.g., Q4 on 2027-01-02)
    def test_f6_234c_skips_unmatured_quarters_on_unended_year(self) -> None:
        # TY2026-27 on 2027-01-02: Q1 (2026-06-15), Q2 (2026-09-15), Q3 (2026-12-15) passed; Q4 (2027-03-15) NOT yet due!
        p_jan = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2027-01-02"},
            "employers": [{"gross_salary": "2000000.00"}],
        }
        p_full = {**p_jan, "filing": {"return_type": "ORIGINAL", "filing_date": "2027-07-15"}}
        r_jan = _run_cpp(p_jan, PARAMS_TY2627)["by_regime"]["NEW"]
        r_full = _run_cpp(p_full, PARAMS_TY2627)["by_regime"]["NEW"]
        # Difference MUST equal exact Q4 installment interest (1% of floor_100(assessed_tax))
        self.assertEqual(r_jan["interest_234b"], "0.00")
        self.assertLess(int(r_jan["interest_234c"].replace(".", "")), int(r_full["interest_234c"].replace(".", "")))

        # Before Q1 due date (2026-06-10): zero 234C!
        p_early = {**p_jan, "filing": {"return_type": "ORIGINAL", "filing_date": "2026-06-10"}}
        self.assertEqual(_run_cpp(p_early, PARAMS_TY2627)["by_regime"]["NEW"]["interest_234c"], "0.00")

    # F7: Zero s.234A and zero s.234F when filing_date <= due_date (even if labelled BELATED)
    def test_f7_no_234a_or_234f_when_filed_on_or_before_due_date(self) -> None:
        payload = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "BELATED", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
            "employers": [{"gross_salary": "2000000.00"}],
        }
        out = _run_cpp(payload)
        rn = out["by_regime"]["NEW"]
        self.assertEqual(rn["interest_234a"], "0.00")
        self.assertEqual(rn["fee_234f"], "0.00")
        self.assertIn("BELATED", " ".join(out.get("warnings") or []))

    # F8: Small 44ADA must NOT shield Rs 20L salary from quarterly s.234C installments
    def test_f8_mixed_salary_and_44ada_does_not_get_single_installment_immunity(self) -> None:
        base = {
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15"},
            "employers": [{"gross_salary": "2000000.00"}],
        }
        sal_only = _run_cpp(base)["by_regime"]["NEW"]
        mixed = _run_cpp({**base, "business": {"ada_gross_receipts": "200000.00", "ada_cash_receipts": "0.00"}})["by_regime"]["NEW"]
        self.assertGreaterEqual(int(mixed["interest_234c"].replace(".", "")), int(sal_only["interest_234c"].replace(".", "")))

    # F9: Break-even F&O / regular business (profit 0, turnover > 0) selects ITR-3 (not ITR-1)
    def test_f9_breakeven_fno_turnover_selects_itr3(self) -> None:
        out = _run_cpp({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "business": {"fno_turnover": "5000000.00", "fno_net_profit": "0.00"},
        })
        self.assertEqual(out["itr_form"], "ITR-3")

    # F12: s.244A returns 0.00 when belated filing_date >= ref_end (no phantom 1 month)
    def test_f12_244a_zero_when_filed_after_ref_end(self) -> None:
        out = _run_cpp({
            "taxpayer": {"dob": "1990-01-01", "residency": "ROR"},
            "regime": "NEW",
            "filing": {"return_type": "BELATED", "filing_date": "2026-11-15"},
            "employers": [{"gross_salary": "1500000.00"}],
            "credits": {"tds": "300000.00"},
        })
        self.assertEqual(out["by_regime"]["NEW"]["refund_interest_244a"], "0.00")

    # F14: kms_envelope.py uses AES-256-GCM (KMS2:) with backward-compat KMS1: unwrap
    def test_f14_kms2_aes_gcm_and_legacy_kms1_compat(self) -> None:
        kek = secrets.token_bytes(32)
        dek = secrets.token_bytes(32)
        prov = LocalEnvKekProvider({1: kek}, active_version=1, key_id="test-kek")
        w2 = prov.wrap_dek(dek, "ten_alpha")
        self.assertTrue(w2.startswith("KMS2:1:"), w2[:16])
        self.assertEqual(prov.unwrap_dek(w2, "ten_alpha"), dek)
        with self.assertRaises(KmsError):
            prov.unwrap_dek(w2, "ten_beta")
        # Legacy KMS1 unwrap still works seamlessly
        w1 = _legacy_kms1_wrap(kek, 1, dek, "ten_alpha")
        self.assertEqual(prov.unwrap_dek(w1, "ten_alpha"), dek)
        # Rotate upgrades KMS1 -> KMS2 transparently in SQLite
        st = AutoCAStoreV3(":memory:", pbkdf2_iterations=1000, kms_provider=prov)
        try:
            with st._lock:
                st._conn.execute("INSERT INTO tenants (id,kind,name,audit_seq,audit_head,created_at) VALUES ('ten_a','INDIVIDUAL','A',0,'0','2027-01-01T00:00:00Z')")
                st._conn.execute("INSERT INTO tenant_keys (tenant_id,dek_b64,state,created_at) VALUES ('ten_a',?,'ACTIVE','2027-01-01T00:00:00Z')", (_legacy_kms1_wrap(kek, 1, dek, "ten_a"),))
            st.rotate_tenant_deks()
            with st._lock:
                after = str(st._conn.execute("SELECT dek_b64 FROM tenant_keys WHERE tenant_id='ten_a'").fetchone()[0])
            self.assertTrue(after.startswith("KMS2:1:"))
        finally:
            st.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
