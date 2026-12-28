# Unit Economics Framework — ReduceTaxPe (`ILLUSTRATIVE_ASSUMED_INPUTS`)

> **Notice:** Actual paid customers = **`0`**; actual revenue = **`₹0.00`**. All figures below are **formulas + explicit assumptions** to test during Stage 2 pilot — NOT historical actuals.

## Core Formulas
- `Gross Margin % = (Net Revenue - Payment Fees - Cloud/Compute - GSP/ERI/TRACES API - Direct Support) / Net Revenue`
- `ARPA (annual) = Annual Recurring Revenue / Active Paying Accounts`
- `LTV = (ARPA × Gross Margin %) / Annual Churn Rate`
- `CAC Payback (months) = CAC / ((ARPA / 12) × Gross Margin %)`
- `Rule of Thumb Health Target:` `LTV : CAC >= 3.0`, `Payback <= 12 months`.

## Illustrative Per-Segment Assumptions (Must Validate in Pilot)

| Metric | `PRO_ANNUAL` (₹999) | `DUKAAN_GST_ANNUAL` (₹2,999) | `CA_FIRM_ANNUAL` (₹35,999) |
| --- | --- | --- | --- |
| Assumed PG Fee (~2% + GST) | ~₹24 | ~₹71 | ~₹850 |
| Assumed Cloud + DB + Backup / yr | ~₹25 | ~₹60 | ~₹400 |
| Assumed External API (GSP/ERI/SMS) | ~₹40 | ~₹240 | ~₹1,500 |
| Assumed Direct Support Cost / yr | ~₹110 | ~₹350 | ~₹3,200 |
| **Est. Gross Margin (`ASSUMED`)** | **~80% (~₹800)** | **~76% (~₹2,278)** | **~83% (~₹30,049)** |
| Target Max CAC (`LTV:CAC >= 3`, 25% churn) | ₹267–₹600 | ₹900–₹2,000 | ₹10,000–₹20,000 |
| Assumed Annual Churn (to measure) | 30%–45% | 15%–25% | 10%–18% |

*Warning:* Paid Google/Meta ads for `₹999` DIY ITR routinely exceed `₹500–₹1,000` CAC in July — therefore organic SEO, broker/HR partnerships, and **B2B2C CA firm distribution** are mathematically essential for profitability.
