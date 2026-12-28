# UX Audit — `autoca/web` vs `web/` (`WP D08`)

Status: `DRAFT_UNAPPROVED` (`0/30` golden & `0/12` ITR CA sign-offs; screenshots captured with synthetic data only in git-ignored scratch folder `d08_shots/`).

## Environment & Method
- Browser: `/usr/bin/chromium` `156.0.8078.149` (`--headless=new --disable-gpu --no-sandbox`)
- Viewports: `360x800` (phone), `768x1024` (tablet), `1366x768` (laptop)
- Live servers: `autoca/backend/server.py --port 8897 --insecure-local-cookies` (`autoca/web`: `84,164` / `187,112` / `350,201` B PNGs; DOM `93,571` chars) and `integration/platform/server.py --port 8898` (`web/`: `64,587` / `120,936` / `120,121` B PNGs; DOM `32,965` chars).
- Code scan across `autoca/web/src/` (`2,918` JS + `1,011` HTML lines) and `web/src/` (`2,385` JS + `486` HTML lines): **0** matches for `localStorage`, `sessionStorage`, `indexedDB`, `document.cookie`, or `.innerHTML`.

## U1-U12 Side-by-Side Scorecard

| Rule | Criterion | `autoca/web` (`LowTax`) | `web/` (`TaxDesk Workbench`) | Evidence |
|---|---|---|---|---|
| U1 | Clean first screen, <=5 destinations | **FAIL** (9 tabs, 6 header controls) | **PARTIAL** (7 tabs, 2 header controls) | `autoca_1366x768.png`, `platform_web_1366x768.png` |
| U2 | Plain language (no dev jargon) | **FAIL** (`ITA_1961 · 80us`, `AUTO_SOLVED`, `0.001% CA Escalation Router`) | **PARTIAL** (`SC01`, `R16`, `ROR` exposed in labels) | `autoca/web/src/render.js:222`, `index.html:846,860`, `web/index.html:50` |
| U3 | Whole rupees primary, paise secondary | **FAIL** (`.00` everywhere) | **FAIL** (`.00` in inputs/results) | `autoca_1366x768.png`, `platform_web_1366x768.png` |
| U4 | Haan / Nahi / Pata nahi gates | **FAIL** (not present yet) | **PASS** (full EN+HI tri-state intake) | `web/messages/en.json:68-96`, `web/messages/hi.json:68-96` |
| U5 | Result headline + why + next step | **PASS** (strong hero card) | **PARTIAL** (dense table) | `autoca_1366x768.png` (`NEW saves Rs 59,020.00`) |
| U6 | Mobile usability (`360x800`) | **PARTIAL** (horizontal tab strip) | **PARTIAL** (wraps vertically, plain inputs) | `autoca_360x800.png`, `platform_web_360x800.png` |
| U7 | Privacy switch & masked inputs | **PASS** (`Hide Rs`, password-masked PAN/IFSC/DOB) | **PARTIAL** (no `Hide Rs` toggle) | `autoca/web/index.html:34,186,770,777,816` |
| U8 | No prefilled sensitive values in HTML | **FAIL** (`in-dob`, `pf-pan`, `pf-ifsc`, `cli-pan`) | **PARTIAL** (`qc-dob` prefilled `1995-06-15`) | `autoca/web/index.html:186,770,777,816`, `web/index.html:61` |
| U9 | Zero browser storage / XSS sinks | **PASS** | **PASS** | static grep: 0 hits in both |
| U10 | Honest DRAFT status & zero fake claims | **PARTIAL** (banner good; `READY_FOR_FILING` enum in `render_v3.js:172`) | **PASS** (strict `0/30` & `0/12` banner) | `autoca/web/src/render_v3.js:172`, `web/index.html:12` |
| U11 | English + Hindi parity | **PARTIAL** (`i18n.js` partial labels) | **PASS** (`messages/en.json` & `hi.json`) | `autoca/web/src/i18n.js`, `web/messages/` |
| U12 | Quick-check task simplicity (taps/fields) | **PASS** (3 numbers + 1 button) | **PARTIAL** (11 fields visible at once) | `autoca_1366x768.png` vs `platform_web_1366x768.png` |

## Verification of `7.7` Findings (`F1`-`F5`) & New Defects

- **F1 CONFIRMED**: `9` top-level tabs and `6` header controls (`Hide Rs`, `Simple | CA Pro`, `FY 2025-26`, `ITA_1961 · 80us`, `Demo Mode`, `Hindi (Draft)`).
- **F2 CONFIRMED**: `ITA_1961 · 80us` chip in header; `0.001% CA Escalation Router` (`render.js:222`); `AUTO_SOLVED` (`index.html:846,860`); `Exact FY2025-26 (ITA_1961) comparison across all heads, surcharge & cess.`; unexplained `ITR-1 (Sahaj)` badge.
- **F3 CONFIRMED**: `.00` paise rendered on every primary KPI figure.
- **F4 CONFIRMED**: `in-dob` (`186`), `pf-pan` (`770`), `pf-ifsc` (`777`), `cli-pan` (`816`) hold synthetic defaults directly inside DOM markup, and initial load runs the Bengaluru `18L` demo profile.
- **F5 EXTENDED (New Defects)**:
  - `D08-N1` (High, `WP D11`): `autoca/web/src/app.js:831` reads `currentUser.email` and `app.js:1570` reads `r.staff.email` — **`WP C17`** now returns `email_masked` only.
  - `D08-N2` (High, `WP E08`/`D11`): `render_v3.js:172` and `index.html:846,860` expose `READY_FOR_FILING` and `AUTO_SOLVED` status labels.
  - `D08-N3` (Medium, `WP D09`): `autoca/web` has no `<=5`-destination mobile bottom nav or Pro-route code guard (Simple vs Pro toggles CSS class `easy-mode` only).
  - `D08-N4` (Low, `WP D14`): `autoca/web` quick-check hero uses blue gradient with crisp contrast; keep palette and card hierarchy while removing developer badges.

## What to Keep
- `autoca/web`: clean blue/slate palette, 4 persona quick-check cards, single primary action (`Check My Tax`), `Hide Rs` privacy toggle, `Simple | CA Pro` switch, skip link, strict CSP, zero storage, zero `.innerHTML`, `BigInt` paise formatting.
- `web/`: `Haan / Nahi / Pata nahi` intake logic (`messages/{en,hi}.json`), honest `0/30` & `0/12` copy, `check_web.py` and `node_tests` regression gates.
