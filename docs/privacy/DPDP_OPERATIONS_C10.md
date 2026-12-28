# DPDP & Privacy Operations Matrix (`docs/privacy/DPDP_OPERATIONS_C10.md`, WP C10)

> **DRAFT - needs lawyer review** (`SL1-12` / `H-4`). No regulator approval claimed; breach-notification clocks remain `SECONDARY_SOURCE` until counsel verifies.

| Obligation / Right | Code / Artifact | Test Evidence | Status |
|---|---|---|---|
| Consent log (grant / withdraw) | `consent_events` table + `/api/v1/consents` | `integration/platform/test_platform.py` | `DRAFT` |
| Export my data | `/api/v1/me/export-requests` | `integration/platform/test_platform.py` | `DRAFT` |
| Erase my data (with legal-hold note) | `/api/v1/me/erasure-requests` + `shred_tenant_keys` | `test_sqlite_ops.py` | `DRAFT` |
| Retention schedule & sweeper sim | `rulepacks/PRIVACY_DPDP/` v003 + `retention_params.json` | `test_retention_sim.py` (`44/44 OK`) | `DRAFT` |
| Privacy facts on UI (no local storage) | `#privacy-facts-card` (`D13`) | `test_d15_browser_dom_sentinels.py` | `DRAFT` |
| Fiduciary vs processor (CA firm) | `rulepacks/PRIVACY_DPDP/` + `docs/research/LEGAL_BRIEF.md` | Needs lawyer review (`H-4`, `G16`) | `BLOCKED_COUNSEL` |
| Grievance officer email | `grievance-placeholder@example.invalid` | Must be replaced before launch (`SL1-12`) | `BLOCKED_FOUNDER` |
| Hindi privacy / notice text | `hi.json` (`DRAFT_TRANSLATION`) | Needs human translator (`H-7`) | `BLOCKED_H7` |
| LLM outbound redaction | `services/assist/service.py` (OFF by default) | `services/assist/test_service.py` | `DRAFT` |
| Breach playbook & CERT-In clocks | `docs/privacy/BREACH_RESPONSE.md` (`SECONDARY_SOURCE`) | Needs lawyer review (`G11`) | `BLOCKED_COUNSEL` |
