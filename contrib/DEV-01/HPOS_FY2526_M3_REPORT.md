# DEV-01 Report: HPOS_FY2526 M3 (`DEV-01_HPOS_FY2526_M3_r1.zip`)

## 1. Verdict Claimed
- **Status:** `DRAFT_UNAPPROVED`, ready for Team Lead / independent CA review.
- **Claims:** all `claims` flags remain strictly `false` (`independent_ca_approved=false`, `official_utility_verified=false`, `filing_ready=false`, `public_release_authorized=false`, `measured_scale_claim=false`). Zero golden cases (`0/30`) and zero ITR cases (`0/12`) are independently approved.

## 2. What Was Built
- `rulepacks/HPOS_FY2526/reference_impl.py`: Fixed Step 0 confirmed defects `F-HPOS-01` (`\Z` trailing newline), `F-HPOS-02` (canonical ASCII `[0-9]` no-leading-zero regexes & `max_money_chars` limit), `F-HPOS-04` (s.24(b) `200000.00` aggregate ceiling across two `SELF_OCCUPIED` properties), `F-HPOS-05` (`decimal.localcontext()` replacing global `getcontext().prec = 28`), and `F-HPOS-08` (`_check_required_params` fail-closed `MISSING_PARAMETER`); added `other_sources.unmodelled_category` explicit deferral pointer (`WINNINGS_115BBJ_ONLINE_GAMING`, `IMMOVABLE_PROPERTY_GIFT`). Bumped `PACK_VERSION = "0.3.0"`.
- `rulepacks/HPOS_FY2526/reference_model.py`: Added strict `parse_strict_json` in `run_json` (`F-HPOS-03`: rejects BOM, floats, `NaN`/`Infinity`, duplicate keys, oversize payloads, excessive/cyclic depth) and Section 8 adapters `from_return_input` & `to_ici_part` (`F-HPOS-05`).
- `rulepacks/HPOS_FY2526/sources.json` & `rules.json`: Fix `F-HPOS-07` (downgraded 4 fragment entries `S-ITA1961-S24-A`, `S-ITA1961-S71`, `S-ITA1961-S57-IIA`, `S-ITA1961-S56-2-X` from `PRIMARY_TEXT_READ` to `OFFICIAL_SUMMARY_READ`, set rules `R-HPOS-06`, `R-HPOS-12`, `R-HPOS-17` to `NEEDS_VERIFICATION`); added operational/ICI parameters (`decimal_precision`, `max_json_bytes`, `max_json_depth`, `max_money_chars`, `fy_end_month`, `fy_end_day`, `senior_age_threshold`, `super_senior_age_threshold`); clarified `R-HPOS-08`.
- `rulepacks/HPOS_FY2526/pack.json`: Bumped `version: "0.3.0"`, `milestone: "M3"`.
- `rulepacks/HPOS_FY2526/vectors.json`, `scenarios.json`, `examples/valid/V-HPOS-073..087.json`, `examples/invalid/V-HPOS-088..091.json`: Updated `V-HPOS-032` for confirmed `F-HPOS-04` fix (`-210000.00 -> -200000.00`) and added `16` new hand-derived M3 vectors (`88` vectors total).
- `rulepacks/HPOS_FY2526/test_pack.py`: Added `TestM3FixesAndAdapters` (strict regexes, strict `run_json`, `220` seeded 2-SOP properties with `Fraction` oracle, `localcontext` isolation, `27` missing-param checks, fragment reading-level check, real `RETURN_INPUT_V1` + `ICI_0_1` parity checks) while keeping all `96` old tests green (`118` total).
- `rulepacks/HPOS_FY2526/check_mutations.py`: Expanded from `42` to `47` mutants and evicted `reference_model` / `hpos_reference_impl` cache entries between trials.
- `rulepacks/HPOS_FY2526/{SPEC,DESIGN,DECISIONS,GAPS,OPEN_QUESTIONS,CHANGELOG}.md`, `MANIFEST.sha256`.
- `contrib/DEV-01/{HPOS_FY2526_M3_REPORT,HPOS_FY2526_M3_HANDOFF}.md`.

