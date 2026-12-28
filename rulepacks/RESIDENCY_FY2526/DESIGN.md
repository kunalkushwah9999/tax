# RESIDENCY_FY2526 Design (`WP B09`)

- Pure stdlib, zero floats, zero external dependencies, deterministic output.
- 12+ edge cases covered: 181 vs 182 days, 59 vs 60 days with 364 vs 365 prior-4Y, 119 vs 120 days for visiting citizen/PIO, Rs 15,00,000.00 vs 15,00,000.01 threshold, citizen leaving for employment abroad, s.6(1A) deemed resident with `liable_to_tax_abroad` true/false/missing, 729 vs 730 prior-7Y days, 8 vs 9 NR years of 10, leap-year 366 cap, unknown key rejection, float money rejection.
- Note: Foreign business controlled from India exception for RNOR is tracked in `GAPS.md` (requires `FOREIGN_FY2526` / `WP B10`).
