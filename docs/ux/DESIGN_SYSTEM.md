# TaxDesk / LowTax Design System (`docs/ux/DESIGN_SYSTEM.md`, `WP D14`)

Source of truth: `autoca/web/styles/app.css` (zero external CSS/fonts, strict CSP `style-src 'self'`).

## Tokens
- **Palette:** `--bg` (`#f3f6fb`), `--surface` (`#ffffff`), `--ink` (`#0f172a`), `--muted` (`#4b5c73`), `--brand` (`#1d4ed8`), `--brand-dark` (`#1e295b`), `--save` (`#059669`), `--warn-bg` (`#fffbeb` / `#92400e`), `--risk-bg` (`#fef2f2` / `#991b1b`).
- **Radii & Elevation:** `--radius-lg` (`18px`), `--radius` (`14px`), `--radius-sm` (`10px`), `--shadow`, `--shadow-hero`.
- **Typography:** system UI sans stack (`15px` base, `1.5` line height) + system mono (`--mono`) for PAN masks and audit IDs.
- **Accessibility & Motion:** `:focus-visible` `3px` amber outline, `@media (prefers-reduced-motion: reduce)` honored, `44px` minimum primary touch targets on mobile (`360px` single-column).
- **Components:** `.card`, `.btn` (`.btn-primary`, `.btn-secondary`, `.btn-danger`, `.btn-ghost`), `.pill` (`.pill-mint`, `.pill-info`, `.pill-risk`), `.doc-review-gate`, `.reveal-modal`, `.privacy-facts-grid`.
- **Bilingual Parity:** all labels live in `autoca/web/src/i18n.js` (`en` + `hi`, `hi` stays `DRAFT_TRANSLATION`).
