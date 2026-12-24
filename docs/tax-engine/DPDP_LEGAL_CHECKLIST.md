# Legal & DPDP Launch Compliance Register (Blocker 5 / SL1-12)

**Status:** `PARTIAL` (automated fail-closed launch-gate checker verified; **legal counsel sign-off, named Grievance Officer, final Terms & Conditions, and Hindi statutory translation review remain `BLOCKED`**).
**Launch Gate Command:** `python3 -I -B integration/platform/launch_gate_check.py` (exits `1` / `LAUNCH_BLOCKED`).

## 1. Current Product-Side Privacy Controls (Implemented & Tested)

- Append-only purpose-bound consent ledger (`GET/POST /api/v1/consents`, `POST /api/v1/consents/{purpose}/withdraw`, idempotent, audited).
- Data Principal access/export (`POST /api/v1/me/export-requests`, `GET /api/v1/me/data-requests/{request_id}`).
- Erasure request with 7-day cooling-off + cancel (`POST /api/v1/me/erasure-requests`, `POST /api/v1/me/data-requests/{request_id}/cancel`) and `crypto_shred` + `VACUUM` verified in `sqlite_ops.py` (`test_sqlite_ops.py`).
- Retention parameters externalized in `docs/privacy/retention_params.json` (`8` yrs working papers / audit trail, `7` days cooling-off, `18` yrs min age).
- Breach response procedure drafted in `docs/privacy/BREACH_RESPONSE.md`.

## 2. Unresolved External Legal Issues Register (Requires Qualified Indian Counsel)

| Item | Current Repo Value | Legal Risk / Question for Counsel | Required Before Launch |
|---|---|---|---|
| Grievance Officer & Email | `grievance-placeholder@example.invalid` | Mandatory DPDP Act, 2023 s.13 / IT Rules contact missing (real name, Indian service address, active monitored mailbox). | Replace placeholder across `store.py`, `web/index.html`, `en.json`, `hi.json`, `PRIVACY_NOTICE.md`. |
| Terms & Conditions | `DRAFT_NOT_LAUNCHED` | Liability cap, synthetic-pilot disclaimer, refund/cancellation terms, dispute jurisdiction, intermediary disclosures. | Counsel-approved final Terms text & versioned acceptance timestamp at signup. |
| Privacy Notice (`2026-12-v1`) | `DRAFT - needs lawyer review` | Verify DPDP Act, 2023 + notified DPDP Rules notice specificity, itemised data categories, third-party processors, and Data Protection Board complaint link. | Lawyer sign-off + bilingual delivery (English + Schedule VIII languages as required). |
| Hindi Translation (`hi.json`) | `DRAFT_TRANSLATION` | Legal & tax terms (`निर्धारण वर्ष`, `विलंबित रिटर्न`, consent/erasure notices) require human legal/linguistic sign-off. | Certified Hindi review before removing `DRAFT_TRANSLATION`. |
| Retention Schedule | `8` vs `10` yrs (`NEEDS_VERIFICATION`) | Reconcile Income-tax reassessment windows (ss.149/153 / ITA 2025 equivalents), ICAI working-paper norms, and DPDP erasure obligation. | Counsel + CA sign-off on `docs/privacy/retention_params.json`. |
| Breach Notification SLAs | `NEEDS_VERIFICATION` | Confirm CERT-In 6-hour direction applicability and DPDP breach notification timing/content to DPB and Data Principals. | Counsel-approved incident-response playbook with named escalation owner. |
| Age Verification (`18+`) | `MEMORY_ONLY` param | Verify whether verifiable parental consent workflows are needed if minor accounts are ever permitted (or strict `18+` attestation). | Counsel decision & enforcement test. |

No Grievance Officer name, email, legal opinion, or Hindi approval has been fabricated.
