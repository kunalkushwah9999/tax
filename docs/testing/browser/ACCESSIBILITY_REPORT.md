# Accessibility Report (`docs/testing/browser/ACCESSIBILITY_REPORT.md`)

**Date:** `2026-12-24`  
**Method:** Live DOM semantics, landmark/heading/ID/label audit, and keyboard checks (`Enter`, `Space`, `Escape`, skip-link) in Chromium `156`.

## 1. Automated DOM Audit Results
| Metric | AutoCA (`8795`) | Slice 1 (`8790`, post-fix) | Sealed `8788` (read-only) |
|---|---|---|---|
| `lang` attribute | `en` | `en` | `en` |
| Skip link (`a.skip-link`) | `true` | `true` | Not checked |
| `<h1>` count | `1` | `1` | `4` (hidden views; sealed) |
| `<main>` count | `1` | `1` | `2` (hidden view; sealed) |
| Duplicate IDs | `0` (`[]`) | `0` (`[]`) | `0` (`[]`) |
| Buttons without accessible name | `0` (`71` total) | `0` (`57` total) | Not mutated |
| Form fields without label/`aria-label` | `0` (`166` total) | **`0`** (`57` total; was `6`!) | `0` (`23` total) |
| Images missing `alt` | `0` | `0` | — |

## 2. Issue Found & Fixed (`BUG-P33-03` — Medium)
- **Defect:** Dynamically added Wizard rows in Slice 1 `web/src/main.js` (`makeEmployerRow` & `makeHpRow`) lacked `id` and `<label for="...">` associations (`6` unlabeled inputs per Employer row).
- **Fix:** Added incrementing `dynRowSeq` generating unique IDs (`wiz-emp-{n}-*`, `wiz-hp-{n}-*`) and matching `l.htmlFor = fid` / `tl.htmlFor = tid`. Locked with `autoca/tests/test_p33_browser_fixes.py`. Re-verified in Chromium (`unlabeled_fields: []`).

## 3. Keyboard Checks Verified
- AutoCA `#lang-btn`: `Enter` switches to Hindi (`स्मार्ट`), `Space` switches back to English (`Smart Import`).
- Slice 1 Archive confirm: `Escape` hides `#wiz-archive-confirm-btn` cleanly (`before=True`, `after=False`).

## 4. Not Tested / Outstanding
- Screen reader live narration (NVDA/Orca/VoiceOver) and full WCAG AA contrast-ratio scan via axe-core (`NOT_RUN` — axe/screen-reader absent locally).
- Sealed `8788` `h1_count: 4` and `main_count: 2` remain intentionally untouched to preserve tree SHA-1 `d7a3622e...`.
