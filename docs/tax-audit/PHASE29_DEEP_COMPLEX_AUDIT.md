# Phase 29 — Deep 30-Golden / 12-ITR Input Audit & Very-High-Complexity Backend Upgrade

**Date:** `2026-12-24`  
**Branch:** `feat/blocker-closure-b1-b7` (base tag: `phase-29-deep-complex-start`)  
**CA Sign-Off Status:** `0/30` golden & `0/12` ITR remain **`PENDING` / blank** (no fabricated ICAI COP/UDIN/approvals).  
**Launch Claims:** `independent_ca_approved=false`, `production_ready=false`, `official_cbdt_schema=false`, `cloud_kms_configured=false`, `mysql_evidence_current_for_this_jar=false`, `live_payments_released=false`, `irp_signed=false`, `fvu_validated=false`.

## 1. Real Statutory Defects Caught & Fixed (`RED -> GREEN`)

1. **`BUG-P29-01` (`G30` — Incomplete OLD Deduction Inventory):**
   - `taxdesk/golden_cases_v0.json` `G30` sets `fact_status.deductions: "UNKNOWN"`, `deductions: {80C: null, 80D: null, 80CCD_1B: null}`, `regime: "BOTH"`.
   - Previously `autoca/backend/verifier.py` returned `VERIFIED_AUTOMATED` with `comparison.cheaper_regime: "NEW"` instead of suppressing the comparison.
   - **Fix:** `classify_tax_case()` detects `deduction_inventory_incomplete` across `fact_status.deductions`, `deduction_inventory_complete: false`, and `None` core deduction keys; when regime includes `OLD`, `cross_verify_return()` suppresses `comparison` (`cheaper_regime: None`, `recommendation_suppressed: True`, `suppression_reason: "INCOMPLETE_DEDUCTION_INVENTORY"`) and escalates `CA_REVIEW_REQUIRED` (`DEDUCTION_INVENTORY_INCOMPLETE`).
2. **`BUG-P29-02` (`G27` — Dropped `112A_LTCG` in `from_return_input_v1`):**
   - `G27` carries `unmodelled_income: {type: "112A_LTCG", amount: "5000.00"}`, which `autoca/backend/engine_pool.py` previously dropped (`"capital_gains": {}`).
   - **Fix:** Maps `112A_LTCG` explicitly to `capital_gains.ltcg_112a`; `verifier.py` escalates any unmapped `screening.capital_gains: true` (`UNMODELED_CAPITAL_GAINS_FLAG`).
3. **`BUG-P29-03` (`F02` — AY 2026-27 Two-House-Property Rule):**
   - Official CBDT **Notification No. 45/2026** (G.S.R. 226(E), dated 30 March 2026) expanded both `ITR-1 (Sahaj)` and `ITR-4 (Sugam)` to allow **up to 2 house properties** for AY 2026-27.
   - **Fix:** Updated `autoca/cpp_engine/tax_engine.cpp:select_itr_form` from `hp_count > 1` to `hp_count > 2`.
4. **`BUG-P29-04` (`F10` — `ITR-4` Dead Branch for `44AD/44ADA + LTCG 112A <= Rs 1.25L`):**
   - `select_itr_form` previously checked `has_cg` instead of `(has_cg && !only_small_112a)` for presumptive returns, routing `F10` wrongly to `ITR-3` and omitting `residency != "ROR"`, `agri_high`, `115BB/115BBJ`, and `hp_cf_out` guards.
   - **Fix:** Corrected all presumptive eligibility guards and rebuilt both `tax_engine` (`-O3 -Werror -pedantic`) and `tax_engine_asan` (ASan + UBSan).

## 2. New High-Complexity Backend Capabilities

