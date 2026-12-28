# Complex Multi-Head Scenario Results (Phase 24)

**Harness:** `autoca/tests/audit_tax_domains_p24.py` (`COMPLEX_COMBO`, `seed=20261224`) + `autoca/tests/simulate_1950_cases.py` (`combined_complex`).  
**Pipeline exercised per scenario (3 real HTTP calls each, 450 requests total):**
1. `POST /api/v2/compute/verified` (C++20 integer-paise + independent `py_verifier_v2.py`, 28 fields)
2. `POST /api/v2/dag/execute` (15-node dependency graph with `RuleRegistry`, `LossLedger`, `tds_recon`)
3. `POST /api/v2/export/itr-draft` + `validate_draft_itr_schedule_schema`

## 5 Cross-Domain Scenarios (30 Iterations Each = 150 Cases)

| Scenario | Composition | Periods Tested | Compute Match | DAG Nodes | Draft Schema | Independent CA Sign-Off |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 0 — Multi-Employer + HP + Ch.VI-A | 2 employers (incl. HRA metro), let-out HP (`₹4.8L` rent, `₹2.5L` interest), SB/FD/dividend, `80C`/`80D`/`80CCD(1B)`, TDS + advance tax | `FY2025-26`, `TY2026-27` | 30/30 | 15/15 | 30/30 | `false` |
| 1 — HNI Surcharge + CG + VDA | `₹65L` salary, `111A`/`112A`, VDA `115BBH` (`₹5L` proceeds, `₹2L` cost), `₹3L` dividends (`15%` surcharge cap), TDS `₹18L` | `FY2025-26`, `TY2026-27` | 30/30 | 15/15 | 30/30 | `false` |
| 2 — Founder `44ADA` + F&O + BF Loss | `₹60L` `44ADA` (`₹32L` declared), `₹2.5Cr` F&O turnover (`₹3L` profit), `bf_ltcl` `₹1.5L`, `112A` `₹5L` | `FY2025-26`, `TY2026-27` | 30/30 | 15/15 | 30/30 | `false` |
| 3 — NRI Indian-Source Portfolio | `residency=NR` (no `s.87A` rebate), let-out HP, `111A`/`112A`, FD interest, TDS | `FY2025-26`, `TY2026-27` | 30/30 | 15/15 | 30/30 | `false` |
| 4 — Full-Stack Mixed Income | Salary (`₹8L–₹30L` randomized), `44AD` (`₹40L` digital, `₹2.8L` declared), `111A`, `112A`, VDA, FD interest, dividends, `80C`, TDS | `FY2025-26`, `TY2026-27` | 30/30 | 15/15 | 30/30 | `false` |

- **Result:** `150/150` PASS (`0` failed), **3-call combined latency:** `p50=14.570 ms`, `p95=19.662 ms` (loopback localhost, `NOT_REPRESENTATIVE`).
- **Phase 23 regression cross-check (`simulate_1950_cases.py`):** `1,950/1,950` PASS (`combined_complex`: `200/200`, `p50=17.337 ms`, `p95=22.493 ms`, `findings: []`).
- **Safety gate preserved:** Every single response returned `claims.independent_ca_approved: false`, `claims.production_ready: false`, `claims.filing_ready: false`.
