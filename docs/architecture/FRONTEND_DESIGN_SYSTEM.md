# Frontend Design System — ReduceTaxPe (`autoca/web/`)

> Pure zero-dependency CSS custom properties + strict same-origin ES modules (zero CDN, zero trackers, CSP `default-src 'self'`).

## 1. Visual Identity & Tokens (`autoca/web/styles/app.css`)
- **Brand:** `ReduceTaxPe` — Royal Indigo (`#1d4ed8` / `#4f46e5`) gradient mark **`R`** (`icon.svg`, `favicon.ico`, `generate_pwa_icons.py`).
- **Dual-Mode Complexity:**
  - **Simple Mode (default):** Low cognitive load for ordinary taxpayers & dukaan-daars (`Quick Tax Check — 30 Seconds`, `Haan / Nahi / Pata nahi` tri-state check, `Auto Background Engine`).
  - **CA Pro Mode (`#mode-pro-btn`):** Unlocks all 9 tabs (`Tax Saver`, `Advance Tax & CTC`, `AIS/26AS Sync`, `Notice Doctor`, `GST & TDS`, `CA Firm Desk`).
- **Privacy UX:** Masked password-type inputs for PAN/IFSC/Account/DOB, `Hide ₹` privacy toggle, step-up 30s reveal modal (`Escape` / backdrop / `Enter` keyboard accessible), `0` `localStorage`/`sessionStorage`/JS-cookie keys.

## 2. Core Components & Patterns
- Reusable accordion cards, `.kpi-grid` / `.kpi-box`, `.alert-info` / `.alert-warn` / `.alert-ok` / `.alert-risk`, `.btn-primary` / `.btn-secondary` / `.btn-ghost` / `.btn-danger`, `.plan-box`, `role="status" aria-live="polite"` live announcements.
- **Accessibility & Responsive Verification:** `0` duplicate IDs, `0` missing `alt`, `0` buttons missing `type`, all checkboxes wrapped in `<label>`, skip link `#main-app`, verified at desktop `1366×900` and mobile `360×800` across **all 9 tabs + EN→HI toggle** (`overflow <= 4px`).
- **Bilingual EN/HI (`autoca/web/src/i18n.js`):** Strict EN/HI key parity enforced by automated tests (`DRAFT_TRANSLATION` pending `H-7` human linguist review).
