# COMPLIANCE_FY2526 - SPEC (version 0.1.0, DRAFT_UNAPPROVED)

Claim flags: `approved`, `ca_reviewed`, `filing_ready`, `independent_ca_approved`, `measured_scale_claim`, `official_utility_verified`, `production_ready`, `public_release_authorized` are all `false`.

## 1. Purpose
Computes statutory interest u/s `234A`, `234B`, `234C`, `244A` and late filing fee u/s `234F` under `ITA_1961` for `INDIVIDUAL` taxpayers in `FY2025-26` (`AY2026-27`), strictly enforcing Rule 119A part-month ceiling and Rs `100` downward base rounding.

## 2. Input & Output (`reference_model.py`)
- Entrypoints: `run(doc, params=None, readings=None)`, `compute`, `run_json`, `from_return_input`, `to_ici_part`.
- Required input fields: `period` (`"FY2025-26"`), `act` (`"ITA_1961"`), `regime` (`"NEW"|"OLD"`), `total_income`, `assessed_tax` (gross liability post-cess), `tds`, `tcs`, `payments` (`[{"kind": "ADVANCE_TAX"|"SELF_ASSESSMENT", "date": "YYYY-MM-DD", "amount": "0.00"}]`), `due_date` (`YYYY-MM-DD`), `filing_date` (`YYYY-MM-DD`).
- Optional fields: `taxpayer` (`residency`, `age_category`, `has_business_profession`), `is_presumptive_44ad_or_44ada`, `capital_gains_events` (`[{"date": "YYYY-MM-DD", "tax_attributable": "0.00"}]`), `mandatory_return_trigger` (`bool`), `refund_issue_date` (`YYYY-MM-DD` for `244A`), `readings`.
- Output (`results`): `interest_234a`, `interest_234b`, `interest_234c`, `fee_234f`, `total_interest_and_fee`, `interest_244a`, `net_tax_after_tds_tcs`, `total_payable_with_compliance`, `net_refund_with_interest`, `workings`.
