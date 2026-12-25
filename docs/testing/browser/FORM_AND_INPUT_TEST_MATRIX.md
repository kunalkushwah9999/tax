# Form & Input Test Matrix (`docs/testing/browser/FORM_AND_INPUT_TEST_MATRIX.md`)

**Date:** `2026-12-24`  
**Executed Automated Input/Boundary/A11y Checks:** AutoCA **`26/26` PASS**, Slice 1 **`10/10` PASS** (post-fixes).

## 1. AutoCA Studio & Module Input Matrix
| Field / Test Case | Input | Expected | Actual | Status |
|---|---|---|---|---|
| `in-sal-gross` negative | `-100.00` | Reject `422` error | Error displayed, no fake calc | `PASS` |
| `in-sal-gross` `NaN` / `abc` / `Infinity` | `NaN` / `abc` / `Infinity` | Reject `422` error | Error displayed | `PASS` |
| `in-sal-gross` excess decimals | `1200000.1234` | Reject `422` error | Error displayed | `PASS` |
| `in-sal-gross` zero & thresholds | `0.00`, `1275000.00`, `5000000.00`, `90000000.00` | Valid `₹` compute | Computed cleanly | `PASS` |
| `in-label` XSS probe | `<img src=x onerror=window.__xss=1>` | Escaped, `window.__xss` unset | `xss_triggered=false` | `PASS` |
| `in-label` SQLi / Hindi+emoji / 500 chars | `' OR 1=1; --`, `वेतन आय 2025-26 🧾`, `A*500` | Stored/rendered safely | Rendered cleanly | `PASS` |
| `in-dob` invalid vs leap | `2025-02-29` vs `2024-02-29` | Invalid rejected; leap accepted | Matches expected | `PASS` |
| `itru-months` out of bounds | `60` | Marked ineligible (`>48` mo) | Rejected/ineligible | `PASS` |
| `not-demand` Indian comma `>= ₹2L` | `5,00,000.00` | Escalate `MANDATORY_CA` | `MANDATORY_CA` shown | `PASS` |
| `gst-in-val` default Mod-36 | `29ABCDE1234F1ZW` (fixed in `BUG-P33-01`) | `VALID GSTIN` | `VALID GSTIN` (was `INVALID` for `...F1Z5`!) | `PASS` |
| `reg-pass` short password | `short` | Reject registration | Rejected cleanly | `PASS` |
| `cli-name` formula injection | `=SUM(1+1)` | Reject `422` | Not added to clients list | `PASS` |
| Phase 29/30 JSON textareas | `{bad json`, empty `""`, valid JSON | Error shown + `withButtonLock` unlocks | All `5` tools recovered (`disabled=None`) | `PASS` |

## 2. Slice 1 (`8790`) Quick Calc & Importer Matrix
| Field / Test Case | Input | Expected | Actual | Status |
|---|---|---|---|---|
| `qc-salary` negative / `NaN` / `abc` / `1500000.123` | Invalid values | Reject `422` | Exact message: non-negative, at most 2 decimals | `PASS` |
| `qc-dob` invalid calendar date | `2025-02-29` | Reject `422` | `VALIDATION_FAILED: invalid calendar date` | `PASS` |
| `imp-text` CSV formula injection | `gross_salary,=SUM(1+1)` | Reject preview | `Unsafe spreadsheet formula prefix rejected` | `PASS` |
| `imp-text` valid preview -> discard -> confirm | `1450000.00`, TDS `85000.00` | Manual confirm required | Preview, discard, re-preview & confirm `PASS` | `PASS` |

## 3. Not Exhaustively Combined in Browser
- Full Cartesian pairwise matrix across all `166` AutoCA fields would require tens of thousands of browser submits; combinatorial backend coverage is supplied by `audit_tax_domains_p24.py` (`1,650`), `simulate_1950_cases.py` (`1,950`), `audit_golden_itr_complex_p29.py` (`600`), and `run_extreme_15_categories_p32.py` (`15`).
