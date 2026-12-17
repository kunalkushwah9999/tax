# GAPS - TaxDesk Web UI (`web/`)

1. **[H] Independent Legal/Translation Review Pending:** `web/messages/hi.json` is marked `DRAFT_TRANSLATION` and needs human Hindi statutory terminology review.
2. **[H] Unapproved Calculations:** Every rendered result permanently carries `DRAFT - not reviewed by a CA - not for filing` and all `claims.*` strictly `false`.
3. **[M] Real Browser E2E Pending:** Z1 adds static and Node logic coverage only; SC01..SC09 real Chromium drives, screenshots, console/CSP/network assertions are scheduled for Z3.
4. **[M] Full Wizard Bilingual Surface:** main landmarks are translated, but several dynamically generated wizard/account/privacy strings remain English-first and need a careful Hindi pass in Z2.
5. **[M] Print and Deep Zoom Audit Pending:** Z2 still owes a print stylesheet for CA review packets and a manual 200 percent zoom plus 360px visual audit in a real browser.
6. **[L] Offline Document Byte Upload:** Per `app/api/openapi.json` M1 scope, `/returns/{id}/documents` tracks metadata only; binary document upload UI waits for M2.
7. **[L] Firm Staff & Client Bulk CSV UI:** API endpoints (`/api/v1/clients`, `/api/v1/staff`, `/api/v1/client-imports`) are active in `integration/platform/`, while the M1 web UI focuses on individual preparation (`SC01..SC09`).
8. **[L] Contrast Coverage Is Rule-Based:** focus colour and text contrast were manually reviewed and encoded in `web/tools/check_web.py`; no external accessibility scanner is used because the product CSP forbids third-party requests.
