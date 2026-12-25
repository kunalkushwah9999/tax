# Visual Regression Report (`docs/testing/browser/VISUAL_REGRESSION_REPORT.md`)

**Date:** `2026-12-24`  
**Screenshots Stored Outside Repo:** `browser_p33_shots/` (artifact directory; synthetic data only, zero real PANs/PII).

## 1. Screenshots Visually Inspected in Phase 33
| Artifact | App / Engine / Viewport | Visual Result | Notes |
|---|---|---|---|
| `ac_01_studio.png` | AutoCA / Chromium `1440×900` | `PASS` | Single-row 9 tabs, hero card `NEW saves ₹59,020.00`, crisp bar chart, draft banner clear |
| `ac_04_gst.png` | AutoCA / Chromium `1440×900` | `PASS` | TDS/TCS cards + 3-col `GSTR-9` / `INV-01` / `Pre-FVU` cards aligned, no clipping |
| `ac_320x568.png` | AutoCA / Chromium `320×568` | `PASS` | `0 px` horizontal overflow (`305 == 305`), header/tabs wrap cleanly |
| `ff_8795_gst_hi.png` | AutoCA / Firefox `1280×800` | `PASS` | Hindi single-row tabs, `TY 2026-27 (ITA 2025)`, `VALID GSTIN` (`29ABCDE1234F1ZW`) |
| `ff_8790_calc.png` | Slice 1 / Firefox `1280×800` | `PASS` | Clean `SC02` regime comparison table (`NEW 103740.00` vs `OLD 196560.00`) |
| `sl_01_calc.png` | Slice 1 / Chromium `1440×900` | `PASS` | Clean single-row 7 nav buttons, crisp form spacing |
| `sl_02_whatif.png` | Slice 1 / Chromium `1440×900` | `PASS` | Exact `"Suggestion only, not professional advice"` banner visible |
| `sl_03_wizard.png` | Slice 1 / Chromium `1440×900` | `PASS` (minor note) | Saved returns & history buttons clean; `Metro city` checkbox sits close to `Remove Employer` (Low cosmetic note, no overlap/overflow) |
| `sl_04_admin.png` | Slice 1 / Chromium `1440×900` | `PASS` | `PLATFORM_OPS` KPI cards (`v2`, `Live Payments: false`, `5xx: 0`) crisp |
| `s8788_01_home.png` | Sealed `8788` / Chromium `1440×900` | `PASS` | Landing page hero & illustration crisp, zero clipping |

## 2. Minor Cosmetic Observations (Non-Blocking)
- **Low (`sl_03_wizard.png`):** Add slight horizontal gap / block margin between `Metro city` checkbox label and `Remove Employer` button in a future polish pass.
- **Low (`autoca/web/index.html`):** `<title>` / footer still reference `AutoCA v9` while backend is Phase 33 — keep version label aligned on next UI copy pass.
- Pixel-diff automated baseline comparison tool (e.g., Playwright `toHaveScreenshot` / Percy) was not run (`NOT_RUN`).
