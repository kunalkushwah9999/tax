# DEV-01 Report: DEDVIA_FY2526 M2 (`DEV-01_DEDVIA_FY2526_M2_r1.zip`)

## 1. Verdict Claimed
- **Status:** `DRAFT_UNAPPROVED`, ready for Team Lead / independent CA review.
- **Claims:** all `claim_flags` remain strictly `false` (`approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`, `independent_ca_approved=false`, `performance_measured=false`). Zero golden cases (`0/30`) and zero ITR cases (`0/12`) are independently approved.

## 2. What Was Built
- `rulepacks/DEDVIA_FY2526/reference_model.py`:
  - **F-DED-03 (`s.80EEB`)**: Implemented `h_80eeb` + `DATE_STR` calendar validator (`_v_date`, `_parse_date_yyyymmdd` with leap-year rules via `MONTH_MAX_DAYS` and `PP_*` parameters), enforcing `electric_vehicle=true`, `lender_eligible=true`, sanction window `2019-04-01..2023-03-31` (`L_80EEB_SANCTION_START_YYYYMMDD`..`END`), `OLD` regime only (`REGIME_NOT_ALLOWED` in `NEW`), ceiling `L_80EEB_CAP = "150000.00"`, and interaction with `s.80A(2)` overall limit and `80G` AGTI.
  - **F-DED-04 (`80D` `workings.preventive_kept`)**: Fixed `h_80d` so `preventive_kept` reflects `BUCKET_CAP_80D_*` truncation (`min(surv[index], max(ZERO, line["amount"] - subtotal))`) instead of ignoring bucket saturation.
  - **F-DED-05 (`MISSING_PARAMETER`)**: Added `_MissingParameterError` in `Params`, pre-validated `Engine.__init__` policy reads, and mapped missing `legal` / `reading` / `product_policy` / `legal_lists` keys to `SCOPE_BLOCKED` (`MISSING_PARAMETER`, path `$params.<id>`) instead of `INTERNAL_ERROR`.
  - **F-DED-01 & F-DED-06 (Section 8 adapters)**: Implemented `from_return_input(return_input, pack=None)` and `to_ici_part(result, template_ici=None, pack=None)` supporting frozen `RETURN_INPUT_V1` (`"1.0"`, including CBDT Circular 28/2016 DOB -> `age_category` and `"employer_type": "PRIVATE" -> "OTHER"`) and frozen `ICI_0_1` (`"0.1"`, mapping `special` arrays, merging `capital_gains.normal_rate` + `other_sources.normal_rate`, and combining `80D_SELF_FAMILY` + `80D_PARENTS` into `by_section["80D"]`), while preserving native `"0.1.0"` input for existing callers (`ASSEMBLER_FY2526` / `integration/`).
- `rulepacks/DEDVIA_FY2526/pack.json` & `sources.json`: Bumped to `0.2.0` (`M2`), added `SRC_ITD_80EEB` (`OFFICIAL_SUMMARY_READ`) and `CIT_80EEB` (`act_2025: UNMAPPED (NEEDS_VERIFICATION)`), moved `"80EEB"` into `sections`, added `L_80EEB_*`, `MONTH_MAX_DAYS`, `PP_*` date/DOB params, `80EEB` reason codes, and `INPUT_DATE_FORMAT` / `MISSING_PARAMETER` scope codes.
- `rulepacks/DEDVIA_FY2526/scenarios_src.py`, `scenarios.json`, `make_examples.py`, `examples/`: Added `+15` hand-derived M2 vectors (`DV-EEB-01..12`, `DV-D80-21..22`, `DV-IN-14`; `167` total) and regenerated `E01..E07`, `I01..I07`.
- `rulepacks/DEDVIA_FY2526/test_pack.py` & `test_integration_contracts.py`: Added `T5_M2FixesAndAdapters` (`220` seeded `Fraction` oracle trials, date/leap/hostile tests, `F-DED-04`/`F-DED-05` exhaustive fail-closed tests, CBDT 28/2016 DOB boundaries, adapter round-trips) + `TestContractIntegration` against real frozen `ICI_0_1` and `RETURN_INPUT_V1` examples (`235` total repo tests).
- `rulepacks/DEDVIA_FY2526/check_mutations.py`, `make_manifest.py`, `MANIFEST.sha256`, `{SPEC,DESIGN,DECISIONS,GAPS,CHANGELOG}.md`.

