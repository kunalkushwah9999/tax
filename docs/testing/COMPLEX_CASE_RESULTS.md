# Complex Case Simulation Results (`docs/testing/COMPLEX_CASE_RESULTS.md`)

**Run Command:** `python3 -I -B autoca/tests/simulate_1950_cases.py --seed 20261224`
**Pre-fix run (Run 1):** `1,930 / 1,950` passed, **`20` real failures** (2 distinct root-cause bugs: `BUG-P23-01` & `BUG-P23-02`).
**Post-fix run (Run 2):** **`1,950 / 1,950` passed, `0` failed**, exit `0`, wall `19.162 s`.

| Category | Total | Passed | Failed | `p50` (ms) | `p95` (ms) | `p99` (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `basic_valid` | `200` | `200` | `0` | `7.130` | `10.515` | `14.132` |
| `multi_income` | `200` | `200` | `0` | `13.475` | `18.262` | `22.507` |
| `doc_reconciliation` | `200` | `200` | `0` | `4.275` | `5.936` | `6.571` |
| `deductions_exemptions` | `150` | `150` | `0` | `12.610` | `17.948` | `23.933` |
| `capital_gains` | `150` | `150` | `0` | `10.600` | `14.921` | `15.818` |
| `loss_adjustments` | `100` | `100` | `0` | `11.046` | `13.620` | `14.326` |
| `boundaries` | `300` | `300` | `0` | `8.340` | `12.763` | `15.598` |
| `invalid_inputs` | `300` | `300` | `0` | `3.182` | `4.225` | `4.889` |
| `combined_complex` | `200` | `200` | `0` | `15.699` | `21.280` | `30.602` |
| `concurrency` | `50` | `50` | `0` | `101.872` | `128.603` | `136.498` |
| `security` | `100` | `100` | `0` | `3.557` | `5.221` | `7.505` |
| **TOTAL** | **`1,950`** | **`1,950`** | **`0`** | **`8.411`** | **`18.697`** | **`107.366`** |

## Key Observations
- All `200` `combined_complex` DAG runs selected the exact legal Act from `income_date` (`2026-03-31` -> `FY2025-26`, `2026-04-01` -> `TY2026-27`), matched Path A vs Path B across all checked fields with `0` discrepancies, downgraded every unmatched TDS credit case to `CA_REVIEW_REQUIRED`, and kept `independent_ca_approved=false`.
- All `300` boundary cases (incl. `.01`/`.49` paise, `1966-03-31`/`04-01`, `1946-03-31`/`04-01`, leap day `2000-02-29`, ₹12L/₹12.75L `87A`, ₹50L/₹1Cr/₹2Cr/₹5Cr surcharge cliffs) returned `0` cross-engine discrepancies.
- Mathematical agreement does **NOT** replace independent practicing CA approval (`0/30` golden & `0/12` ITR remain `PENDING`).
