# Extreme Tax Case Results (`docs/testing/EXTREME_TAX_CASE_RESULTS.md`)

**Script:** `autoca/tests/run_extreme_15_categories_p32.py` (`seed=20261232`, real HTTP `/api/v2/*`)  
**Result:** **`15/15` PASS** (`0` failures; `independent_ca_approved: false` on every case).

| Test ID | Category | Endpoint | HTTP | Elapsed (ms) | Outcome / Escalation |
|---|---|---|---:|---:|---|
| `EX-01` | `ORDINARY` | `POST /api/v2/compute/verified` | `200` | `3.289` | `tax=0.00 verified` |
| `EX-02` | `MULTI_INCOME` | `POST /api/v2/compute/verified` | `200` | `2.996` | `dual_match multi-income` |
| `EX-03` | `MULTI_DOCUMENT` | `POST /api/v2/dag/execute` | `200` | `3.535` | `tds clean recon` |
| `EX-04` | `CAPITAL_GAINS_HEAVY` | `POST /api/v2/compute/verified` | `200` | `2.629` | `28-field CG+VDA match` |
| `EX-05` | `FOREIGN_INCOME` | `POST /api/v2/import/foreign-rsu-ttbr` | `200` | `1.312` | `Rule 115 leap + Form 67` |
| `EX-06` | `CORPORATE_ACTIONS` | `POST /api/v2/import/corporate-actions` | `200` | `1.65` | `s.49(2C)/(2D) exact cost` |
| `EX-07` | `GST_HEAVY` | `POST /api/v2/gst/prepare-and-reconcile` | `200` | `1.715` | `CDNUR + Cess + 88A` |
| `EX-08` | `TDS_HEAVY` | `POST /api/v2/tds/fvu-precheck` | `200` | `1.437` | `pre-FVU balanced + 206AA warn` |
| `EX-09` | `LOSS_HEAVY` | `POST /api/v2/dag/execute` | `200` | `3.987` | `FIFO loss + s.80 block` |
| `EX-10` | `MULTI_YEAR` | `POST /api/v2/advisor/critical-check` | `200` | `3.225` | `3-yr 10-IEA lock-in simulated` |
| `EX-11` | `CONTRADICTORY_DATA` | `POST /api/v2/dag/execute` | `200` | `2.889` | `TDS mismatch escalated` (`CA_REVIEW_REQUIRED`) |
| `EX-12` | `HIGH_MONETARY_VALUE` | `POST /api/v2/compute/verified` | `200` | `2.882` | `Rs 9 Cr surcharge + 15% cap` |
| `EX-13` | `COMPLEX_BUT_SUPPORTED` | `POST /api/v2/complex/solve` | `200` | `4.351` | `auto-solved complex draft` |
| `EX-14` | `LEGALLY_AMBIGUOUS` | `POST /api/v2/complex/solve` | `200` | `3.264` | `FA2026 promoter buyback escalated` (`PROMOTER_BUYBACK_FA2026`) |
| `EX-15` | `UNSUPPORTED` | `POST /api/v2/compute/verified` | `422` | `1.29` | `unsupported period rejected 422` |

## Companion Volume Audits (Current Session)
- `audit_golden_itr_complex_p29.py`: `30/30` golden (`24/24` 3-way match, `4/4` v2 match, `G29`/`G30` escalated), `12/12 + 6` ITR, `600/600` extreme multi-head (`0.934s`, `642.4 RPS`, `483` surcharge, `11` FA 2026 promoter buyback escalations).
- `audit_tax_domains_p24.py`: `1,650/1,650` PASS (`7.82s`).
- `simulate_1950_cases.py`: `1,950/1,950` PASS (`99.3 RPS` under concurrent load, `0` findings).
