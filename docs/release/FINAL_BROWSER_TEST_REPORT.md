# Final Cross-Browser, Responsive & Accessibility Report (Phase 26)

**Browsers Executed:**
- **Chromium `156.0.8078.149`** (+ `ChromeDriver 156.0.8078.149`) — **`PASS`**
- **Mozilla Firefox `153.8.0esr`** (+ `/usr/bin/geckodriver`) — **`PASS`**
- **WebKit / Safari** — **`NOT_RUN`** (unavailable on Linux host)

## Automated Checks Executed

1. **Slice 1 (`web/`):** `web/tests/browser_e2e_slice1.py` **`1/1` OK** (`17.064s`), `web/tests` **`2/2` OK**.
2. **AutoCA (`autoca/web/`):** `autoca/tests/browser_qa.py --url http://127.0.0.1:8795` **`32/32` OK** (`zero_console_csp_errors: true`, `zero_external_requests: true`).
3. **Phase 26 Full Certification (`autoca/tests/certify_release_p26.py`):**
   - **All 9 AutoCA tabs visited:** `studio`, `import`, `optimizer`, `planners`, `ais`, `notice`, `gst`, `firm`, `vault` — **9/9 PASS**, `0` severe console errors.
   - **Interactive studio controls:** `#btn-dual-verify` (`independent_ca_approved=false`), `#btn-run-dag` (`15 nodes`), `#btn-load-rules` (`Production-eligible: 0`) — verified in **both Chromium `156` and Firefox `153.8.0esr`**.
   - **Journey A session persistence:** Registered synthetic account (`cert.browser@example.invalid`), reloaded page (`d.refresh()`), verified session remained active — **`session_persisted_on_reload: true`**. (Note: initial run caught prefilled `value="founder@example.invalid"` concatenating cleanly into `422 INVALID_EMAIL`, confirming strict server validation.)
   - **Accessibility audit (Chromium DOM):** `mains: 1`, `h1s: 1` (promoted from `<div>` during Phase 26!), `dupIds: []`, `noNameBtns: []`. Added explicit `aria-label` on `imp-f16-text`, `imp-bank-text`, `notice-draft-preview`, and task status `<select>`.

## Responsive Viewport Matrix (`overflow_px = scrollWidth - clientWidth`)

| Viewport | Size | Browser | Overflow | Screenshot Artifact |
| --- | --- | --- | ---: | --- |
| `mobile_sm` | `320×568` | Chromium `156` | `0 px` | `release_shots/p26_chrome_mobile_sm.png` |
| `mobile_std` | `390×844` | Chromium `156` | `0 px` | `release_shots/p26_chrome_mobile_std.png` |
| `mobile_lg` | `430×932` | Chromium `156` | `0 px` | — |
| `tablet` | `768×1024` | Chromium `156` | `0 px` | `release_shots/p26_chrome_tablet.png` |
| `desktop` | `1280×800` | Chromium `156` | `0 px` | `release_shots/p26_chrome_studio.png` (+ `import`, `gst`, `firm`, `vault`) |
| `wide` | `1920×1080` | Chromium `156` | `0 px` | `release_shots/p26_chrome_wide.png` |
| `mobile_std` | `390×844` | Firefox `153.8.0esr` | `0 px` | `release_shots/p26_firefox_gst.png` (`1280×800` shot) |

*(Screenshots stored outside repo under the conversation artifact `release_shots/` folder to keep git free of binary PNGs.)*

## Visual Inspection Notes

- `p26_chrome_studio.png` & `p26_firefox_gst.png` inspected visually: promoted `<h1>` **AutoCA** renders crisply with zero layout shift; `DRAFT — CALCULATED_UNAPPROVED` banner visible above fold.
- **Minor Low cosmetic observation (Firefox `1280×800`):** 9th tab (`Saved & Account`) wraps onto a second horizontal tab row in Firefox due to slightly wider default Linux font metrics (`0 px` horizontal overflow, fully clickable).
