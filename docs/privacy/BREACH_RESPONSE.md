# Personal Data Breach Response Procedure (Draft)

**Status: DRAFT - needs lawyer review.**

1. **Detection & Triage:** Freeze affected tenant via `POST /api/v1/ops/tenants/{tenant_id}/suspend` or rotate global session signing keys / revoke compromised sessions in SQL (`UPDATE sessions SET revoked_at = UTC_TIMESTAMP(3)`).
2. **Evidence Preservation:** Export intact `audit_events` hash chain + verify against external off-box anchor (`GET /api/v1/audit-events/verify?anchor=<hex>`).
3. **Key Rotation / Crypto Containment:** Rotate affected `tenant_keys` wrapped DEK if encrypted tenant blobs were exposed.
4. **Statutory Notification (`NEEDS_VERIFICATION`):** Escalate to legal counsel for CERT-In (6-hour technical reporting direction — `NEEDS_VERIFICATION`) and Data Protection Board / affected Data Principals notifications as legally mandated.
