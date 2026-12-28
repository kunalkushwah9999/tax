# Phase 29 (+30/31) UI Browser Test Report (`docs/testing/browser/PHASE29_BROWSER_TEST_REPORT.md`)

**Date:** `2026-12-24`  
**Result:** **`15/15` PASS** in real Chromium `156` (valid, malformed JSON `{bad json` recovery, empty input, anti-double-click `withButtonLock`, and honest draft/unfiled flags).

| Panel | Valid Input Result | Malformed JSON Recovery | Empty Input | Honesty Flag Confirmed |
|---|---|---|---|---|
| **1. Corporate Actions** (`#btn-run-corp-act`) | `Lots: 2 · Adjusted Cost: ₹1,00,000.00` | Error shown, `disabled=None` | `lots and actions must be JSON arrays` | `approved=false` |
| **2. Foreign RSU / Rule 115 `TTBR`** (`#btn-run-rsu-ttbr`) | `Perq: ₹2,13,000.00 · Div: ₹16,400.00 · Form 67: true` | Error shown, `disabled=None` | `events must be a non-empty JSON array` | `live_fx=false` |
| **3. `GSTR-9` Annual Draft** (`#btn-run-gstr9`) | `Table 4 Taxable: ₹2,00,000.00 · Mismatch: true` | Error shown, `disabled=None` | Handled by `withButtonLock` `finally` | `gstn_filed=false` |
| **4. e-Invoice `INV-01 v1.1`** (`#btn-run-einvoice`) | `Valid: true · Errors: 0` | Error shown, `disabled=None` | Handled by `withButtonLock` `finally` | `irp_signed=false` |
| **5. TDS Pre-FVU Check** (`#btn-run-fvu`) | `Valid: true · Challan: ₹15,000.00 · Deductee: ₹15,000.00 · Warnings: 1` | Error shown, `disabled=None` | Handled by `withButtonLock` `finally` | `fvu_validated=false` |
| **Complex Auto-Solver (P30)** (`#btn-run-complex`) | `AUTO_SOLVED_WITH_FLAGS · Stages (7)` | Verified in P32 | Demo load button works | Double-click `disabled=None` |
| **Critical-Thinking Advisor (P31)** (`#btn-run-advisor`) | `Risk: 83/100 (CRITICAL, 4 flags) · 3yr Best: STAY_NEW_ALL_3Y` | Verified via `withButtonLock` | Demo load button works | `ai_llm_used=false` |

## Additional GST Default Check Fixed (`BUG-P33-01`)
- Phase 33 caught `#gst-in-val` default value `29ABCDE1234F1Z5` failing Mod-36 checksum when **Validate GSTIN** was clicked directly -> updated to `29ABCDE1234F1ZW` and locked with `autoca/tests/test_p33_browser_fixes.py`.

## External Disclaimer
- None of these panels contact GSTN, IRP, TRACES, Protean FVU, or CBDT servers. All outputs remain unfiled local preparation drafts.
