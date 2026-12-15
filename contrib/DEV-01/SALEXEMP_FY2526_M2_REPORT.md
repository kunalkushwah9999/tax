# DEV-01 Report: SALEXEMP_FY2526 M2 (`DEV-01_SALEXEMP_FY2526_M2_r1.zip`)

## 1. Verdict Claimed
- **Status:** `DRAFT_UNAPPROVED`, ready for Team Lead / independent CA review.
- **Claims:** all `claims.*` flags remain strictly `false` (`approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `public_release_authorized=false`). Zero golden cases (`0/30`) and zero ITR cases (`0/12`) are independently approved.

## 2. What Was Built
- `rulepacks/SALEXEMP_FY2526/reference_model.py`: Salary head M2 computation model (`0.2.0`) fixing confirmed Step 0 defects (`F-SAL-01..05`), adding s.10(5) LTA, s.10(10) Gratuity, s.10(10AA) Leave Encashment, s.10(10A) Commuted Pension, s.10(10C) VRS, Form 16 validation, overlap warnings, cumulative lifetime caps, and Section 8 adapters (`from_return_input`, `to_ici_part`).
- `rulepacks/SALEXEMP_FY2526/rules.json`: Added rules `R-SAL-05..09` and M2 statutory/safety parameters (`effective_from`, `source`, `UNMAPPED` 2025 citations).
- `rulepacks/SALEXEMP_FY2526/params/FY2025-26.json`: Synchronized Section 7 parameter record file (`42` entries with units, citations, and honest reading levels).
- `rulepacks/SALEXEMP_FY2526/sources.json`: Honest `SECONDARY_SOURCE`, `MEMORY_ONLY`, and `PRIMARY_TEXT_READ` (repo contracts) bibliography (`2026-12-15`).
- `rulepacks/SALEXEMP_FY2526/pack.json`: Bumped to `0.2.0`, owner `DEV-01`, `params_file`, `RETURN_INPUT_V1` + `ICI_0_1` dependencies.
- `rulepacks/SALEXEMP_FY2526/scenarios.json`: Kept all `14` M1 scenarios and appended `26` hand-derived M2 scenarios (`40` total).
- `rulepacks/SALEXEMP_FY2526/examples/valid/V15..V35.json` (`21` new valid/scope-blocked fixtures -> `35` total) and `examples/invalid/I17..I21.json` (`5` new invalid fixtures -> `21` total).
- `rulepacks/SALEXEMP_FY2526/test_pack.py`: Expanded Fraction oracle across all M2 rules, `220` seeded property trials, hostile M2/JSON tests, `42` missing-parameter branch checks, Form 16 `1/2/5/20/21` counts, `RETURN_INPUT_V1` + DUAL `ICI_0_1` parity across all 30 golden cases.
- `rulepacks/SALEXEMP_FY2526/check_mutations.py`: Expanded from `25` to `40` planted mutants across `reference_model.py`, `rules.json`, and `params/FY2025-26.json`.
- `rulepacks/SALEXEMP_FY2526/{SPEC,DESIGN,DECISIONS,GAPS,OPEN_QUESTIONS,CHANGELOG}.md` and `MANIFEST.sha256` (`71` files).
- `contrib/DEV-01/{SALEXEMP_FY2526_M2_REPORT,SALEXEMP_FY2526_M2_HANDOFF}.md`: Delivery documentation.

## 3. Baseline vs Final Numbers
- **Python runtime:** `Python 3.14.3` (`-I -B`, stdlib only)
- **Step 0 Baseline (`SALEXEMP_FY2526` M1):** `6` unit tests passed (`0.042s`), `14` scenarios, `14` valid examples, `16` invalid examples, `25` mutants.
- **Step 0 Review Findings Affecting Z1:**
  - `F-SAL-01` (Missing param raises `KeyError` -> fixed: fails closed with `MISSING_PARAMETER`).
  - `F-SAL-02` (HRA `basic_plus_da > gross` accepted -> fixed: rejects with `HRA_BASIC_EXCEEDS_GROSS`).
  - `F-SAL-03` (Missing `from_return_input`/`to_ici_part` -> fixed: implemented & validated).
  - `F-SAL-04` (M2 exemptions absent & DUAL golden ICI check incomplete -> fixed: LTA/Gratuity/Leave/Pension/VRS added & 30/30 DUAL golden cases validated against `ICI_0_1`).
  - `F-SAL-05` (Multi-employer HRA missing check warning -> fixed: emits `MULTI_EMPLOYER_HRA_CHECK` + `OVERLAPPING_EMPLOYMENT_DATES`).
  - `F-SAL-06` (BOM/dup JSON suspicion -> confirmed `no`; already strict in M1).
- **Final M2 Counts:**
  - Unit tests: `10` test methods passed (`0.187s` standalone / `0.622s` under repo suite) covering `35` valid examples, `21` invalid examples, `40` hand-derived scenarios, `220` seeded trials per property, `42` missing-param branch tests, `30/30` golden DUAL ICI validations.
  - Mutants: `mutants planted: 40, killed: 40` (`0` surviving).
  - Manifest: `manifest OK: 71 file(s)`.
  - Whole-repo integration check (`integration/run_all_tests.py`): `SUMMARY: 16/16 suites PASSED; failed=[]`.

## 4. Exact Commands Run and Summary Outputs
```text
python3 -I -B -m unittest discover -s rulepacks/SALEXEMP_FY2526 -p "test*.py" -v
-> Ran 10 tests in 0.187s - OK

python3 -I -B rulepacks/SALEXEMP_FY2526/check_mutations.py
-> mutants planted: 40, killed: 40

python3 -I -B rulepacks/SALEXEMP_FY2526/make_manifest.py --check
-> manifest OK: 71 file(s)

python3 -I -B integration/run_all_tests.py
-> SUMMARY: 16/16 suites PASSED; failed=[]
```

## 5. Hand-Derived Vector Table (`40` scenarios: `14` M1 + `26` new M2)
| ID | Checks | Derivation / Expected |
|---|---|---|
| SAL-S01..S14 | Baseline M1 std ded, PT, HRA metro/non-metro/floor, NEW regime, unmodelled block | Unchanged from M1 (`examples/valid/V01..V14`) |
| SAL-M2-01 | LTA OLD-only min limb + `LTA_BLOCK_YEAR_CHECK_BY_USER` (`V15`) | OLD: `1000000 - 48000 - 50000 = 902000.00`; NEW: `925000.00` |
| SAL-M2-02 | LTA foreign travel disallowed (`V16`) | `within_india=false -> LTA=0`; `750000.00` |
| SAL-M2-03 | LTA prior block quota exhausted (`V17`) | `prior=2 -> rem=0 -> LTA=0`; `750000.00` |
| SAL-M2-04 | LTA lump-sum split ambiguity (`V18`) | `2` claimed with `1` slot left -> `SCOPE_BLOCKED LTA_BLOCK_SPLIT_REQUIRED` |
| SAL-M2-05 | Govt gratuity 28L 100% exempt in BOTH regimes (`V19`) | `3500000 - 2800000 = 700000`; NEW `625000.00`, OLD `650000.00` |
| SAL-M2-06 | Covered POGA gratuity `10y 7m` rounds up to `11y` (`V20`) | `104000*11*15/26 = 660000`; NEW `765000.00`, OLD `790000.00` |
| SAL-M2-07 | Covered POGA gratuity `10y 6m` boundary no round-up (`V21`) | `104000*10*15/26 = 600000`; NEW `825000.00`, OLD `850000.00` |
| SAL-M2-08 | Non-covered gratuity `10y 11m` uses `15/30`, ignores `11m` (`V22`) | `90000*10*15/30 = 450000`; NEW `975000.00`, OLD `1000000.00` |
| SAL-M2-09 | Gratuity 20L ceiling reduced by prior 7L (`V23`) | `20L - 7L = 13L`; NEW `1125000.00`, OLD `1150000.00` |
| SAL-M2-10 | Two employers sharing 20L gratuity ceiling (`V24`) | `14L + 6L = 20L`; `30L - 20L = 10L`; NEW `925000.00`, OLD `950000.00` |
| SAL-M2-11 | Leave encashment non-govt 10m avg cap binds (`V25`) | `10*120000 = 12L < 15L,16L,25L`; NEW `725000.00`, OLD `750000.00` |
| SAL-M2-12 | Leave encashment `30d/yr` cap binds (`V26`) | `8*30/30*120000 = 960000`; NEW `765000.00`, OLD `790000.00` |
| SAL-M2-13 | Leave encashment in-service taxable even Govt (`V27`) | `on_retirement=false -> 0`; NEW `1125000.00`, OLD `1150000.00` |
| SAL-M2-14 | Leave encashment 25L statutory ceiling binds (`V28`) | `min(30L,25L,40L,120L)=25L`; NEW `925000.00`, OLD `950000.00` |
| SAL-M2-15 | Commuted pension `1/3` with gratuity BOTH regimes (`V29`) | `1/3*900000 = 300000`; NEW `625000.00`, OLD `650000.00` |
| SAL-M2-16 | Commuted pension `1/2` without gratuity BOTH regimes (`V30`) | `1/2*900000 = 450000`; NEW `475000.00`, OLD `500000.00` |
| SAL-M2-17 | Commuted pension `1/3` paisa ROUND_HALF_UP (`V31`) | `100000/3 = 33333.33`; NEW `391666.67`, OLD `416666.67` |
| SAL-M2-18 | VRS s.10(10C) `500000.00` ceiling BOTH regimes (`V32`) | `min(700000,500000) = 500000`; NEW `925000.00`, OLD `950000.00` |
| SAL-M2-19 | Form 16 across `5` employers (`V33`) | `5*300000 = 15L`; `tds=25000.00`; NEW `1425000.00`, OLD `1447500.00` |
| SAL-M2-20 | Overlapping part-year dates warning (`V34`) | Overlap warns; NEW `925000.00`, OLD `850000.00` |
| SAL-M2-21 | HRA `basic_plus_da > gross` rejected (`I17`) | `INPUT_REJECTED HRA_BASIC_EXCEEDS_GROSS` |
| SAL-M2-22 | `21` employers (`limit + 1`) rejected (`I18`) | `INPUT_REJECTED ARRAY_BOUNDS` |
| SAL-M2-23 | Form 16 sum mismatch rejected (`I19`) | `INPUT_REJECTED FORM16_GROSS_MISMATCH` |
| SAL-M2-24 | Combined exempt receipts > gross rejected (`I20`) | `INPUT_REJECTED EXEMPT_RECEIPTS_EXCEED_GROSS` |
| SAL-M2-25 | Bad date range rejected (`I21`) | `INPUT_REJECTED BAD_DATE_RANGE` |
| SAL-M2-26 | Mixed all M2 exemptions + HRA/LTA/PT NEW vs OLD (`V35`) | NEW `1425000.00`, OLD `1307500.00` |

## 6. Parameter Table (from `params/FY2025-26.json`)
| Parameter | Value | Citation (Act 1961 / 2025) | Reading Level |
|---|---|---|---|
| `supported_period` | `FY2025-26` | TaxDesk scope / UNMAPPED | `PRIMARY_TEXT_READ` |
| `supported_act` | `ITA_1961` | Income-tax Act 1961 / UNMAPPED | `PRIMARY_TEXT_READ` |
| `fy_start_date`, `fy_end_date` | `2025-04-01`, `2026-03-31` | s.2(34) / UNMAPPED | `PRIMARY_TEXT_READ` |
| `fy_end_month`, `fy_end_day` | `3`, `31` | s.2(34) / UNMAPPED | `PRIMARY_TEXT_READ` |
| `senior_age_threshold`, `super_senior_age_threshold` | `60`, `80` | ICI_0_1 / UNMAPPED | `PRIMARY_TEXT_READ` |
| `regimes` | `["NEW", "OLD"]` | s.115BAC(1A) / UNMAPPED | `PRIMARY_TEXT_READ` |
| `max_json_bytes`, `max_json_depth`, `max_employers`, `max_id_len`, `max_money_chars` | `524288`, `16`, `20`, `64`, `18` | Safety / ICI_0_1 R-ICI-04 / UNMAPPED | `PRIMARY_TEXT_READ` |
| `standard_deduction_new`, `standard_deduction_old` | `75000.00`, `50000.00` | s.16(ia) / UNMAPPED | `MEMORY_ONLY` |
| `professional_tax_allowed_new`, `_old`, `_cap` | `false`, `true`, `2500.00` | s.115BAC, s.16(iii) / UNMAPPED | `SECONDARY_SOURCE` / `MEMORY_ONLY` |
| `hra_allowed_new`, `_old`, `_rent_floor_ratio`, `_metro_ratio`, `_non_metro_ratio` | `false`, `true`, `0.10`, `0.50`, `0.40` | s.115BAC, s.10(13A), Rule 2A / UNMAPPED | `SECONDARY_SOURCE` / `MEMORY_ONLY` |
| `lta_allowed_new`, `_old`, `_max_journeys_per_block` | `false`, `true`, `2` | s.115BAC, s.10(5), Rule 2B / UNMAPPED | `SECONDARY_SOURCE` |
| `gratuity_allowed_new`, `_old`, `_statutory_ceiling` | `true`, `true`, `2000000.00` | s.10(10), s.115BAC(1A) / UNMAPPED | `SECONDARY_SOURCE` |
| `gratuity_covered_numerator`, `_denominator`, `_round_up_months` | `15`, `26`, `6` | s.10(10)(ii) / UNMAPPED | `SECONDARY_SOURCE` |
| `gratuity_non_covered_numerator`, `_denominator` | `15`, `30` | s.10(10)(iii) / UNMAPPED | `SECONDARY_SOURCE` |
| `leave_encashment_allowed_new`, `_old`, `_ceiling`, `_months_cap`, `_days_per_year` | `true`, `true`, `2500000.00`, `10`, `30` | s.10(10AA), s.115BAC(1A) / UNMAPPED | `SECONDARY_SOURCE` |
| `commuted_pension_allowed_new`, `_old`, `_with_gratuity_*`, `_without_gratuity_*` | `true`, `true`, `1/3`, `1/2` | s.10(10A), s.115BAC(1A) / UNMAPPED | `SECONDARY_SOURCE` |
| `vrs_allowed_new`, `_old`, `_statutory_ceiling` | `true`, `true`, `500000.00` | s.10(10C), s.115BAC(1A) / UNMAPPED | `SECONDARY_SOURCE` |

## 7. Gap List (`GAPS.md`)
- `G-SAL-01 (H)`: Statutory rules rely on `SECONDARY_SOURCE` / `MEMORY_ONLY` (not `PRIMARY_TEXT_READ`); `ITA_2025` is `UNMAPPED`.
- `G-SAL-02 (H)`: `RETURN_INPUT_V1` lacks M2 retirement/LTA fields (`from_return_input` fails closed via `has_unmodelled_exemptions_or_perquisites` when scalar exemptions appear).
- `G-SAL-03 (M)`: Other Rule 2BB allowances & s.10(10B) retrenchment stay unmodelled (`SCOPE_BLOCKED` flag).
- `G-SAL-04 (M)`: Perquisites valuation deferred to `SALPERQ_FY2526` (Z2).
- `G-SAL-05 (L)`: Form 16 TAN/PAN fields omitted per R4.
- `G-SAL-06 (L)`: Prior-year leave encashment reliance on user-supplied `prior_exempt_leave_encashment`.

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
- `OQ-SAL-01`: Rule 2B LTA block cutover (`2022-2025` vs `2026-2029`) within FY2025-26 and carry-over into immediate following year.
- `OQ-SAL-02`: s.10(10AA) 10-month avg definition & resignation vs retirement parity (`12,00,000.00` vs `0.00` example `V25`).
- `OQ-SAL-03`: POGA `> 6` months vs `15/30` salary base definition (`6,60,000.00` vs `6,00,000.00` delta `V20`/`V21`).
- `OQ-SAL-04`: Sequential lifetime ceiling allocation order across multiple non-govt retirements in the same FY.
- `OQ-SAL-05`: Independent bare-Act sign-off on s.115BAC(1A) retirement retentions and s.16(ia) ceilings.

## 9. What I Did NOT Do
- Did NOT wire `SALPERQ_FY2526` into `SALEXEMP_FY2526` or edit `integration/engine`, `ASSEMBLER_FY2526`, or frozen `RETURN_INPUT_V1` / `ICI_0_1` / `taxdesk/`.
- Did NOT add perquisites, ESOP/RSU, Chapter VI-A, capital gains, set-off, liability, server, or UI code.
- Did NOT read full verbatim bare-Act PDFs on `incometaxindia.gov.in` (blocked / search snippets only -> marked honestly `SECONDARY_SOURCE`).
- Did NOT obtain independent CA approval (`0/30` golden, `0/12` ITR).

## 10. Section 10 Self-Check (Fresh Unzip & Archive Listing)
Executed inside an isolated empty `fresh/` directory from `build/DEV-01_SALEXEMP_FY2526_M2_r1.zip`:
```text
ZIP_BUILT: DEV-01_SALEXEMP_FY2526_M2_r1.zip (entries=74, bytes=78783)
SELF_CHECK_SCAN: CLEAN
FRESH_UNITTEST: 0 (Ran 10 tests in 0.215s - OK)
FRESH_MANIFEST: 0 manifest OK: 71 file(s)
FRESH_MUTATIONS: 0 mutants planted: 40, killed: 40
```
`python3 -I -B -m zipfile -l build/DEV-01_SALEXEMP_FY2526_M2_r1.zip`:
```text
File Name                                             Modified             Size
contrib/DEV-01/SALEXEMP_FY2526_M2_HANDOFF.md   1980-01-01 00:00:00         4156
contrib/DEV-01/SALEXEMP_FY2526_M2_REPORT.md    1980-01-01 00:00:00        12301
rulepacks/SALEXEMP_FY2526/CHANGELOG.md         1980-01-01 00:00:00         2598
rulepacks/SALEXEMP_FY2526/DECISIONS.md         1980-01-01 00:00:00         2552
rulepacks/SALEXEMP_FY2526/DESIGN.md            1980-01-01 00:00:00         3164
rulepacks/SALEXEMP_FY2526/GAPS.md              1980-01-01 00:00:00         2421
rulepacks/SALEXEMP_FY2526/MANIFEST.sha256      1980-01-01 00:00:00         7723
rulepacks/SALEXEMP_FY2526/OPEN_QUESTIONS.md    1980-01-01 00:00:00         2510
rulepacks/SALEXEMP_FY2526/SPEC.md              1980-01-01 00:00:00         5991
rulepacks/SALEXEMP_FY2526/check_mutations.py   1980-01-01 00:00:00         8153
rulepacks/SALEXEMP_FY2526/examples/invalid/I01_wrong_period.json 1980-01-01 00:00:00          198
rulepacks/SALEXEMP_FY2526/examples/invalid/I02_wrong_act.json 1980-01-01 00:00:00          198
rulepacks/SALEXEMP_FY2526/examples/invalid/I03_bad_regime.json 1980-01-01 00:00:00          198
rulepacks/SALEXEMP_FY2526/examples/invalid/I04_duplicate_employer_id.json 1980-01-01 00:00:00          297
rulepacks/SALEXEMP_FY2526/examples/invalid/I05_negative_gross.json 1980-01-01 00:00:00          196
rulepacks/SALEXEMP_FY2526/examples/invalid/I06_negative_zero_gross.json 1980-01-01 00:00:00          194
rulepacks/SALEXEMP_FY2526/examples/invalid/I07_one_decimal_gross.json 1980-01-01 00:00:00          197
rulepacks/SALEXEMP_FY2526/examples/invalid/I08_unicode_digits_gross.json 1980-01-01 00:00:00          206
rulepacks/SALEXEMP_FY2526/examples/invalid/I09_negative_pt.json 1980-01-01 00:00:00          239
rulepacks/SALEXEMP_FY2526/examples/invalid/I10_hra_exceeds_gross.json 1980-01-01 00:00:00          364
rulepacks/SALEXEMP_FY2526/examples/invalid/I11_hra_is_metro_string.json 1980-01-01 00:00:00          365
rulepacks/SALEXEMP_FY2526/examples/invalid/I12_unknown_top_key.json 1980-01-01 00:00:00          212
rulepacks/SALEXEMP_FY2526/examples/invalid/I13_unknown_employer_key.json 1980-01-01 00:00:00          230
rulepacks/SALEXEMP_FY2526/examples/invalid/I14_missing_salary_list.json 1980-01-01 00:00:00           69
rulepacks/SALEXEMP_FY2526/examples/invalid/I15_empty_employer_id.json 1980-01-01 00:00:00          188
rulepacks/SALEXEMP_FY2526/examples/invalid/I16_non_bool_unmodelled_flag.json 1980-01-01 00:00:00          256
rulepacks/SALEXEMP_FY2526/examples/invalid/I17_hra_basic_exceeds_gross.json 1980-01-01 00:00:00          347
rulepacks/SALEXEMP_FY2526/examples/invalid/I18_too_many_employers_21.json 1980-01-01 00:00:00         1999
rulepacks/SALEXEMP_FY2526/examples/invalid/I19_form16_gross_mismatch.json 1980-01-01 00:00:00          375
rulepacks/SALEXEMP_FY2526/examples/invalid/I20_exempt_receipts_exceed_gross.json 1980-01-01 00:00:00          741
rulepacks/SALEXEMP_FY2526/examples/invalid/I21_bad_employment_date_range.json 1980-01-01 00:00:00          294
rulepacks/SALEXEMP_FY2526/examples/valid/V01..V35 (35 JSON files)
rulepacks/SALEXEMP_FY2526/make_manifest.py     1980-01-01 00:00:00         2727
rulepacks/SALEXEMP_FY2526/pack.json            1980-01-01 00:00:00          599
rulepacks/SALEXEMP_FY2526/params/FY2025-26.json 1980-01-01 00:00:00        19850
rulepacks/SALEXEMP_FY2526/reference_model.py   1980-01-01 00:00:00        44512
rulepacks/SALEXEMP_FY2526/rules.json           1980-01-01 00:00:00         9101
rulepacks/SALEXEMP_FY2526/scenarios.json       1980-01-01 00:00:00        14336
rulepacks/SALEXEMP_FY2526/sources.json         1980-01-01 00:00:00         5777
rulepacks/SALEXEMP_FY2526/test_pack.py         1980-01-01 00:00:00        31491
```
