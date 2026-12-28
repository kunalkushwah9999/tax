# Pricing & Packaging — ReduceTaxPe (`PLANNED_DRAFT_NOT_LIVE_PRICING`)

> **Code Source of Truth:** `autoca/backend/saas_billing.py` (`LIVE_PAYMENTS_ENABLED = False`, `GST_RATE_STATUS = NEEDS_VERIFICATION`).

| Plan ID | Display Name | Annual (₹, ex-GST) | Monthly (₹, ex-GST) | Max Returns | Max Clients | Max Staff | Core Entitlements |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `FREE` | Free Forever | ₹0.00 | ₹0.00 | 2 | 0 | 0 | Old vs New, CSV import, Optimizer, Advance Tax, CTC |
| `PRO_ANNUAL` | ReduceTaxPe Pro | ₹999.00 | ₹129.00 | 5 | 0 | 0 | + CG FIFO/Corp Actions, Foreign RSU TTBR, Loss Ledger, Draft ITR JSON |
| `ELITE_ANNUAL` | ReduceTaxPe Elite | ₹1,999.00 | ₹229.00 | 25 | 0 | 0 | + 15-node DAG trace, Critical Advisor, Notice Doctor |
| `DUKAAN_GST_ANNUAL` | Dukaan GST + ITR | ₹2,999.00 | ₹299.00 | 12 | 1 | 1 | Monthly GST Cash-Saver, GSTR-1/2B/3B/88A, GSTR-9, INV-01, TDS Qtr + `.txt` workpaper |
| `CA_STARTER_ANNUAL` | CA Firm Starter | ₹14,999.00 | ₹1,499.00 | 150 | 25 | 2 | Full suite + `BULK_TRIAGE` + `AUDIT_CHAIN` |
| `CA_FIRM_ANNUAL` | CA Firm Scale | ₹35,999.00 | ₹3,499.00 | 1,000 | 200 | 10 | Full suite + `BULK_JOBS` + `DAG_TRACE` + `CRITICAL_ADVISOR` + `NOTICE_DOCTOR` |

## Entitlement & Upgrade Rules (Server-Enforced)
- Entitlements & quotas are enforced strictly server-side via `check_entitlement(plan_id, feature, current_usage)` — never trusted from client UI.
- Upgrade/downgrade proration uses exact `Decimal` ratios (`compute_proration_credit`).
- Payment webhook acceptance requires HMAC-SHA256 constant-time verification + event-ID replay protection (`verify_webhook_event`).
- **Pending Verification Before Live Billing (`CMP-23`):** confirm HSN/SAC (`998314`) and GST rate (`18%`) with CA/counsel, obtain Razorpay/PG KYC credentials, and test refund/dispute reconciliation end-to-end.
