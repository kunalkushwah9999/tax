"""Regression tests for Phase 24 domain audit fixes (BUG-P24-01 through BUG-P24-08)."""
from __future__ import annotations

from decimal import Decimal
import unittest

from autoca.backend.gst_engine import (
    DEMO_BUYER_KA,
    DEMO_BUYER_MH,
    DEMO_SUPPLIER_GSTIN,
    compute_tds_compliance,
    prepare_gstr1,
    reconcile_gstr2b_and_3b,
)
from autoca.backend.importers import (
    parse_ais_statement,
    parse_broker_pnl_csv,
    parse_form16_payload,
)
from autoca.backend.server import _Handler as AutoCAHandler


class TestPhase24DomainFixes(unittest.TestCase):
    def test_gstr1_rejects_negative_invalid_and_routes_cdnur(self) -> None:
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N1", "place_of_supply": "27", "taxable_value": "-100.00", "gst_rate_pct": "18"}])
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N2", "place_of_supply": "27", "taxable_value": "100.00", "gst_rate_pct": "-5"}])
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N3", "place_of_supply": "27", "taxable_value": "100.00", "gst_rate_pct": "45"}])
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N4", "doc_type": "BOGUS", "place_of_supply": "27", "taxable_value": "100.00", "gst_rate_pct": "18"}])
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N5", "place_of_supply": "99", "taxable_value": "100.00", "gst_rate_pct": "18"}])
        with self.assertRaises(ValueError):
            prepare_gstr1(DEMO_SUPPLIER_GSTIN, [{"invoice_no": "N6", "place_of_supply": "27", "taxable_value": "100.00", "gst_rate_pct": "18", "qty": "-1"}])

        # GST 2.0 40% slab accepted, unregistered CN routed to CDNUR (not CDNR), excess CN surfaced, invalid buyer GSTIN flagged
        out = prepare_gstr1(DEMO_SUPPLIER_GSTIN, [
            {"invoice_no": "LUX-1", "buyer_gstin": "29INVALID123456", "place_of_supply": "29", "taxable_value": "1000.00", "gst_rate_pct": "40"},
            {"invoice_no": "CN-B2C", "doc_type": "CN", "buyer_gstin": "", "place_of_supply": "27", "taxable_value": "5000.00", "gst_rate_pct": "18"},
        ])
        self.assertEqual(out["tables"]["cdnr_count"], 0)
        self.assertEqual(out["tables"]["cdnur_count"], 1)
        self.assertEqual(out["totals"]["output_igst"], "0.00")
        self.assertEqual(out["totals"]["net_credit_note_excess_igst"], "900.00")
        self.assertEqual(len(out["invalid_buyer_gstins"]), 1)

    def test_gstr2b_reports_dup_books_and_rejects_negatives(self) -> None:
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({"output_igst": "0.00", "output_cgst": "0.00", "output_sgst": "0.00"}, [], [], tolerance_inr=Decimal("-1.00"))
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({"output_igst": "0.00", "output_cgst": "0.00", "output_sgst": "0.00"}, [{"supplier_gstin": DEMO_BUYER_MH, "invoice_no": "P1", "igst": "-10.00"}], [])
        with self.assertRaises(ValueError):
            reconcile_gstr2b_and_3b({"output_igst": "0.00", "output_cgst": "0.00", "output_sgst": "0.00"}, [], [{"supplier_gstin": DEMO_BUYER_MH, "invoice_no": "P1", "cgst": "-10.00"}])
        rec = reconcile_gstr2b_and_3b(
            {"output_igst": "100.00", "output_cgst": "0.00", "output_sgst": "0.00"},
            [
                {"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "D1", "igst": "100.00"},
                {"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "D1", "igst": "100.00"},
            ],
            [{"supplier_gstin": DEMO_BUYER_KA, "invoice_no": "D1", "igst": "99.00"}],
            tolerance_inr=Decimal("0.00"),
        )
        self.assertEqual(len(rec["duplicate_books_skipped"]), 1)
        self.assertEqual(rec["counts"]["VALUE_MISMATCH"], 1)

    def test_tds_rejects_negatives_and_supports_194c_single_bill(self) -> None:
        with self.assertRaises(ValueError):
            compute_tds_compliance("194J_PROF", Decimal("-10.00"))
        with self.assertRaises(ValueError):
            compute_tds_compliance("194J_PROF", Decimal("75000.00"), months_late_deduct=-1)
        with self.assertRaises(ValueError):
            compute_tds_compliance("194J_PROF", Decimal("75000.00"), months_late_deposit=-1)
        with self.assertRaises(ValueError):
            compute_tds_compliance("194J_PROF", Decimal("75000.00"), days_late_return_234e=-1)
        res = compute_tds_compliance("194C_IND", Decimal("35000.00"), single_bill_amount=Decimal("35000.00"))
        self.assertTrue(res["applicable"])
        self.assertEqual(res["tds_payable"], "350.00")

    def test_importers_reject_negatives_and_warn_missing_or_reversed_dates(self) -> None:
        with self.assertRaises(ValueError):
            parse_broker_pnl_csv("symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value\nX,EQUITY,2024-01-01,2025-10-01,10,-100,200\n")
        with self.assertRaises(ValueError):
            parse_broker_pnl_csv("symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value,fmv_2018_total\nX,EQUITY,2017-01-01,2025-10-01,10,100,200,-50\n")
        miss = parse_broker_pnl_csv("symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value\nX,EQUITY,,2025-10-01,10,100,200\n")
        self.assertTrue(any("Missing buy_date" in w for w in miss["warnings"]))
        rev = parse_broker_pnl_csv("symbol,asset_type,buy_date,sell_date,quantity,buy_value,sell_value\nX,EQUITY,2025-11-01,2025-10-01,10,100,200\n")
        self.assertTrue(any("Reversed dates" in w for w in rev["warnings"]))
        with self.assertRaises(ValueError):
            parse_form16_payload('{"gross_salary": "-100.00"}')
        # Falsy int 0 should not fall through to salary_17_1
        f0 = parse_form16_payload('{"gross_salary": 0, "salary_17_1": "500000.00"}')
        self.assertEqual(f0["employer"]["gross_salary"], "0.00")
        with self.assertRaises(ValueError):
            parse_ais_statement('{"entries": [{"code": "TDS-192", "amount": "100.00", "tds": "-5.00"}]}')

    def test_server_return_validator_blocks_bad_residency_and_negatives(self) -> None:
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"taxpayer": {"residency": "ALIEN"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"taxpayer": {"age_category": "CENTURION"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"other_sources": {"dividends": "-10.00"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"deductions": {"80C": "-50.00"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"credits": {"tds": "-1.00"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"business": {"ad_digital_turnover": "-100.00"}})
        with self.assertRaises(ValueError):
            AutoCAHandler._validate_non_negative_salary({"deductions": {"80C": True}})
        # Negative capital gains / F&O loss, NON_RESIDENT alias, and boolean deduction flags remain valid!
        AutoCAHandler._validate_non_negative_salary({
            "taxpayer": {"residency": "NON_RESIDENT"},
            "deductions": {"parents_senior": True, "severe_disability": False},
            "capital_gains": {"stcg_111a": "-50000.00"},
            "business": {"fno_net_profit": "-200000.00"},
        })


if __name__ == "__main__":
    unittest.main()
