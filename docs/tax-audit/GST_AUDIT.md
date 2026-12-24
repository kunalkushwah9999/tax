# GST Domain Audit (Phase 24)

**Status:** `PROTOTYPE_ONLY` / `PREPARATION_DRAFT_NOT_GSTN_FILED`  
**GSTN / GSP Filing:** **NOT CONNECTED** (`claims.gstn_filed: false`, `claims.approved: false`).  
**Scope:** `autoca/backend/gst_engine.py` — GSTIN Mod-36 checksum, GSTR-1 table preparation, GSTR-2B vs purchase-books reconciliation, and CGST Rule 88A cash-liability optimization. Not implemented: e-invoicing (IRN), e-way bills, GSTR-9/9C, compensation cess, QRMP/IFF live portal sync, RCM automation.

## Test Evidence (`audit_tax_domains_p24.py` — 300 Cases)

- **Run 1:** `210/300` passed, `90` failed — surfaced **4 genuine bugs** (`BUG-P24-01..04`) plus `tolerance_inr: 0` silent override in `server.py`.
- **Run 3 (post-fix):** **`300/300` passed (`0` failed)**, `p50=1.433 ms`, `p95=1.873 ms` (ephemeral loopback HTTP).

| Sub-Slice | Cases | Checks Verified |
| --- | ---: | --- |
| GSTIN Mod-36 validation | 80 | 40 valid (all 37 state codes, lowercase normalized, entity types), 40 invalid (bad check digit, unknown state codes `00/25/28/39/98/99`, bad entity/`Z`, wrong length) |
| GSTR-1 B2CL exact ₹1L boundary + slabs | 70 | Notification `12/2024-Central Tax` (eff. 2024-08-01): `₹99,999.99` & `₹1,00,000.00` (`₹84,745.76 @ 18%`) -> B2CS; `₹1,00,000.01` (`₹84,745.77 @ 18%`) -> B2CL; GST 2.0 slabs (`0/0.25/3/5/12/18/28/40%`), duplicate invoice skipping |
| Rule 88A exact minimization + GSTR-2B recon | 90 | Independent analytic breakpoint oracle verified minimum cash outflow; zero `CGST <-> SGST` cross-utilization; head mismatch (`IGST` vs `CGST+SGST`) flagged `VALUE_MISMATCH`; missing-in-2B held u/s `16(2)(aa)`; `duplicate_books_skipped` returned |
| Adversarial & boundary hardening | 60 | Negative taxable value, negative rate, rate `>40%`, invalid `doc_type`, invalid POS (`99`), negative `qty`, negative `tolerance_inr`, negative purchase/2B ITC all fail closed (`422`); unregistered B2C CN routed to `CDNUR`; excess CN surfaced as `net_credit_note_excess_*`; invalid buyer GSTIN flagged in `invalid_buyer_gstins`; `tolerance_inr: 0` preserved |

## Bugs Fixed in `autoca/backend/gst_engine.py` & `server.py`

- **`BUG-P24-01`:** Rejected invalid `doc_type` (allowlist `INV/CN/DN`), negative `taxable_value`/`qty`, `gst_rate_pct` outside `[0, 40]` (aligning with GST 2.0 56th Council 40% slab eff. 2025-09-22), unknown `place_of_supply` state codes; flagged `invalid_buyer_gstins` and `non_standard_gst_rates`.
- **`BUG-P24-02`:** Unregistered B2C credit/debit notes (`buyer_gstin == ""`) now route to `tables.cdnur` / `cdnur_count` instead of registered `CDNR` (Table 9B).
- **`BUG-P24-03`:** Credit notes exceeding outward tax now expose `net_credit_note_excess_{igst,cgst,sgst}` in `totals` rather than silently hiding negative liability at `0.00`.
- **`BUG-P24-04`:** Exposed `duplicate_books_skipped` in `reconcile_gstr2b_and_3b()`, rejected negative `tolerance_inr` and negative ITC amounts (`igst/cgst/sgst`), and fixed `server.py` `body.get("tolerance_inr") or "10.00"` which previously coerced `0` -> `"10.00"`.

## 10k-Row Throughput (Non-`tracemalloc` Clean Pass)

- `prepare_gstr1` (10,000 invoices): **`161.36 ms`** (`61,975` invoices/s).
- `reconcile_gstr2b_and_3b` (10,000 books + 10,000 2B): **`77.03 ms`** (`129,818` rows/s).
- Peak `tracemalloc` (separate memory pass): **`8,893.5 KB`**.
