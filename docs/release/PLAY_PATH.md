# Android / Play Store Path & PWA Analysis (`docs/release/PLAY_PATH.md`, WP D16)

> Status: `NOT_IMPLEMENTED` native Android project. Current mobile delivery is responsive web (`autoca/web/` + `web/`) only.

| Option | Effort | Store / Policy Requirements | Privacy / Offline Rule |
|---|---|---|---|
| **Responsive Web + PWA (shell only)** | Low | Zero Play Store fee/review | Service worker caches **static shell only** — **NEVER** caches `/api/*` responses with personal data (`P5`) |
| Trusted Web Activity (TWA) | Medium | Play Console account, Digital Asset Links, API 36 target (`2026-08-31`), legal review (`H-4`) | Same origin; no tracking SDKs |
| Thin Native Shell / Compose | High | Full Android CI, Play signing, privacy nutrition labels | Requires founder approval (`H-10`) |

Forbidden store listing claims while `0/30` golden & `0/12` ITR CA approvals remain: "CA-approved", "guaranteed accuracy", "e-file directly", "zero tax errors".
