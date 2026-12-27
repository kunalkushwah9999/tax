# Design Brief for `WP D09`-`D14` (`docs/ux/BRIEF.md`)

## Navigation (Simple Mode Default)
- **Top bar (3 items max):** Brand mark + name, Language toggle (`EN` / `हिंदी`), Profile menu (`Privacy: Hide ₹`, `Mode: Simple / CA Pro`, `Sign in / Log out`).
- **Remove from header:** engine latency chip (`ITA_1961 · 80us`), `Demo Mode` pill, period dropdown (move period inside Check My Tax & Pro Details drawer).
- **Destinations (`<= 5`):** `Check my tax`, `My documents`, `My returns`, `Help`, `More`. Bottom bar on phones (`<= 768px`).

## Five Core Screens
1. **Check my tax:** Quick-check cards (fast path) + guided `Haan / Nahi / Pata nahi` stepper (`<= 7` steps), whole rupees on screen, paise in expandable workings, honest `DRAFT` status once.
2. **My documents:** Smart Import (Form 16 / AIS / Broker CSV / PDF) with unverified-until-confirmed review state.
3. **My returns:** Saved drafts vault, history, export behind step-up confirmation.
4. **Help:** Plain explanations, synthetic examples, `What we keep about you` privacy summary.
5. **More:** Pro/CA tools (`Tax Saver`, `Advance Tax & CTC`, `AIS / 26AS`, `Notice Doctor`, `GST & TDS`, `CA Firm Desk`, Engine & Verifier details) gated by Pro mode in JS state.

## Tone, Colour & Type
- **Tone:** calm, everyday English/Hindi ("Reduce extra tax. Pay only valid tax."); no jargon (`SC01`, `AUTO_SOLVED`, `80us`, `ROR` hidden in Pro details).
- **Palette:** keep `autoca/web` crisp royal blue (`#1d4ed8`), soft slate background, emerald positive savings tint, amber `DRAFT` strip.
- **Numbers:** Indian grouping (`₹12,75,000`), whole rupees in headlines/cards, exact `.00` paise inside expandable workings only.
- **Privacy defaults:** blank sensitive inputs (`autocomplete="off"`), server-masked display (`******234F`, `p***@example.invalid`), `Show` reveal (`30s` timer, step-up, auto-hide), zero browser storage, zero demo prefill in real forms.
