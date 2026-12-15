# Purpose-Bound Consent, Export & Erasure Procedures

**Status: DRAFT - needs lawyer review.**

## 1. Consent Ledger (`consent_events`)

- Consents are recorded append-only (`GRANTED` / `WITHDRAWN`) against `(tenant_id, user_id, purpose, notice_version, ts)` via:
  - `GET /api/v1/consents`
  - `POST /api/v1/consents` (`Idempotency-Key` required)
  - `POST /api/v1/consents/{purpose}/withdraw` (`Idempotency-Key` required)
- Every grant and withdrawal appends a cryptographic audit event to `audit_events`.

## 2. Data Principal Rights (`Export` & `Erasure`)

1. **Right to Data Access / Portability (`EXPORT`):**
   - Triggered via `POST /api/v1/me/export-requests`, polling `GET /api/v1/me/data-requests/{request_id}`.
   - Produces machine-readable JSON covering profile metadata, consents, returns, income inputs, and compute runs.
2. **Right to Erasure (`ERASURE` with Cooling-Off Window):**
   - Triggered via `POST /api/v1/me/erasure-requests` (`confirm: true`), entering state `COOLING_OFF` for `erasure.cooling_off_days` (`7` days per `app/config/params.json`) to defend against hijacked-session destructive actions.
   - User may abort during cooling-off via `POST /api/v1/me/data-requests/{request_id}/cancel`.
   - Upon cooling-off expiry in production: row purge + **crypto-shredding** (`UPDATE tenant_keys SET destroyed_at = NOW()` destroying the tenant's wrapped DEK per `app/db/schema_mysql8.sql`). Note: pseudonymous `created_by` IDs on shared firm audit chains remain non-identifying after user erasure.
