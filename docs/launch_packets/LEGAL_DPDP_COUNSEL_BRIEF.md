# Legal, DPDP Act 2023 & Hindi Review Brief (`H-4` / `H-7` / `CMP-21`)

> Share with qualified Indian legal counsel and native Hindi reviewer before removing `DRAFT_NOT_LAUNCHED`.

## Items Requiring Legal Sign-Off
1. **Terms of Service & Disclaimer:** Replace `DRAFT_NOT_LAUNCHED` wording; state liability limits, draft vs licensed filing boundaries, refund/cancellation rules.
2. **Privacy Notice & Data Retention (DPDP Act 2023):** Verify consent wording, data region (India OCI Mumbai/Hyderabad), retention periods, minor-data guardrails, and crypto-shredding erasure disclosures (`DPDP Export` / `Erase Account`).
3. **Grievance Officer Appointment:** Replace `grievance-placeholder@example.invalid` in `integration/platform/store.py`, `web/index.html`, `web/site/index.html`, `docs/privacy/`, and `/etc/autoca/autoca.env` (`GRIEVANCE_EMAIL`).
4. **Breach Notification SOP:** Confirm statutory CERT-In / DPDP reporting timelines in `docs/architecture/DISASTER_RECOVERY.md`.
5. **Hindi Translation (`H-7`):** Review `web/messages/hi.json` and `autoca/web/src/i18n.js` (`DRAFT_TRANSLATION`) for accurate financial/tax wording.
6. **Brand Clearance (`H-15`):** Attach `docs/release/BRAND_CLEARANCE_BRIEF_REDUCETAXPE.md` (`reducetax.in` conflict check).

## Automated Verification After Updates
```bash
python3 -I -B integration/platform/launch_gate_check.py
```
