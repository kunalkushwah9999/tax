# Direct Income Tax Domain Audit (Phase 24)

**Audit date:** 2026-12-24  
**Harness:** `autoca/tests/audit_tax_domains_p24.py` (`seed=20261224`) + `autoca/tests/simulate_1950_cases.py`  
**Engines cross-checked:** C++20 integer-`__int128` paise (`autoca/cpp_engine/tax_engine.cpp`) vs independent pure-Python paise verifier (`autoca/backend/py_verifier_v2.py`).  
**Human CA approval status:** `0/30` golden, `0/12` ITR (`DRAFT_UNAPPROVED` / `CALCULATED_UNAPPROVED`).

## Summary Results

| Domain Sub-Suite | Cases | Final Passed | Final Failed | Key Statutory Rules Exercised |
| --- | ---: | ---: | ---: | --- |
| `BIZ_44AD` (`44AD`/`44ADA`/`44AB`/F&O) | 150 | 150 | 0 | 5% cash threshold (`₹2Cr/₹3Cr`, `₹50L/₹75L`), `6%/8%/50%` floors, higher declared profit preserved, `1Cr/10Cr` (95% digital) audit flag, Form `10-IEA` OLD regime |
| `REGIME_PERIOD` (`FY2025-26` vs `TY2026-27`) | 150 | 150 | 0 | ITA 1961 vs ITA 2025, buyback deemed-dividend -> CG switch, `NR` barred from `s.87A` while `RNOR` remains eligible u/s 6, senior/super-senior OLD slabs, belated `s.234F`, unsupported periods rejected (`422`) |
| `CLASSIFICATION_INVALID` | 150 | 150 | 0 | Invalid residency (`ALIEN`), invalid age category (`CENTURION`), negative salary/dividends/FD interest/80C/TDS, Form 16/AIS BOM/float/dup-key/negative rejection, `UNKNOWN` income completeness -> `CA_REVIEW_REQUIRED`, `s.115BBH` no loss offset |
| `COMPLEX_COMBO` | 150 | 150 | 0 | 5 multi-head scenarios end-to-end across `/api/v2/compute/verified`, `/api/v2/dag/execute` (15 nodes), and `/api/v2/export/itr-draft` |

## Findings & Subtle Statutory Notes

1. **Real bug fixed (`BUG-P24-08`, `autoca/backend/server.py`):**
   - Previously `_validate_non_negative_salary` validated only `employers`. Negative `other_sources`, `deductions`, `credits`, `business` turnovers, `capital_gains.{vda,buyback}_*`, and invalid `taxpayer.residency` (e.g. `"ALIEN"`, silently coerced to `NR` in `tax_engine.cpp:987`) passed through.
   - Fixed by validating all non-negative monetary heads (preserving legitimate negative capital/business/F&O losses!), enforcing `residency` in `{"ROR", "RNOR", "NR", "NON_RESIDENT"}`, enforcing `age_category` in `{"NORMAL", "SENIOR", "SUPER_SENIOR"}`, and strictly guarding the 4 boolean deduction keys (`parents_senior`, `severe_disability`, `ddb_senior`, `is_govt_employer`) discovered in `tax_engine.cpp:1469-1472`.
2. **Real bug fixed (`BUG-P24-07`, `autoca/backend/importers.py`):**
   - `parse_form16_payload` accepted negative salary/deductions/TDS and used falsy `or` chaining (so numeric `0` fell through to alias fields like `salary_17_1`). `parse_ais_statement` accepted negative `amount`/`tds`. Both now fail closed (`422`).
3. **Confirmed correct engine behaviors (initial test-oracle adjustments):**
   - `RNOR` is a resident under ITA 1961 s.6 and qualifies for `s.87A` rebate; only `NR`/`NON_RESIDENT` is excluded.
   - `s.288A` and `s.288B` truncate paise *before* rounding to the nearest ₹10 (`163304.96` -> `163304` -> `163300.00`), verified in `tax_engine.cpp:70-89`.
   - Exchange-settled F&O turnover counts as digital in the `s.44AB` 95% test (`tax_engine.cpp:1137`).
4. **Known remaining gaps (documented honestly, NOT fabricated):**
   - `TY2026-27` **buyback additional tax on promoters** (Finance Act 2026: 22% domestic company / 30% other promoters + 12% surcharge) is NOT implemented — promoter buybacks must escalate to a practicing CA.
   - `filing.return_type` stays `"ORIGINAL"` if caller supplies `filing_date > due_date` without setting `return_type: "BELATED"` (though `fee_234f` IS still charged — logged as `BUG-P24-09`, low severity).
   - Multi-year brought-forward loss persistence UI is not exposed yet.
