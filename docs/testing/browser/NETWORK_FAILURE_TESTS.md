# Network Failure & Recovery Tests (`docs/testing/browser/NETWORK_FAILURE_TESTS.md`)

**Date:** `2026-12-24`  
**Method:** Chromium `156` CDP `Network.emulateNetworkConditions` (`offline: true` -> reconnect) + rapid double-click tests.

## 1. Executed Scenarios
| App | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| **AutoCA (`8795`)** | Offline mode -> `#btn-compute` | Error message, no stuck disabled button, no fake calc | `Error: Failed to fetch`, `disabled=None` | `PASS` |
| **AutoCA (`8795`)** | Restore network -> `#btn-compute` | Clean recovery rendering `₹` result | Recovered cleanly | `PASS` |
| **AutoCA (`8795`)** | Double-click `#btn-run-complex` (`withButtonLock`) | No stuck lock or duplicate crash | Restored cleanly (`disabled=None`) | `PASS` |
| **AutoCA (`8795`)** | Unexpected console `SEVERE` errors (excl. intentional offline/4xx probes) | `0` | `0` (`[]`) | `PASS` |
| **Slice 1 (`8790`)** | Offline mode -> `#qc-submit-btn` | Error message, button unlocked | `Request could not be completed: Failed to fetch`, `disabled=None` | `PASS` |
| **Slice 1 (`8790`)** | Restore network -> `#qc-submit-btn` | Clean recovery rendering `Rs` result | Recovered cleanly | `PASS` |
| **Slice 1 (`8790`)** | Unexpected console `SEVERE` errors | `0` | `0` (`[]`) | `PASS` |

## 2. File Upload Edge Cases (`5/5` AutoCA, `3/3` Slice 1)
- AutoCA: Zero-byte CSV (no crash), Unicode filename `फ़ॉर्म16_bank.csv` (scanned `1` row `₹1200.00`), corrupt PDF (`%PDF-` magic header rejected cleanly), valid pasted Form 16 text (`MEDIUM, missing=9, human confirmation required`), A4 HTML / Draft ITR JSON / Comparison CSV exports downloaded.
- Slice 1: Formula-prefix CSV (`=SUM(1+1)`) rejected, preview -> discard -> preview -> confirm verified, HTML & JSON Blob exports downloaded.

## 3. Not Simulated in Browser CDP
- Mid-upload TCP RST packet drop, slow 3G DNS timeout races, and out-of-order multi-tab stale-response overwrites (`NOT_RUN` in browser; backend idempotency & ETag `If-Match` `412` covered in `integration/platform` `46/46`).
