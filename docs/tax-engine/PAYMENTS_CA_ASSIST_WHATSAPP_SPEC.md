# Payments, CA Assist & WhatsApp Boundaries (Blocker 7 / FUTURE-06 & FUTURE-07)

**Status:** `PARTIAL` (existing pricing, credit, refund, decline=`Rs 0.00`, zero AI-agent fee, and non-retroactive versioning tests verified; **live payment gateway, real CA booking/payouts, and WhatsApp Business API remain `BLOCKED` / disabled**).
**Claims:** `live_payments_released=false`, `real_ca_booking_released=false`, `whatsapp_live_enabled=false`.

## 1. Verified Existing Financial Invariants (`integration/platform/`)

- **Formula:** `net_payable = max(0, CA fee + platform fee - eligible credit)` computed in exact integer paise (zero float/double).
- **No AI-Agent Fee:** `ai_agent_fee` is locked at `"0.00"`; smuggling `ai_agent_fee` into `POST /api/v1/ops/pricing-versions` is rejected (`422`).
- **Free Decline:** Declining CA Assist (`action: "DECLINE"`) charges `"0.00"`, consumes `"0.00"` credit, and cannot be refunded (`409`).
- **Non-Retroactive Versioning:** Publishing pricing `v2` (`899.00 + 149.00`) leaves historical `v1` quotes (`499.00 + 99.00 - 200.00 = 398.00`) completely unchanged.
- **Concurrent Refund Cap:** `4` concurrent `Rs 250.00` refund requests against `Rs 398.00` net payable yield exactly `[201, 409, 409, 409]`; over-refund by `Rs 0.01` rejected (`409`).
- **Authorization:** Anonymous -> `401`, `INDIVIDUAL` -> `403`, `PLATFORM_OPS` only for pricing/credit/refund writes.

## 2. Payment Gateway Integration Boundary (Disabled Stub Spec)

When authorized later (zero live gateway SDK or keys are installed):
- Interface methods (all idempotent via `Idempotency-Key` + DB ledger):
  - `create_order(quote_id, amount_paise, currency="INR", idem_key) -> OrderRef`
  - `verify_webhook(raw_body, signature_header, timestamp) -> WebhookEvent` (strict `hmac.compare_digest` over raw bytes, replay window <= 5 min, deduplicated by `provider_event_id`)
  - `refund(payment_id, amount_paise, reason, idem_key) -> RefundRef`
- Never mark a quote paid on client redirect alone — only on verified server-to-server webhook or capture reconciliation.
- Handle partial failure: `PAYMENT_CAPTURED_LOCAL_COMMIT_PENDING` reconciled by background outbox sweep; duplicate webhooks return `200` idempotently.

## 3. CA Booking & Fulfilment State Machine (Draft Spec)

States:
`QUOTE_CREATED` -> `DECLINED_ZERO_FEE` (terminal) | `PAYMENT_PENDING` -> `PAYMENT_FAILED` (retryable) | `PAID_CONFIRMED` -> `ASSIGNED_TO_CA` -> `IN_REVIEW` -> `COMPLETED` | `CANCELLED_REFUNDED` | `DISPUTED_HOLD`.

Rules:
- Assigning a CA requires verified ICAI membership + COP (external verification, never self-attested).
- Payout to CA occurs only after `COMPLETED` + cooling/dispute check + GST/TDS invoice compliance (`194J` where applicable — `NEEDS_VERIFICATION` with counsel/CA).
- Failure or CA unavailability auto-triggers full refund eligibility back to original payment instrument (never silently trapped as credit).

## 4. WhatsApp Business API Templates & DPDP Consent Spec (Disabled)

- **Separate Consent Purpose:** `WHATSAPP_ALERTS` (default `WITHDRAWN` / opt-out, separate from `ACCOUNT_AND_TAX_PREPARATION`; withdrawable anytime via `POST /api/v1/consents/WHATSAPP_ALERTS/withdraw`).
- **Data Minimization:** Never include PAN, Aadhaar, bank account numbers, income figures, or tax amounts inside WhatsApp notification text.
- **Draft Utility Templates (Pending Meta/BSP Approval — Zero Messages Sent):**
  1. `taxdesk_doc_reminder_v1`: "Reminder: one or more checklist items on your TaxDesk draft return are still pending. Sign in at taxdesk to review."
  2. `taxdesk_ca_update_v1`: "Update: your optional CA Assist request status has changed. Sign in to view details securely."
  3. `taxdesk_erasure_notice_v1`: "Your account erasure request entered the 7-day cooling-off window. Sign in to cancel if you did not initiate it."
- **External Prerequisites:** Registered WhatsApp Business Account, approved BSP/Meta API credentials, webhook signature verification, template approvals, DND/TRAI compliance review, and explicit user approval before any real send.
