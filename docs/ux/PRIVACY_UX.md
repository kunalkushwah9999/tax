# Privacy UX Specification (`docs/ux/PRIVACY_UX.md`, `WP D11`)

## Controls Implemented in `autoca/web/`
- **Zero prefilled sensitive markup (`P5` / `F4`):** `in-dob`, `pf-pan`, `pf-ifsc`, `pf-acct`, `cli-pan`, `reg-name`, and `reg-email` render empty (`value=""`) with `autocomplete="off"` and `autocapitalize="off"`.
- **Server-masked display (`P3` / `D08-N1`):** auth banner and staff creation confirmation read `currentUser.email_masked` and `r.staff.email_masked` from `WP C17` server responses instead of raw emails.
- **P4 Reveal hygiene:** all password-masked sensitive fields auto-hide after `30 s`, on tab change (`switchTab`), on `visibilitychange` (tab hidden), on `pagehide`, and on `logout` (`hideAllRevealedSecrets()`).
- **Simple Mode route guard (`WP D09`):** `PRO_ONLY_TABS` (`optimizer`, `planners`, `ais`, `notice`, `gst`, `firm`) are blocked in JS inside `switchTab()` while Simple Mode is active (not CSS-only), leaving 3 clean primary destinations (`Tax Studio`, `Smart Import`, `Saved & Account`).
- **Whole-rupee hero (`WP D10` / `F3`):** `formatInrWhole()` displays whole rupees on the hero headline and KPI tiles while preserving exact `.00` paise inside expandable workings.
- **Zero browser persistence:** static and regression tests enforce zero `localStorage`, `sessionStorage`, `indexedDB`, `document.cookie`, and `.innerHTML` use.
- **Privacy Mode:** `Hide ₹` blurs sensitive rupee figures in memory only (`privacy-hidden` class).

## Remaining Follow-Ups (`WP D10`/`D12`/`D15`)
- Port full 7-step `Haan / Nahi / Pata nahi` guided stepper (`web/messages/{en,hi}.json`) into `autoca/web/` (`WP D10`).
- Wire `POST /api/v2/reveal` password step-up modal for client list `Show` action once client rows expose reveal buttons (`WP D12`/`D04`).
- Full interactive Playwright/CDP click-through once a browser driver is available in CI (`WP D15`).
