# Input Scenario Catalog (`docs/testing/INPUT_SCENARIO_CATALOG.md`)

Seed: `20261224` (`autoca/tests/simulate_1950_cases.py`). All records are synthetic placeholders.

| Category | Target | Executed | Endpoint / Interface | Scenarios Covered |
|---|---:|---:|---|---|
| `basic_valid` | `200` | `200` | `POST /api/v2/compute/verified` | Ages (adult, 60/80 cliffs), `ROR`/`RNOR`/`NON_RESIDENT`, `FY2025-26` & `TY2026-27`, `NEW`/`OLD`/`BOTH`, ₹0 to ₹6Cr |
| `multi_income` | `200` | `200` | `POST /api/v2/dag/execute` | 1–3 employers, HRA/NPS/PT, 0–2 HP properties, `44AD`/`44ADA`, savings/FD/dividends/family pension |
| `doc_reconciliation` | `200` | `200` | `/ais/reconcile`, `/import/document-pdf`, `/import/bank-interest`, `tds_recon` | AIS mismatches, exact dup drop, unmatched TDS held, missing PDF TDS stays `null`, false-positive bank wording |
| `deductions_exemptions` | `150` | `150` | `POST /api/v2/compute/verified` | `80C`/`80D`/`80D_parents`/`80D_preventive`/`80CCD_1B`/`80CCD_2`/`80E`/`80EEB`/`80G`/`80GG`/`80DDB`/`80U`, below/at/above caps |
| `capital_gains` | `150` | `150` | `POST /api/v2/compute/verified` | `STCG` normal/`111A`, `LTCG` `112A` (±₹1.25L), `112`, pre-2024 `CII=376`, `54`/`54EC`, `VDA 115BBH`, buyback FY25-26 vs TY26-27 |
| `loss_adjustments` | `100` | `100` | `/compute/verified` (50) + `LossLedger` (50) | CY HP/Biz/Spec/STCL/LTCL, BFLA timely vs belated `s.80`, expiry `0/4/8` yrs, VDA no-CF |
| `boundaries` | `300` | `300` | `POST /api/v2/compute/verified` | ₹0/₹1/₹4/₹5/₹9/₹10, `.01`/`.49`, slab & `87A` cliffs, ₹50L/₹1Cr/₹2Cr/₹5Cr surcharge cliffs, leap day `2000-02-29`, age cliffs |
| `invalid_inputs` | `300` | `300` | `/compute`, `/compute/verified`, `/dag/execute`, `/ais/reconcile`, `/notice/triage`, `/import/document-pdf`, `/plan/itru` | Bad JSON, dup keys, `FY2099-00`, `NaN`/`Infinity`, floats, bools, negative salary, bad base64, PNG spoof, `/Encrypt` |
| `combined_complex` | `200` | `200` | `POST /api/v2/dag/execute` | 2 employers + HP + `44AD`/`44ADA`/F&O + `111A`/`112A`/`VDA`/buyback/pre-2024 prop + dividends + winnings + ded + TDS recon + `2026-03-31`/`04-01` |
| `concurrency` | `50` | `50` | `10` threads -> `/dag/execute` & `/compute/verified` | Parallel mixed multi-income dual-engine runs, zero `500`, zero claim flips |
| `security` | `100` | `100` | Auth, Clients, Staff, Health, Static, CA Signoff | `401` anon, `403` `STAFF DELETE`, `404` cross-tenant `PATCH`, bad token, formula `=CMD`, `Host` `421`, path traversal, SQLi, self-approval |
| **TOTAL** | **`1,950`** | **`1,950`** | **Live Loopback HTTP** | **Deterministic reproducible run** |
