# Microcopy & Plain-Language Guide (`docs/ux/MICROCOPY.md`, `WP D10` / `D14`)

- **Honest status words (`H1`):** always show `DRAFT preview · Not CA-reviewed or filed yet`; never write `verified`, `approved`, `guaranteed`, or `filing-ready`.
- **Whole rupees first:** hero headlines and KPI tiles use `formatInrWhole()` (`₹1,62,030`); exact `.00` paise appear only inside expandable workings.
- **Tri-state intake (`H15`):** `Haan` (confirmed yes), `Nahi` (confirmed no), `Pata nahi` (unknown -> renders `NEEDS_INFO` missing-docs checklist; NEVER assumed zero).
- **Belated guard (`H8`):** when `recommendation_suppressed` or `BELATED` is active, hide regime-savings wording and display `triBelatedNote`.
- **Bilingual parity (`EN` / `HI`):** every new key in `autoca/web/src/i18n.js` exists in both `en` and `hi` (`DRAFT_TRANSLATION`, enforced by `test_p41_easy_mode.py`).
