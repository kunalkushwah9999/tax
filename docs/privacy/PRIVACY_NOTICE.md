# Privacy Notice (Draft v2026-12-v1)

**Status: DRAFT - needs lawyer review.**

- **Notice Version:** `2026-12-v1` (referenced during `POST /api/v1/auth/register` and `POST /api/v1/consents`)
- **Product Scope:** Indian income-tax preparation workbench (FY 2025-26 / AY 2026-27, resident individual). Currently `0/30` golden cases and `0/12` ITR-form cases have independent CA approval. All computation outputs remain unapproved drafts.

## 1. Personal Data Collected & Minimization

1. **Identity & Authentication:** Email address, display name, salted PBKDF2-SHA256 password hash, optional encrypted TOTP secret, opaque session token hashes, and keyed-HMAC IP abuse-prevention digests. Raw passwords and bearer tokens are never stored.
2. **Tax Preparation Inputs:** Salary schedules, interest figures, house property parameters, deduction claims, credit figures, and masked client PAN (`*****1234*`, shown only with digit block when stored under firm workflows).
3. **Document Metadata (`M1`):** File name, MIME type, byte size, SHA-256 checksum, and verification status (`REQUESTED`, `RECEIVED`, `REJECTED`, `NOT_APPLICABLE`). Raw tax PDF bytes are not uploaded in M1 API endpoints.
4. **Anonymous Quick Calculator (`POST /api/v1/compute`):** Runs statelessly without persisting user tax inputs or creating a tenant account.

## 2. Specified Purposes (`Purpose` Enum)

- `ACCOUNT_AND_TAX_PREPARATION`: Strictly necessary to store return versions, compute draft tax figures, maintain audit trails, and run security controls.
- `PRODUCT_ANALYTICS`: Optional aggregated diagnostics (disabled/withdrawable without blocking draft calculation).
- `MARKETING_COMMUNICATION`: Optional updates (disabled by default; explicitly opt-in).

## 3. Grievance Officer Placeholder

- **Role:** Grievance Officer (`NEEDS_VERIFICATION` — appoint named officer & physical service address before public launch)
- **Synthetic Contact:** `grievance-placeholder@example.invalid`
- **Response Target:** Placeholder pending legal counsel sign-off.
