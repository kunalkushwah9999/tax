# SALPERQ_FY2526 Changelog

## 0.1.0 (M1 Lite - 2026-12-15, DEV-01)
- Initial release modeling 3 sourceable salary perquisite types:
  - `s.17(2)(vii)` employer RPF + NPS + superannuation contributions above Rs `7,50,000.00` aggregate.
  - `Rule 3(7)(iii)` free meals / non-alcoholic beverages (`50.00/meal` OLD, tea/snacks/remote exempt; ADR-011 alternative under NEW).
  - `Rule 3(7)(iv)` gift vouchers (`5,000.00` non-cash limit with ADR-011 whole-vs-excess reporting; cash 100% taxable).
- Exact `SCOPE_BLOCKED` codes: `ESOP_RSU_USE_ESOP_PACK` and `PERQUISITE_NOT_MODELLED` naming each unmodelled perk.
- Outputs `SALEXEMP_FY2526`-compatible `salary_by_employer` entries (`gross_salary_before_standard_deduction`, `taxable_perquisite`, `perquisites_17_2`).
- Includes Section 8 `from_return_input`/`to_ici_part` adapters, `16` scenarios, `14` valid + `12` invalid examples, `220` seeded property trials, sibling `SALEXEMP` integration test, and `25` killed mutants.
