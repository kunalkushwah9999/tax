# Interactive Control Inventory (`docs/testing/browser/INTERACTIVE_CONTROL_INVENTORY.md`)

**Date:** `2026-12-24`  
**Total Inventoried Buttons:** `157` across `3` apps (`71` AutoCA + `57` Slice 1 + `29` Sealed `8788`, incl. dynamic rows/presets).

## 1. Summary by Application
| App | Static + Dynamic Buttons | Unlabeled Buttons | Static + Dynamic Fields | Unlabeled Fields | Forms | File Inputs |
|---|---:|---:|---:|---:|---:|---:|
| **AutoCA (`8795`)** | `71` | `0` | `166` | `0` | `3` | `5` |
| **Slice 1 (`8790`)** | `57` (after Add Emp + Add HP) | `0` | `57` (after Add Emp + Add HP) | `0` (post-`BUG-P33-03` fix!) | `7` | `1` |
| **Sealed `8788`** | `29` | Not mutated (sealed) | `23` | `0` | `4` | `0` |

## 2. AutoCA (`8795`) — Key Button Groups Executed
- **Global & Navigation (`10`):** `#lang-btn` (tested mouse + Enter + Space), `9` tab buttons (`studio`, `import`, `optimizer`, `planners`, `ais`, `notice`, `gst`, `firm`, `vault`) — all `PASS`.
- **Tax Studio (`9` + dynamic personas):** `5` persona presets, `#btn-compute`, `#btn-save`, `#btn-export-preview`, `#btn-export-itr`, `#btn-export-csv`, `#btn-dual-verify`, `#btn-run-dag`, `#btn-load-rules`, `#btn-refresh-verifier` — all `PASS`.
- **Smart Import (`10`):** `#btn-demo-pnl`, `#btn-demo-fifo`, `#btn-parse-broker`, `#btn-parse-f16`, `#btn-parse-bank`, `#btn-extract-pdf`, `#btn-complex-demo`, `#btn-run-complex`, `#btn-run-corp-act`, `#btn-run-rsu-ttbr` — all `PASS` (`withButtonLock` verified on Phase 29/30 tools).
- **Tax Saver (`4`):** `#btn-run-sim`, `#btn-apply-sim`, `#btn-advisor-demo`, `#btn-run-advisor` — all `PASS`.
- **Planners (`2`):** `#btn-run-ctc`, `#btn-run-itru` — all `PASS`.
- **AIS (`3`):** `#btn-load-demo-ais`, `#btn-run-ais` (also exercised via `btn-load-demo-ais` + `btn-autofix-ais`), `#btn-autofix-ais`, `#btn-import-ais` — all `PASS`.
- **Notice Doctor (`2`):** `#btn-run-notice`, `#btn-draft-reply` — all `PASS`.
- **GST & TDS (`8`):** `#btn-val-gstin` (default fixed by `BUG-P33-01`!), `#btn-load-demo-gst`, `#btn-run-gst` (triggered by demo/submit), `#btn-run-tds`, `#btn-run-tcs`, `#btn-run-gstr9`, `#btn-run-einvoice`, `#btn-run-fvu` — all `PASS`.
- **CA Firm Desk (`9`):** `#btn-run-preflight`, `#btn-load-signoff`, `#btn-add-client`, `#btn-verify-audit`, `#btn-bulk-recompute`, `#btn-filter-clients`, `#btn-bulk-status`, `#btn-add-task`, `#btn-add-staff` — all `PASS`.
- **Vault & Account (`8`):** `#btn-register`, `#btn-login`, `#btn-logout` (`clearTenantDom()` fixed by `BUG-P33-02`!), `#btn-dpdp-export`, `#btn-dpdp-erase`, `#btn-refresh-vault`, `#btn-refresh-losses`, `#btn-add-loss` — all `PASS`.

## 3. Slice 1 (`8790`) — Key Button Groups Executed
- **Global (`8`):** `#lang-toggle-btn`, `7` nav buttons (`calc`, `wizard`, `whatif`, `account`, `privacy`, `pricing`, `admin`) — all `PASS`.
- **Quick Calc (`4`):** `#preset-dual-btn`, `#preset-belated-btn`, `#preset-scope-btn`, `#qc-submit-btn` — all `PASS`.
- **Wizard (`12` + `12` tri-buttons + dynamic row Remove):** `#wiz-load-returns-btn`, `#wiz-archive-btn`, `#wiz-archive-confirm-btn` (Escape cancel verified!), `#wiz-add-emp-btn`, `#wiz-add-hp-btn`, `Haan/Nahi/Pata nahi` buttons, `#imp-preview-btn`, `#imp-confirm-btn`, `#imp-clear-btn`, `#docs-save-btn`, `#wiz-run-btn`, `#wiz-export-html-btn`, `#wiz-export-json-btn` — all `PASS`.
- **What-If / Account / Privacy / Pricing / Admin (`18`):** `#wi-run-btn`, `#reg-submit-btn`, `#login-submit-btn`, `#auth-logout-btn`, `#totp-enroll-btn`, `#totp-verify-btn` (`browser_e2e_slice1.py`), `#pw-change-btn` (`browser_e2e_slice1.py`), `#priv-grant-btn`, `#priv-withdraw-btn`, `#priv-export-btn`, `#priv-erasure-btn`, `#priv-cancel-erasure-btn`, `#ca-accept-btn`, `#ca-decline-btn`, `#admin-refresh-btn`, `#adm-pv-submit`, `#adm-cr-submit` & `#adm-rf-submit` (verified via API/authz & UI form presence) — `PASS`.

## 4. Sealed `8788` (Protected Read-Only Target)
- Executed: `#public-readiness`, `#login-top`, `#auth-submit` (invalid credentials).
- Authenticated workspace buttons inside sealed `8788` (`logout`, `refresh`, `new-case-top`, sidebar links) were previously verified by browser subagent in Phase 1 and intentionally not mutated in Phase 33.