## 3. Baseline vs Final Numbers
- **Step 0 Baseline (`HPOS_FY2526` M2):** `96` tests (`0.303s`), `72` vectors, `42` mutants.
- **Confirmed Step 0 Findings Fixed in Z3:**
  - `F-HPOS-01`: Trailing `\n` passed `_MONEY`/`_PCT`/`_FY`/`_DATE` -> fixed (`INVALID_MONEY` etc.).
  - `F-HPOS-02`: Unicode digits and leading zeros `"0100.00"` accepted -> fixed (strict ASCII canonical format).
  - `F-HPOS-03`: `run_json` accepted duplicate keys / raw `json.loads` -> fixed (`parse_strict_json`).
  - `F-HPOS-04`: Two `SELF_OCCUPIED` properties exceeded `2,00,000` aggregate cap (`-300000.00`; `V-HPOS-032` before `-210000.00` -> after `-200000.00`) -> fixed (`s.24(b)` aggregate headroom).
  - `F-HPOS-05`: Global `getcontext().prec = 28` mutated & missing adapters -> fixed (`localcontext()` + Section 8 adapters).
  - `F-HPOS-06`: Suspected NEW HP loss defect on `V-HPOS-002` -> confirmed `no` (`V-HPOS-002` nets `+9600.00`; untouched).
  - `F-HPOS-07`: Fragment notes overclaimed `PRIMARY_TEXT_READ` -> fixed (`OFFICIAL_SUMMARY_READ` / `NEEDS_VERIFICATION`).
  - `F-HPOS-08`: `run(doc, params={})` raised `KeyError` -> fixed (`MISSING_PARAMETER`).
- **Final M3 Counts:** `118` unit tests (`0.820s - OK`), `88` vectors (`16` new M3), `47` mutants planted / `47` killed (`0` surviving), `220` seeded 2-SOP trials against `Fraction` oracle.

## 4. Exact Commands Run and Summary Outputs
```text
python3 -I -B -m unittest discover -s rulepacks/HPOS_FY2526 -p "test*.py" -v
-> Ran 118 tests in 0.820s - OK

python3 -I -B rulepacks/HPOS_FY2526/check_mutations.py
-> baseline tests run: 118, failures 0, errors 0
-> mutants planted: 47, killed: 47

python3 -I -B rulepacks/HPOS_FY2526/make_manifest.py --check
-> manifest OK: 59 file(s)

python3 -I -B integration/run_all_tests.py
-> SUMMARY: 16/16 suites PASSED; failed=[]
```

## 5. Hand-Derived Vector Table (`72` M1/M2 + `16` new M3 = `88` total)
| ID | Checks | Derivation / Expected |
|---|---|---|
| V-HPOS-001..072 | Existing vectors (`V-HPOS-032` updated per `F-HPOS-04`) | `V-HPOS-032`: HP1 `-120000.00`, HP2 `-80000.00`, net `-200000.00` |
| V-HPOS-073 | Two acquisition SOP `150k + 150k` capped at `200k` | `HP1=150k`, `HP2=50k`, `net=-200000.00` |
| V-HPOS-074 | Two SOP mixed repair `30k` + acquisition `180k` | `HP1=30k`, `HP2=170k`, `net=-200000.00` |
| V-HPOS-075 | Two SOP under NEW regime | `0.00` allowed, `INTEREST_DISALLOWED_NEW_REGIME` x2 |
| V-HPOS-076 | Deemed let-out ER `420k` (`min(max(400k,450k),420k)`), tax `20k`, int `50k` | `NAV=400k`, `SD=120k`, `inc=230000.00` |
| V-HPOS-077 | Let-out vacancy `3m` where `rent 270k < ER 360k` | `GAV=270k`, `NAV=260k`, `SD=78k`, `inc=182000.00` |
| V-HPOS-078 | Let-out vacancy `2m` where `rent 320k >= ER 300k` | `GAV=320k`, `SD=96k`, `inc=224000.00` |
| V-HPOS-079 | Pre-construction `250k` 5th instalment (`cy=2021-22`) | `k=5 <= 5 -> inst=50k`; `240k-72k-50k=118000.00` |
| V-HPOS-080 | Pre-construction exhausted 6th yr (`cy=2020-21`) | `k=6 > 5 -> inst=0`; `PRECONSTRUCTION_INSTALMENTS_EXHAUSTED`; `168000.00` |
| V-HPOS-081 | Co-owner `37.5%` share on `100001.00`, tax `10k`, int `20k` | `GAV=37500.38`, `NAV=27500.38`, `SD=8250.11`, `net=-749.73` |
| V-HPOS-082 | Unrealised rent `60k` excluded (`met=true`) | `r=240k < ER=280k -> GAV=280k`, `196000.00` |
| V-HPOS-083 | Unrealised rent stayed in actual (`met=false`) | `r=300k`, `SD=90k -> 210000.00` + warning |
| V-HPOS-084 | Arrears of rent `100k` after 30% deduction | `100000 - 30000 = 70000.00` on SOP |
| V-HPOS-085 | Other sources interest `40k` + family pension `60k` NEW | `fp_ded=20k`, `fp_tax=40k`, `normal=80000.00` |
| V-HPOS-086 | Unmodelled winnings `115BBJ` deferral pointer | `SCOPE_BLOCKED UNMODELLED_OTHER_SOURCES` |
| V-HPOS-087 | Unmodelled immovable property gift `56(2)(x)` pointer | `SCOPE_BLOCKED UNMODELLED_OTHER_SOURCES` |
| V-HPOS-088 | Money trailing `\n` (`"100.00\n"`) rejected (`F-HPOS-01`) | `PackInputError INVALID_MONEY` |

