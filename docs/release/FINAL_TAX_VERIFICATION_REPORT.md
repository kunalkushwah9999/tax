# Independent Tax Evidence Report (Phase 26 - DRAFT_UNAPPROVED)

> **Human Approval Gate:** **`0/30` golden tax cases and `0/12` ITR cases signed off by practicing CAs.** Mathematical agreement between internal engines or pencil-and-paper checks is **NOT** independent CA approval (`independent_ca_approved: false`, `DRAFT_UNAPPROVED`).

## 10 Fresh Hand-Worked Pencil-and-Paper Checks (`certify_release_p26.py`, `FY2025-26` `NEW`)

| Case ID | Scenario | Expected TI (`s.288A`) | Expected `87A` | Expected Tax (`s.288B`) | Actual Match |
| --- | --- | ---: | ---: | ---: | --- |
| `HW-01_zero` | `₹0` salary | `0.00` | `0.00` | `0.00` | **EXACT MATCH** |
| `HW-02_4L_exempt` | `₹4,75,000` salary (`-₹75k` std ded) | `400000.00` | `0.00` | `0.00` | **EXACT MATCH** |
| `HW-03_12L_75k_sal` | `₹12,75,000` salary (`₹60k` full `87A`) | `1200000.00` | `60000.00` | `0.00` | **EXACT MATCH** |
| `HW-04_87A_MR_12_10L` | `₹12,85,000` salary (`87A` MR caps tax at `₹10k + 4%`) | `1210000.00` | `0.00` | `10400.00` | **EXACT MATCH** |
| `HW-05_20L_exact` | `₹20,75,000` salary (`20k+40k+60k+80k + 4%`) | `2000000.00` | `0.00` | `208000.00` | **EXACT MATCH** |
| `HW-06_30L_exact` | `₹30,75,000` salary (`3L + 1.8L + 4%`) | `3000000.00` | `0.00` | `499200.00` | **EXACT MATCH** |
| `HW-07_NR_no_87A` | `NR` `₹12,75,000` salary (no `s.87A` rebate) | `1200000.00` | `0.00` | `62400.00` | **EXACT MATCH** |
| `HW-08_44ADA_50L` | `₹50L` `44ADA` (`50% = ₹25L`, `3.3L + 4%`) | `2500000.00` | `0.00` | `343200.00` | **EXACT MATCH** |
| `HW-09_VDA_115BBH` | VDA `₹2L` proceeds / `₹1L` cost (`30% + 4%`) | `100000.00` | `0.00` | `31200.00` | **EXACT MATCH** |
| `HW-10_51L_SC_MR` | `₹51,75,000` salary (`SC MR` caps at `10.8L + 1L + 4%`) | `5100000.00` | `0.00` | `1227200.00` | **EXACT MATCH** |

## Cumulative Automated Tax Evidence Across Phases 21–26

- **Phase 21–25 Dual-Engine (`C++20 __int128` vs `py_verifier_v2.py`):** `30` golden (`25` v1 + `4` v2 + `G29` `CA_REVIEW_REQUIRED`), `12/12` complex (`28` fields), `200/200` differential fuzz (`0` mismatches).
- **Phase 23 HTTP Simulation (`simulate_1950_cases.py`):** **`1,950/1,950` PASS** (`findings: []`).
- **Phase 24 Domain Audit (`audit_tax_domains_p24.py`):** **`1,650/1,650` PASS** across GST (`300`), TDS (`250`), ITR (`300`), CG FIFO/grandfathering (`200`), `44AD/44ADA/44AB` (`150`), Regime/Period (`150`), Complex combos (`150`), Classification/Invalid (`150`).
- **Phase 25 Fixes (`test_p25_completion_fixes.py`):** `s.194S` non-specified `₹10k` threshold, `TY2026-27` promoter buyback `PROMOTER_BUYBACK_FA2026` CA escalation, `filing_type_mismatch` warning, `practice_v8.py` July-31 label.
- **Unresolved Professional / External Items:** `0/30` golden CA sign-off, `0/12` ITR CA sign-off, official CBDT `Schema.zip` SHA-256 & ERI license, FA 2026 promoter additional-tax exact formula, corporate actions / foreign ESOP `TTBR`, TCS rate engine & quarterly FVU text files, GST e-invoice/e-way bill/GSTR-9/9C/cess.