- **Persistent `LossLedger` Auto-Hydration into DAG (`autoca/backend/dag_orchestrator.py`, `server.py`):** Authenticated `POST /api/v2/dag/execute` auto-loads tenant-scoped `loss_ledger_entries`, executes a read-only FIFO-by-expiry simulation (`loss_ledger_plan`, `db_mutated: false`) surfacing `S80_BELATED_RETURN_BLOCK` / expired / `VDA` blocks, and partitions cache invalidation per tenant (`Tenant B` sees `None`).
- **Corporate Actions (`POST /api/v2/import/corporate-actions`):** Exact `Decimal` adjustment for `BONUS` (`s.55(2)(aa)(iiia)` Nil cost, pre-2018 FMV rule, reset holding), `SPLIT` (exact cost & `buy_date` preserved), `RIGHTS` (subscribed cost), and `DEMERGER` (`s.49(2C)/(2D)` cost apportionment + `s.2(42A)(g)` holding period preserved).
- **Foreign RSU/ESOP Rule 115 `TTBR` Helper (`POST /api/v2/import/foreign-rsu-ttbr`):** Preceding month-end date calculator (incl. leap year `2024-02-29`), rejects missing/non-positive FX rates (never invents rates), flags `schedule_fa_required` and `form_67_required_for_ftc`.
- **GST Compensation Cess, `GSTR-9` Draft & `INV-01 v1.1` Draft Validator:** Optional non-negative `cess_rate_pct` / `cess_amount` in `prepare_gstr1`, `POST /api/v2/gst/gstr9-draft` (Table 4/6/9 reconciliation diff, max 12 months), `POST /api/v2/gst/einvoice-validate` (`irp_signed: false`, `irn_generated: false`, Mod-36 GSTIN/HSN/dual-tax/totals checks).
- **TDS/TCS Pre-FVU Structural Validator (`POST /api/v2/tds/fvu-precheck`):** TAN/BSR/serial/`DD/MM/YYYY`/PAN/`PANNOTAVBL` `s.206AA` warning, duplicate challan, and over-allocation checks (`fvu_validated: false`, `traces_filed: false`).

## 3. Reproducible Verification Evidence

| Check | Result | Notes |
|---|---|---|
| `autoca/tests/audit_golden_itr_complex_p29.py` | **Exit 0** | `30/30` golden (`24/24` 3-way match C++20 == `ASSEMBLER_FY2526` == `py_verifier_v2`; `4/4` v2; `G29` & `G30` escalated `CA_REVIEW_REQUIRED`), `12/12` ITR + `6/6` boundaries, `600/600` extreme multi-head complex (`0.402s`, `1,493.9 RPS`, `483` surcharge, `11` FA 2026 promoter buyback escalations), P29 HTTP modules `0` failures |
| `unittest discover -s autoca/tests -p "test*.py"` | **`108/108` OK** (`8.189s`) | Includes `test_authz_matrix_autoca.py` (**56/56** `/api/v2/` routes locked) & `test_p29_complex_fixes.py` |
| `autoca/tests/fuzz_asan.py` | **CLEAN** | `325` inputs × `2` periods under ASan + UBSan |
| `autoca/tests/audit_tax_domains_p24.py` | **`1,650/1,650` PASS** (`4.081s`) | `unique_defect_codes: []` |
| `autoca/tests/simulate_1950_cases.py` | **`1,950/1,950` PASS** (`10.054s`) | `194.0 RPS`, `p50=4.572ms`, `p95=10.911ms`, `peak=17.88 MB`, `findings: []` (`NOT_REPRESENTATIVE`) |
| `autoca/tests/browser_qa.py` | **`32/32` PASS** | Live Phase 29 `8795`, `0` console/CSP errors, `0` external URLs, mobile `390px` clean |
| `integration/platform/launch_gate_check.py` | **`rc=1` (`LAUNCH_BLOCKED`)** | All `15` external/draft launch blockers remain locked |
| `autoca/tests/check_mutations_autoca.py` | **`23/24` batch + `M23` killed (`24/24`)** | Fixed `.github` symlink & tightened `M23_inv01_dual_tax` (`TotItemVal=1360.00`), re-verified `M23_KILLED_OK` (`rc=1`) |

## 4. Remaining External Pre-Deploy Blockers (Unchanged & Honest)

1. Practicing CA sign-off (`0/30` golden & `0/12` ITR — pre-deploy external review).
2. Official CBDT `Schema.zip` checksums & licensed ERI filing credentials (`FUTURE-08`).
3. Managed Oracle MySQL `8.4` + Connector/J testing against sealed `taxdesk/` `5.5.0` JAR (`SL1-10`).
4. Cloud KMS, production TLS/HSTS, automated encrypted backups, and production-hardware benchmarks.
5. Indian legal/DPDP counsel approval, real Grievance Officer email, and Hindi wording review (`SL1-12`).
6. Verified local OCR engine (e.g., `tesseract`) + human confirmation audit (`FUTURE-09`).
7. Live payment gateway, real CA payouts, WhatsApp Business API, GSTN/GSP & TRACES/NSDL FVU credentials (`FUTURE-06/07`).
