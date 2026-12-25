# CA, STAFF & Admin Browser Test Matrix (`docs/testing/browser/CA_STAFF_ADMIN_TEST_MATRIX.md`)

**Date:** `2026-12-24`  
**Results:** AutoCA **`15/15` PASS**, Slice 1 **`3/3` PASS** (plus `autoca/tests/test_authz_matrix_autoca.py` `60/60` routes inside `122/122` unit tests).

## 1. Practicing CA (`FIRM_OWNER`) — AutoCA (`8795`)
| Flow / Permission | Expected | Actual | Status |
|---|---|---|---|
| Register Firm A (`firm_a@example.invalid`) | `FIRM_OWNER` pill, private vault | `ten_4812e812ab06` active | `PASS` |
| ERI Pre-Flight (`#btn-run-preflight`) | Sandbox receipt, never contacts ITD | `PREFLIGHT_OK_FOR_SANDBOX` (`SANDBOX_NOT_OFFICIAL_CBDT`) | `PASS` |
| CA Sign-Off Packet (`#btn-load-signoff`) | Honest `0/30` | `DRAFT_UNAPPROVED · CA Signed: 0/30 (ca_verified=false)` | `PASS` |
| Add client `=SUM(1+1)` vs `Synthetic Client Alpha` | Reject formula; accept valid | Formula blocked; valid client added | `PASS` |
| Filter clients & Bulk Status UI (`#btn-bulk-status`) | Updated own-firm client | `Updated 1 client(s) to DOCS_PENDING.` | `PASS` |
| Verify Audit Hash Chain (`#btn-verify-audit`) | `OK=true` | `OK=true · events=4` | `PASS` |
| Bulk Portfolio Recompute Job | Queued `PENDING` job | `job_2d454b4aea14 (PENDING)` | `PASS` |
| Create Task & Invite `STAFF` | Task listed; `STAFF` created | `Collect Synthetic Form 16`; `STAFF account created` | `PASS` |
| Cross-Firm Probe (Firm B -> Firm A client) | `GET` `404`, no-CSRF `DELETE` `403`, CSRF `DELETE` `404` | `[404, 403, 404]` | `PASS` |
| Firm B DPDP Erase (`#btn-dpdp-erase`) | Erased + DOM cleared (`clearTenantDom()`) | Erased cleanly | `PASS` |

## 2. `STAFF` Role — AutoCA (`8795`)
| Flow / Permission | Expected | Actual | Status |
|---|---|---|---|
| Login as `staff_a@example.invalid` | `STAFF` role pill | `STAFF` authenticated | `PASS` |
| Permanent delete (`DELETE /api/v2/clients/{cid}` w/ CSRF) | Server-side `403 FORBIDDEN` | `403` | `PASS` |
| Own-firm status updates (`PATCH` / `bulk-status`) | Allowed per current policy (cross-firm `404`) | Covered in `test_authz_matrix_autoca.py` | `PASS` |

*Open Policy Note: Confirm before multi-org launch whether `STAFF` should retain own-firm status-update access (`PATCH /clients/{id}`, `bulk-status`).*

## 3. `PLATFORM_OPS` Admin — Slice 1 (`8790`)
| Flow / Permission | Expected | Actual | Status |
|---|---|---|---|
| Login as `ops_p33@example.invalid` (ephemeral secret) | `PLATFORM_OPS` pill | Signed in cleanly | `PASS` |
| Admin Ops Dashboard (`#admin-refresh-btn`) | Aggregate user/health counts, zero PII | `Registered Users: 1`, `Active: 1`, `Never Used: 0`, `Tenants: 2`, `Live Payments: false`, `5xx: 0` | `PASS` |
| Publish Pricing `v2` (`#adm-pv-submit`) | Non-retroactive `v2`, AI fee `Rs 0.00` | `Published pricing v2 (AI fee locked Rs 0.00).` | `PASS` |
| Credit grant / refund cap UI forms | Present & guarded by `PLATFORM_OPS` | Verified in `sl_04_admin.png` + `test_slice1_pricing_ops.py` | `PASS` |

*Note: Zero real ICAI COPs, UDINs, real refunds, or production pricing modifications were executed.*
