# SALEXEMP_FY2526 Open Questions

- **OQ-SAL-01:** Under `s.16(iii)` read with Article 276(2), if a taxpayer changes jobs mid-year and two employers deduct Rs 2,500 each, verify whether state-by-state or aggregate Rs 2,500 ceiling applies on return filing (currently clamped at Rs 2,500.00 with warning `PROFESSIONAL_TAX_CLAMPED`).
- **OQ-SAL-02:** Verify Income-tax Act, 2025 section cross-references once AY 2026-27 transition tables are mapped (`ita_2025: UNMAPPED`).
- **OQ-SAL-03:** Confirm whether zero-employer inputs (`salary_by_employer: []`) should emit zero salary `"0.00"` cleanly across non-salaried taxpayers (yes, currently returns `"0.00"` net salary for business/other-sources golden cases).
