# Responsive & Cross-Browser Report (`docs/testing/browser/RESPONSIVE_BROWSER_REPORT.md`)

**Date:** `2026-12-24`  
**Apps:** `8788` (Sealed Java `5.5.0`), `8790` (Slice 1), `8795` (AutoCA)  
**Engines:** Chromium `156.0.8078.149` (`PASS`), Firefox `153.8.0esr` (`PASS`), WebKit/Safari (`NOT_RUN` — unavailable on Linux host)

## 1. Chromium `156` — 11 Viewports × 3 Apps (`33/33` `0 px` Overflow)
| Viewport | Orientation | `8788` Sealed (`clientW` / `overflow`) | `8790` Slice 1 (`clientW` / `overflow`) | `8795` AutoCA (`clientW` / `overflow`) |
|---|---|---|---|---|
| `320 × 568` | Portrait | `305` / `0 px` | `305` / `0 px` | `305` / `0 px` |
| `360 × 640` | Portrait | `345` / `0 px` | `345` / `0 px` | `345` / `0 px` |
| `375 × 667` | Portrait | `360` / `0 px` | `360` / `0 px` | `360` / `0 px` |
| `390 × 844` | Portrait | `375` / `0 px` | `375` / `0 px` | `375` / `0 px` |
| `412 × 915` | Portrait | `397` / `0 px` | `397` / `0 px` | `397` / `0 px` |
| `768 × 1024` | Tablet | `753` / `0 px` | `753` / `0 px` | `753` / `0 px` |
| `1024 × 768` | Landscape | `1009` / `0 px` | `1009` / `0 px` | `1009` / `0 px` |
| `1366 × 768` | Laptop | `1351` / `0 px` | `1351` / `0 px` | `1351` / `0 px` |
| `1440 × 900` | Desktop | `1425` / `0 px` | `1425` / `0 px` | `1425` / `0 px` |
| `1920 × 1080` | Wide | `1905` / `0 px` | `1920` / `0 px` | `1905` / `0 px` |
| `844 × 390` | Mobile Landscape | `829` / `0 px` | `829` / `0 px` | `829` / `0 px` |

## 2. Firefox `153.8.0esr` — 11 Requests × 3 Apps (`33/33` `0 px` Overflow)
- All `33/33` checks reported `overflow_px: 0` with `offenders: []`.
- **Honest headless limitation:** Desktop headless Firefox clamps `set_window_size(320..412, ...)` to minimum inner `clientWidth: 488px`. Sub-`488px` layout verification therefore relies on **Chromium `156`** above (where `320×568` visually inspected clean in `browser_p33_shots/ac_320x568.png`).
- **Firefox Interactive Smoke (`4/4 PASS`):** AutoCA `TY2026-27` (`ITA_2025`), GST Demo (`88A`), Hindi toggle (`स्मार्ट इम्पोर्ट`, single-row tabs in `ff_8795_gst_hi.png`), and Slice 1 Quick Calculator submit (`ff_8790_calc.png`).

## 3. Not Tested
- WebKit / Safari (`NOT_RUN`).
- Real physical iOS/Android hardware touch & virtual keyboard resizing (`NOT_RUN`).