## 3. Baseline vs Final Numbers
- **Step 0 Baseline:** `ICI_0_1` `51` tests; `DEDVIA_FY2526` M1 `211` tests, `152` vectors, `101` mutants (`Step 0` confirmed `F-DED-01..06` defects).
- **Final M2 Counts (`rulepacks/DEDVIA_FY2526`):**
  - Unit + contract tests inside repo: `235` tests (`232` in `test_pack.py` + `3` in `test_integration_contracts.py` against real frozen `ICI_0_1` & `RETURN_INPUT_V1` files) -> ALL passing (`0` skipped, `0` failures).
  - Standalone isolated zip tests: `232` discovered in `fresh/` (`test_pack.py` passes in full, `TestContractIntegration` skipped at `setUpClass` because `rulepacks/_contracts/` is external to the pack zip).
  - Hand-derived vectors: `167` (`152` M1 + `15` M2).
  - Seeded oracle trials: `220` trials (`random.Random(12345)`) against exact `Fraction` oracle.
  - Mutations: `115` planted, `115` killed (`0` survived, `0` patch errors).
  - Manifest: `44` files (`make_manifest.py --check` -> `manifest OK: 44 file(s)`).

## 4. Exact Commands Run and Summary Outputs
```text
python3 -I -B -m unittest discover -s rulepacks/_contracts/ICI_0_1 -p "test*.py"
-> Ran 51 tests in 0.266s - OK

python3 -I -B -m unittest discover -s rulepacks/DEDVIA_FY2526 -p "test*.py"
-> Ran 235 tests in 2.775s - OK

python3 -I -B rulepacks/DEDVIA_FY2526/check_mutations.py
-> planted 115, killed 115, survived 0, patch errors 0
-> mutants planted: 115, killed: 115

python3 -I -B rulepacks/DEDVIA_FY2526/make_manifest.py --check
-> manifest OK: 44 file(s)

python3 -I -B integration/run_all_tests.py
-> SUMMARY: 16/16 suites PASSED; failed=[]
```

## 5. Hand-Derived M2 Vector Summary (`+15` new -> `167` total)
| ID | Checks | Derivation / Expected |
|---|---|---|
| DV-EEB-01 | Sanction lower bound `2019-04-01`, `150000.00`, `OLD` | `150000.00` `ALLOWED` |
| DV-EEB-02 | Sanction upper bound `2023-03-31`, `150000.01`, `OLD` | `150000.00` `CAPPED` (`CAP_80EEB`) |
| DV-EEB-03 | Sanction before window `2019-03-31`, `80000.00` | `0.00` `NOT_ALLOWED` (`SANCTION_OUTSIDE_WINDOW_80EEB`) |
| DV-EEB-04 | Sanction after window `2023-04-01`, `80000.00` | `0.00` `NOT_ALLOWED` (`SANCTION_OUTSIDE_WINDOW_80EEB`) |
| DV-EEB-05 | `electric_vehicle=false`, `95000.00` | `0.00` `NOT_ALLOWED` (`NOT_ELIGIBLE_NOT_ELECTRIC_VEHICLE_80EEB`) |
| DV-EEB-06 | `lender_eligible=false`, `95000.00` | `0.00` `NOT_ALLOWED` (`NOT_ELIGIBLE_LENDER_80EEB`) |
| DV-EEB-07 | `NEW` regime disallows `80EEB` (`120000.00`) | `0.00` (`REGIME_NOT_ALLOWED` + `REGIME_CLAIMS_NOT_ALLOWED`) |
| DV-EEB-08 | `DUAL` `80EEB` `120000` + `80CCD_2` `50000` | `NEW=50000.00`, `OLD=170000.00` |
| DV-EEB-09 | `80EEB` `100000.00` `proof=MISSING` | `allowed=100000.00`, `supportable=0.00` (`PROOF_MISSING`) |
| DV-EEB-10 | `80C` `150k` + `80EEB` `140k` on `salary=200k` | `sumcaps=290k`, `s.80A(2)` reduction `90k`, `allowed=200000.00` |
| DV-EEB-11 | `80EEB` `100k` reduces `AGTI` for `80G` (`10%`) | `1100k - 100k = 1000k`, `10% = 100k`, total `200000.00` |
| DV-EEB-12 | Leap day `2020-02-29` valid in sanction window | `75000.00` `ALLOWED` |
| DV-D80-21 | `F-DED-04`: `premium=23k` + `prev=5k` (`cap=25k`) | `allowed=25000.00`, `workings.preventive_kept="2000.00"` |
| DV-D80-22 | `F-DED-04`: senior `premium=50k` + `prev=5k` (`cap=50k`) | `allowed=50000.00`, `workings.preventive_kept="0.00"` |
| DV-IN-14 | Invalid calendar date `2022-02-29` | `SCOPE_BLOCKED` (`INPUT_DATE_FORMAT`) |

