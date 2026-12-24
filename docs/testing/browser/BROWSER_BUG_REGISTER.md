# Browser Bug Register (`docs/testing/browser/BROWSER_BUG_REGISTER.md`)

**Date:** `2026-12-24`  
**Loop Executed:** `Discover -> Test -> Capture -> Diagnose -> Fix -> Regression Test -> Rerun Browser`

## 1. Real Defects Found & Fixed in Phase 33 (`4/4` Closed)
| ID | Severity | App / File | Root Cause | Fix & Regression Evidence | Status |
|---|---|---|---|---|---|
| `BUG-P33-01` | Medium | AutoCA (`autoca/web/index.html:560`) | Default `#gst-in-val` was `29ABCDE1234F1Z5` (wrong Mod-36 check digit; expected `W`), causing **Validate GSTIN** to show `INVALID GSTIN` on default click. | Updated default to `29ABCDE1234F1ZW`. Guarded by `test_p33_browser_fixes.py:test_default_gstin_input_passes_mod36`. Re-verified `PASS` in Chromium & Firefox. | `FIXED` |
| `BUG-P33-02` | **High** | AutoCA (`autoca/web/src/app.js`) | `btn-logout` / `btn-dpdp-erase` hid `#firm-workspace` via `.hidden` without clearing `#firm-clients-list`, `#vault-list`, KPIs, tasks, or credential inputs from DOM (shared-device stale data exposure). | Added `clearTenantDom()` called in `refreshFirm()` (signed out), `btn-logout` (`finally`), and `btn-dpdp-erase`; cleared password inputs on login/register. Guarded by `test_p33_browser_fixes.py`. Re-verified `after_logout_vault_cleared: true`. | `FIXED` |
| `BUG-P33-03` | Medium | Slice 1 (`web/src/main.js`) | Dynamic `makeEmployerRow()` and `makeHpRow()` inputs/selects lacked `id` and `<label for="...">` associations (`6` unlabeled fields reported). | Added `dynRowSeq` assigning unique `id` + `htmlFor` across both builders. Guarded by `test_p33_browser_fixes.py`. Re-verified `unlabeled_fields: []` (`57/57` fields). | `FIXED` |
| `BUG-P33-04` | Low | AutoCA (`autoca/web/index.html:440`) | Phase 31 card subtitle contained marketing phrasing (`"100% deterministic"`). | Replaced with `"Rule-based deterministic engine (no LLM):"`. Guarded by `test_p33_browser_fixes.py:test_no_overclaim_phrase_in_autoca_html`. | `FIXED` |

## 2. Non-Bug Observations Classified Honestly
- Sealed `8788`: `h1_count: 4`, `main_count: 2` (pre-existing hidden views inside sealed snapshot; intentionally untouched to preserve tree SHA-1 `d7a3622e...`).
- Slice 1 `GET /nonexistent-route` -> `401` (intentional fail-closed AuthZ preventing unauth route enumeration).
- AutoCA `GET /api/v2/{auth/me,returns,losses}` -> `200` (intentional `LOCAL_DEMO` / `DEMO_PUBLIC` mode with zero private tenant data).
- AutoCA `DELETE /api/v2/clients/{cid}` without `X-Requested-With` -> `403` (intentional CSRF protection; with header returns `404` cross-firm and `403` for `STAFF`).
- Low cosmetic items noted (non-blocking): `Metro city` checkbox spacing next to `Remove Employer` (`sl_03_wizard.png`), `AutoCA v9` label vs Phase 33.
