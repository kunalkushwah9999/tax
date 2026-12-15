# GAPS - TaxDesk Web UI (`web/`)

1. **[H] Independent Legal/Translation Review Pending:** `web/messages/hi.json` is marked `DRAFT_TRANSLATION` and needs human Hindi statutory terminology review.
2. **[H] Unapproved Calculations:** Every rendered result permanently carries `DRAFT - not reviewed by a CA - not for filing` and all `claims.*` strictly `false`.
3. **[M] Offline Document Byte Upload:** Per `app/api/openapi.json` M1 scope, `/returns/{id}/documents` tracks metadata only; binary document upload UI waits for M2.
4. **[L] Firm Staff & Client Bulk CSV UI:** API endpoints (`/api/v1/clients`, `/api/v1/staff`, `/api/v1/client-imports`) are active in `integration/platform/`, while the M1 web UI focuses on individual preparation (`SC01..SC09`).