## 6. Parameter Table (27 parameters in `rules.json`)
- Legal parameters unchanged from `HPOS_FY2526` (`sop_interest_cap_enhanced="200000.00"`, `sop_interest_cap_basic="30000.00"`, `std_deduction_percent="30"`, `loss_setoff_cap="200000.00"`, `preconstruction_instalments=5`, `family_pension_cap_old="15000.00"`, `family_pension_cap_new="25000.00"`, `gift_threshold="50000.00"`, etc.; reading levels `OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`; `ITA_2025="UNMAPPED"`).
- Added operational/ICI parameters under `R-HPOS-01` (`S-TEAM-STANDARDS`, `PRIMARY_TEXT_READ` repo document): `decimal_precision=28`, `max_json_bytes=524288`, `max_json_depth=16`, `max_money_chars=18`, `fy_end_month=3`, `fy_end_day=31`, `senior_age_threshold=60`, `super_senior_age_threshold=80`.

## 7. Gap List (`GAPS.md`)
- `G-HPOS-01 (H)`: Statutory rules remain `NEEDS_VERIFICATION` (`OFFICIAL_SUMMARY_READ`/`SECONDARY_SOURCE`); `ITA_2025` is `UNMAPPED`.
- `G-HPOS-02 (H)`: `SCOPE_BLOCKED` projection handled at API contract layer (`COMPUTE_RESULT_V1`).
- `G-HPOS-04 (H)`: Online gaming (`115BBJ`) / property gifts (`56(2)(x)(b)`) deferred via `SCOPE_BLOCKED` pointer.
- `G-HPOS-05 (H)`: `RETURN_INPUT_V1` lacks `other_sources.unmodelled_category` field.
- `G-HPOS-03 (M)`: >2 properties and mixed loans intentionally `SCOPE_BLOCKED`.
- `G-HPOS-06 (M)`: Sequential 2-SOP allocation order between mixed repair+acquisition properties.

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
- `Q-01..Q-16`: Preserved intact from M2.
- `Q-17 (M3)`: Sequential 2-SOP Rs `2,00,000` aggregate cap priority when repair (`30k`) and acquisition (`200k`) properties appear together (`HP1=30k, HP2=170k` vs `HP2=180k, HP1=20k`, both net `-200000.00`).

## 9. What I Did NOT Do
- Did NOT alter `R-HPOS-17`/`R-HPOS-18` behavior on existing non-unmodelled `gifts_non_relative_total` / `winnings` inputs (preserving all `96` old tests & `ASSEMBLER`).
- Did NOT implement `115BBJ` online gaming winnings or immovable property gift valuation, nor edit `RETURN_INPUT_V1`, `ICI_0_1`, `ASSEMBLER_FY2526`, or `taxdesk/`.
- Did NOT approve any golden cases (`0/30`).

## 10. Section 10 Self-Check (Fresh Unzip & Archive Listing)
Executed inside an isolated empty `fresh/` directory from `build/DEV-01_HPOS_FY2526_M3_r1.zip`:
```text
ZIP_BUILT: DEV-01_HPOS_FY2526_M3_r1.zip (entries=62, bytes=92393)
SELF_CHECK_SCAN: CLEAN
FRESH_UNITTEST: 0 (Ran 118 tests in 0.653s - OK)
FRESH_MANIFEST: 0 manifest OK: 59 file(s)
FRESH_MUTATIONS: 0 baseline tests run: 118, failures 0, errors 0; mutants planted: 47, killed: 47
```
`python3 -I -B -m zipfile -l build/DEV-01_HPOS_FY2526_M3_r1.zip` (`62` entries, all under `rulepacks/HPOS_FY2526/` and `contrib/DEV-01/`, sorted, timestamp `1980-01-01 00:00:00`):
- `contrib/DEV-01/HPOS_FY2526_M3_HANDOFF.md` (`3363`), `contrib/DEV-01/HPOS_FY2526_M3_REPORT.md`
- `rulepacks/HPOS_FY2526/{CHANGELOG,DECISIONS,DESIGN,GAPS,OPEN_QUESTIONS,README,SPEC}.md`, `MANIFEST.sha256`, `check_mutations.py`, `make_manifest.py`, `pack.json`, `reference_impl.py`, `reference_model.py`, `rules.json`, `scenarios.json`, `sources.json`, `test_pack.py`, `vectors.json`
- `rulepacks/HPOS_FY2526/examples/valid/V-HPOS-001..015.json`, `V-HPOS-073..087.json` (`30` files)
- `rulepacks/HPOS_FY2526/examples/invalid/V-HPOS-065..072.json`, `V-HPOS-088..091.json` (`12` files)
