"""Realistic synthetic Indian taxpayer personas (zero real PII) for instant exploration & demos."""
from __future__ import annotations

from typing import Any

PRESETS: dict[str, dict[str, Any]] = {
    "salaried_tech_18l": {
        "id": "salaried_tech_18l",
        "title": "Bengaluru Tech Salaried (₹18L)",
        "subtitle": "Salary + HRA + 80C/80D/NPS + FD interest — Classic Old vs New showdown",
        "badge": "ITR-1",
        "payload": {
            "taxpayer": {"dob": "1994-08-12", "residency": "ROR", "label": "Synthetic Salaried Demo"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-15", "due_date": "2026-07-31"},
            "employers": [
                {
                    "gross_salary": "1800000.00",
                    "perquisites": "0.00",
                    "basic_plus_da": "900000.00",
                    "hra_received": "360000.00",
                    "rent_paid": "420000.00",
                    "metro_city": True,
                    "professional_tax": "2500.00",
                    "employer_nps_80ccd2": "0.00",
                    "employer_type": "PRIVATE",
                }
            ],
            "house_properties": [],
            "business": {},
            "capital_gains": {},
            "other_sources": {"interest_savings": "14000.00", "interest_deposits": "32000.00", "dividends": "8000.00"},
            "deductions": {"80C": "110000.00", "80D": "18000.00", "80CCD_1B": "0.00"},
            "credits": {"tds": "145000.00"},
            "complexity": {},
        },
        "demo_ais": {
            "salary": "1800000.00",
            "interest_savings": "18450.00",
            "interest_deposits": "48200.00",
            "dividends": "8000.00",
            "stcg_111a": "0.00",
            "ltcg_112a": "0.00",
            "vda_proceeds": "0.00",
            "tds": "145000.00",
        },
    },
    "investor_equity_crypto": {
        "id": "investor_equity_crypto",
        "title": "Active Investor + Crypto (₹62L)",
        "subtitle": "Salary + STCG 111A (20%) + LTCG 112A (12.5%) + Crypto 115BBH (30%) + Surcharge",
        "badge": "ITR-2 • Surcharge",
        "payload": {
            "taxpayer": {"dob": "1991-03-22", "residency": "ROR", "label": "Synthetic Investor Demo"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-20", "due_date": "2026-07-31"},
            "employers": [
                {
                    "gross_salary": "4800000.00",
                    "perquisites": "120000.00",
                    "basic_plus_da": "2400000.00",
                    "hra_received": "600000.00",
                    "rent_paid": "720000.00",
                    "metro_city": True,
                    "professional_tax": "2500.00",
                    "employer_nps_80ccd2": "120000.00",
                    "employer_type": "PRIVATE",
                }
            ],
            "house_properties": [
                {
                    "type": "SELF_OCCUPIED",
                    "ownership_pct": 100,
                    "annual_rent": "0.00",
                    "municipal_taxes": "0.00",
                    "interest_paid": "240000.00",
                }
            ],
            "business": {},
            "capital_gains": {
                "stcg_111a": "350000.00",
                "ltcg_112a": "850000.00",
                "vda_proceeds": "450000.00",
                "vda_cost": "250000.00",
            },
            "other_sources": {"interest_savings": "22000.00", "interest_deposits": "65000.00", "dividends": "95000.00"},
            "deductions": {"80C": "150000.00", "80D": "25000.00", "80D_parents": "50000.00", "parents_senior": True, "80CCD_1B": "50000.00"},
            "credits": {"tds": "950000.00", "advance_q1": "100000.00", "advance_q2": "200000.00", "advance_q3": "150000.00", "advance_q4": "100000.00"},
            "complexity": {},
        },
        "demo_ais": {
            "salary": "4920000.00",
            "interest_savings": "22000.00",
            "interest_deposits": "65000.00",
            "dividends": "118500.00",
            "stcg_111a": "350000.00",
            "ltcg_112a": "850000.00",
            "vda_proceeds": "620000.00",
            "tds": "935000.00",
        },
    },
    "freelancer_44ada_55l": {
        "id": "freelancer_44ada_55l",
        "title": "Consultant / Freelancer 44ADA (₹55L)",
        "subtitle": "50% presumptive profit (digital >95%) + Advance Tax 234C + Belated 234A/234F check",
        "badge": "ITR-4 • 44ADA",
        "payload": {
            "taxpayer": {"dob": "1996-11-05", "residency": "ROR", "label": "Synthetic Freelancer Demo"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-28", "due_date": "2026-07-31"},
            "employers": [],
            "house_properties": [],
            "business": {
                "ada_gross_receipts": "5500000.00",
                "ada_cash_receipts": "100000.00",
                "ada_declared_profit": "0.00",
            },
            "capital_gains": {},
            "other_sources": {"interest_savings": "18000.00", "interest_deposits": "85000.00"},
            "deductions": {"80C": "150000.00", "80D": "25000.00", "80CCD_1B": "50000.00"},
            "credits": {"tds": "180000.00", "advance_q1": "0.00", "advance_q2": "0.00", "advance_q3": "0.00", "advance_q4": "180000.00"},
            "complexity": {},
        },
    },
    "hni_surcharge_property": {
        "id": "hni_surcharge_property",
        "title": "Founder / HNI + Pre-2024 Property (₹2.4 Cr)",
        "subtitle": "Surcharge 25% vs 15% cap on equity/dividend + Pre-Jul-2024 CII=376 indexation comparator!",
        "badge": "ITR-2 • 15% Cap",
        "payload": {
            "taxpayer": {"dob": "1983-05-14", "residency": "ROR", "label": "Synthetic HNI Demo"},
            "regime": "BOTH",
            "filing": {"return_type": "ORIGINAL", "filing_date": "2026-07-25", "due_date": "2026-07-31"},
            "employers": [
                {
                    "gross_salary": "14000000.00",
                    "perquisites": "0.00",
                    "basic_plus_da": "7000000.00",
                    "hra_received": "0.00",
                    "rent_paid": "0.00",
                    "metro_city": False,
                    "professional_tax": "2500.00",
                    "employer_nps_80ccd2": "500000.00",
                    "employer_type": "PRIVATE",
                }
            ],
            "house_properties": [
                {
                    "type": "LET_OUT",
                    "ownership_pct": 100,
                    "annual_rent": "1200000.00",
                    "municipal_taxes": "40000.00",
                    "interest_paid": "300000.00",
                }
            ],
            "business": {},
            "capital_gains": {
                "ltcg_112a": "4500000.00",
                "pre_2024_properties": [
                    {
                        "sale_price": "18000000.00",
                        "cost_actual": "7000000.00",
                        "purchase_fy_start": 2010,
                        "exemption_54_54ec": "0.00",
                    }
                ],
            },
            "other_sources": {"interest_savings": "40000.00", "interest_deposits": "250000.00", "dividends": "2000000.00"},
            "deductions": {"80C": "150000.00", "80D": "50000.00"},
            "credits": {"tds": "4500000.00", "advance_q1": "300000.00", "advance_q2": "600000.00", "advance_q3": "600000.00", "advance_q4": "500000.00"},
            "complexity": {"company_director": True},
        },
    },
    "complex_ca_escalation": {
        "id": "complex_ca_escalation",
        "title": "0.001% CA Escalation Case (Audit + 148 + DTAA)",
        "subtitle": "Demonstrates honest boundary: routes high-risk litigation/audit to a practicing CA packet",
        "badge": "CA Required",
        "payload": {
            "taxpayer": {"dob": "1979-02-10", "residency": "ROR", "label": "Synthetic Complex Escalation Demo"},
            "regime": "BOTH",
            "filing": {"return_type": "BELATED", "filing_date": "2026-12-20", "due_date": "2026-10-31"},
            "employers": [{"gross_salary": "6000000.00", "basic_plus_da": "3000000.00"}],
            "house_properties": [],
            "business": {"fno_net_profit": "-450000.00", "fno_turnover": "125000000.00"},
            "capital_gains": {"stcg_111a": "400000.00"},
            "other_sources": {"interest_deposits": "120000.00"},
            "deductions": {"80C": "150000.00"},
            "credits": {"tds": "1200000.00"},
            "complexity": {
                "company_director": True,
                "foreign_assets_or_income": True,
                "search_or_reassessment_notice": True,
                "transfer_pricing_or_pe": True,
            },
        },
    },
}


def list_presets() -> list[dict[str, Any]]:
    return list(PRESETS.values())