## 6. Parameter Summary (M2 Additions)
- Legal (`parameters.legal`): `L_80EEB_CAP="150000.00"`, `L_80EEB_SANCTION_START_YYYYMMDD="20190401"`, `L_80EEB_SANCTION_END_YYYYMMDD="20230331"` (`CIT_80EEB`, `OFFICIAL_SUMMARY_READ`, ITA 2025 `UNMAPPED (NEEDS_VERIFICATION)`).
- Policy (`parameters.product_policy`): `PP_MONTH_FEB="02"`, `PP_FEB_NORMAL_DAYS=28`, `PP_LEAP_MOD_4=4`, `PP_LEAP_MOD_100=100`, `PP_LEAP_MOD_400=400`, `PP_FY_END_YEAR=2026`, `PP_FY_CUTOFF_MONTH_DAY="04-01"`, `PP_AGE_SENIOR=60`, `PP_AGE_SUPER_SENIOR=80`.
- Legal lists (`legal_lists`): `MONTH_MAX_DAYS` (`01..12`).

## 7. Top Gaps (`GAPS.md`)
- `G-01 (LOW)`: Native `"0.1.0"` input kept inside `Engine` for pipeline compat while Section 8 adapters translate frozen `ICI_0_1`/`RETURN_INPUT_V1`; richer Chapter VI-A claims rely on `RETURN_INPUT_V1.deductions.chapter_via` until `V2`.
- `G-02 (HIGH)`: No primary statute PDF opened; `CIT_80EEB.act_1961` is `OFFICIAL_SUMMARY_READ` and `act_2025` is `UNMAPPED (NEEDS_VERIFICATION)`; `0/30` golden cases independently approved.
- `G-29 (MED)`: `from_return_input` on `ICI_0_1` `DUAL` documents merges `by_regime` `by_section` maps into shared `claims`.

## 8. What I Did NOT Do
- Did NOT modify sealed `taxdesk/`, frozen contracts `rulepacks/_contracts/*`, `ASSEMBLER_FY2526`, or `qa/`.
- Did NOT model `80EE`, `80EEA`, `80CCH(2)`, `80JJAA`, `80GGA`, `80QQB`, or `80RRB`.
- Did NOT claim capacity targets (`performance_measured=false`) or CA approval (`0/30` golden, `0/12` ITR).

## 9. Section 10 Self-Check (Fresh Unzip & Archive Listing)
Executed inside an isolated empty `fresh/` directory from `build/DEV-01_DEDVIA_FY2526_M2_r1.zip`:
```text
ZIP_BUILT: DEV-01_DEDVIA_FY2526_M2_r1.zip (entries=47)
SELF_CHECK_SCAN: CLEAN
FRESH_UNITTEST: 0 (Ran 232 tests in 2.769s - OK (skipped=1))
FRESH_MANIFEST: 0 manifest OK: 44 file(s)
FRESH_MUTATIONS: 0 baseline (unmutated copy): PASS; planted 115, killed 115, survived 0, patch errors 0; mutants planted: 115, killed: 115
```
`python3 -I -B -m zipfile -l build/DEV-01_DEDVIA_FY2526_M2_r1.zip` (`47` entries, all under `rulepacks/DEDVIA_FY2526/` and `contrib/DEV-01/`, sorted, timestamp `1980-01-01 00:00:00`):
- `contrib/DEV-01/DEDVIA_FY2526_M2_HANDOFF.md` (`5088`), `contrib/DEV-01/DEDVIA_FY2526_M2_REPORT.md`
- `rulepacks/DEDVIA_FY2526/{CHANGELOG,DECISIONS,DESIGN,GAPS,OPEN_QUESTIONS,SPEC}.md`
- `rulepacks/DEDVIA_FY2526/{MANIFEST.sha256,check_mutations.py,make_examples.py,make_manifest.py,pack.json,reference_model.py,scenarios.json,scenarios_src.py,sources.json,test_integration_contracts.py,test_pack.py}`
- `rulepacks/DEDVIA_FY2526/examples/valid/E01..E07.{input,output}.json` (`14` files)
- `rulepacks/DEDVIA_FY2526/examples/invalid/I01..I07.{input,output}.json` (`14` files)
