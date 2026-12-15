# Data Retention Schedule (Parameterized, ADR-011)

**Status: DRAFT - needs lawyer review.**

No hardcoded statutory retention duration exists inside application code; all thresholds read from `docs/privacy/retention_params.json` and `app/config/params.json`.

| Record Category | Default Parameter | Alternative (ADR-011) | Status / Citation |
|---|---|---|---|
| Client working papers & CA firm returns | `8` years (`retention.client_working_papers_years`) | `10` years | `NEEDS_VERIFICATION` — Income-tax reassessment window (ss.149/153) & ICAI/DPDP overlap |
| Individual draft returns (inactive account) | `3` years (product policy default) | Configurable upon erasure request | Subject to user `POST /api/v1/me/erasure-requests` |
| Security & tenant `audit_events` hash chain | `8` years (`retention.audit_trail_years`) | `10` years | Non-PII field-count metadata only |
| Idempotency replay ledger (`idempotency_keys`) | `24` hours (`idempotency.ttl_hours`) | Fixed operational TTL | Purged automatically after expiry |
| Expired sessions (`sessions`) | `168` hours / `12` hours max | Fixed security TTL | Revoked tokens swept periodically |
