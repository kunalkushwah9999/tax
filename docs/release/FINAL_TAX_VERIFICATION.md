# Tax Evidence Report (Phase 28 - DRAFT_UNAPPROVED)

Consolidates independent tax verification across Phases 21–28 (see `docs/release/FINAL_TAX_VERIFICATION_REPORT.md` and `docs/tax-audit/`).

- **Independent Dual-Engine (`C++20 __int128` vs `py_verifier_v2.py`):** `30` golden (`25` v1 + `4` v2 + `G29` `CA_REVIEW_REQUIRED`), `12/12` complex (`28` fields), `200/200` fuzz (`0` mismatches).
- **Hand-Worked Pencil-and-Paper Audit (`HW-01..HW-10`):** **`10/10` exact match** (`FY2025-26` `NEW`, incl. `87A` MR, `NR`, `44ADA`, VDA `115BBH`, `₹51L` surcharge MR).
- **Domain Audit (`audit_tax_domains_p24.py`):** **`1,650/1,650` PASS** (`4.89s`).
- **HTTP Simulation (`simulate_1950_cases.py`):** **`1,950/1,950` PASS** (`12.283s`, `findings: []`).
- **Phase 27 TCS / Quarterly Draft (`test_p27_remaining_work.py`):** FA 2025/2026 `206C(1G)` LRS `₹10L`, s.80E loan `0%`, self-edu/med `5%→2%`, tour tiered→`2%`, `206C(1F)` vehicle `1%`, `206C(1)` scrap `1%`, `206C(1H)` abolished eff. `2025-04-01`, `206CC` no-PAN, quarterly `24Q/26Q/27Q/27EQ` draft summary (`traces_filed=false`, `fvu_validated=false`).
- **Practicing CA Sign-Off Status:** **`0/30` golden & `0/12` ITR** (strictly gated `DRAFT_UNAPPROVED` / `independent_ca_approved: false`).
