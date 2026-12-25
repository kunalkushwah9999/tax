# Final Browser Regression Report (`docs/testing/FINAL_BROWSER_REGRESSION.md`)

**Date:** `2026-12-24`  
**Branch:** `feat/blocker-closure-b1-b7` (Phase 32, uncommitted draft over `b2c5706`)  
**Target Server:** `http://127.0.0.1:8795/` (AutoCA Phase 32; `http://127.0.0.1:8788/` sealed `5.5.0` and `http://127.0.0.1:8790/` Slice 1 verified `HTTP 200`)

## 1. Current-Session Browser Execution (Phase 32)
| Test | Engine | Result | Evidence |
|---|---|---|---|
| `autoca/tests/browser_qa.py` | Chromium `156.0.8078.149` (headless) | `PASS` (`32/32`) | Zero console errors, zero CSP violations, zero external network requests |
| Phase 32 live UI sweep (Import, GST, Tax Saver tabs) | Chromium `156.0.8078.149` | `PASS` (`FINAL_P32_BROWSER_OK`) | Verified `withButtonLock` anti-double-click guard + error recovery on malformed JSON (`{bad json` restores button in `finally`); `SEVERE: []`; horizontal overflow `OV_1280: -15`, `OV_390: -15` (`0 px` overflow at both `1280x800` and `390x844`) |
| Screenshot inspection | Chromium `156.0.8078.149` | `PASS` (visually checked) | Artifact shots stored outside repo: `final_shots/p32_import_complex.png`, `final_shots/p32_gst_p29_tools.png`, `final_shots/p32_optimizer_advisor.png` |

## 2. Visual Checks Confirmed on Screenshots
- **Import tab (`p32_import_complex.png`):** Unified Complex Auto-Solver rendered `AUTO_SOLVED_WITH_FLAGS`, `Stages (7)`, `NEW Tax: ₹6,69,220.00`, `s.89(1) Relief: ₹31,200.00`, `s.54/54EC Exemp: ₹25,00,000.00`, `Loss Used: ₹45,000.00`, `ca_required=false`, `approved=false`, alongside Corporate Actions and Foreign RSU Rule 115 `TTBR` cards.
- **GST tab (`p32_gst_p29_tools.png`):** `TCS Calculator`, `GSTR-9 Annual Draft Summary`, `e-Invoice INV-01 v1.1 Validator`, and `TDS Pre-FVU Structural Check` cards rendered cleanly with explicit draft / unfiled notices and no clipping.
- **Tax Saver tab (`p32_optimizer_advisor.png`):** Optimizer recommendation cards and Phase 31 `Critical-Thinking Tax Advisor` header/buttons rendered cleanly with `Load Advisor Demo` and `Run Critical Check`.

## 3. Historical / Not-Rerun Browser Coverage
- **Firefox `153.8.0esr`:** Verified `PASS` (`0 px` overflow at `390px`) in **Phase 26** (`certify_release_p26.py`, artifact `release_shots/p26_firefox_gst.png`). Not re-executed during Phase 32.
- **WebKit / Safari:** `NOT_RUN` (unavailable on Linux host).
- **Real Mobile Devices (iOS/Android WebView):** `NOT_RUN` (viewport emulation only).
- **Slice 1 `web/tests/browser_e2e_slice1.py` (`8790`):** Verified `PASS` in Phase 25 (`1/1`); not re-executed in Phase 32 (Slice 1 UI files untouched since Phase 26).

## 4. Minor Open Notes
- Three minor UX hints inside sealed `taxdesk/` Java `5.5.0` (`8788`) remain intentionally untouched to preserve the sealed tree SHA-1 (`d7a3622e...`).
- Note for future UI copy pass: `autoca/web/` Tax Saver card header text includes marketing phrasing ("100% deterministic") from Phase 31; replace with factual "Rule-based deterministic engine (no LLM)" when next touching `autoca/web/index.html`.
