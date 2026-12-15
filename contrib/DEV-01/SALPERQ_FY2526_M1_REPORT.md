# DEV-01 Report: SALPERQ_FY2526 M1 (`DEV-01_SALPERQ_FY2526_M1_r1.zip`)

## 1. Verdict Claimed
- **Status:** `DRAFT_UNAPPROVED`, ready for Team Lead / independent CA review.
- **Claims:** all `claims.*` flags are strictly `false`. Zero golden cases (`0/30`) and zero ITR cases (`0/12`) are independently approved.

## 2. What Was Built
- `rulepacks/SALPERQ_FY2526/reference_model.py`: Pure stdlib perquisite valuation model for 3 sourceable types (`s.17(2)(vii)` employer RPF+NPS+superannuation > `7,50,000`, `Rule 3(7)(iii)` free meals, `Rule 3(7)(iv)` gift vouchers), ESOP/unmodelled scope blocks, ADR-011 alternative outputs, `SALEXEMP`-compatible `salary_by_employer` rows, and Section 8 adapters (`from_return_input`, `to_ici_part`).
- `rulepacks/SALPERQ_FY2526/params/FY2025-26.json`: Parameter file (`17` entries with units, citations, and honest reading levels).
- `rulepacks/SALPERQ_FY2526/sources.json`: Source bibliography (`SECONDARY_SOURCE` + repo contract `PRIMARY_TEXT_READ`).
- `rulepacks/SALPERQ_FY2526/pack.json`: Machine-readable pack descriptor (`0.1.0`, `claims.* = false`).
- `rulepacks/SALPERQ_FY2526/scenarios.json`: `16` hand-derived vectors (`>= 12` required).
- `rulepacks/SALPERQ_FY2526/examples/valid/V01..V14.json` (`14`) and `examples/invalid/I01..I12.json` (`12`).
- `rulepacks/SALPERQ_FY2526/test_pack.py`: Fraction oracle, hostile JSON/money inputs, `17` missing-param tests, `220` seeded property trials, and `ICI_0_1` / `RETURN_INPUT_V1` adapter tests.
- `rulepacks/SALPERQ_FY2526/test_integration_salexemp.py`: Standalone sibling test feeding real `SALPERQ` output into real `SALEXEMP_FY2526.run()` read-only (skips cleanly if absent in isolated copy).
- `rulepacks/SALPERQ_FY2526/check_mutations.py`: `25` mutants planted & killed.
- `rulepacks/SALPERQ_FY2526/{SPEC,DESIGN,DECISIONS,GAPS,OPEN_QUESTIONS,CHANGELOG}.md`, `make_manifest.py`, `MANIFEST.sha256`.
- `contrib/DEV-01/{SALPERQ_FY2526_M1_REPORT,SALPERQ_FY2526_M1_HANDOFF}.md`.

## 3. Baseline vs Final Numbers
- **Baseline:** New pack (`SALPERQ_FY2526` did not exist previously on `neon/work`). Zero pre-existing files altered (`0` Step 0 findings touched).
- **Final Counts:**
  - Scenarios: `16` (`>= 12` required)
  - Valid / invalid examples: `14` valid / `12` invalid
  - Unit tests: `9` test methods (`test_pack.py` `8`, `test_integration_salexemp.py` `1` -> runs when repo sibling present, skips cleanly in isolated unzip)
  - Mutants: `mutants planted: 25, killed: 25` (`0` surviving)
  - Properties: `220` seeded trials (`Fraction` oracle, employer-sum == total, non-negative, order-independence, monotonicity, idempotence)

## 4. Exact Commands Run and Summary Outputs
```text
python3 -I -B -m unittest discover -s rulepacks/SALPERQ_FY2526 -p "test*.py" -v
-> Ran 9 tests in 0.179s - OK

python3 -I -B rulepacks/SALPERQ_FY2526/check_mutations.py
-> mutants planted: 25, killed: 25

python3 -I -B rulepacks/SALPERQ_FY2526/make_manifest.py --check
-> manifest OK: 41 file(s)
```

## 5. Hand-Derived Vector Table (`16` scenarios)
| ID | Checks | Derivation / Expected |
|---|---|---|
| PERQ-S01 | Zero employers NEW (`V01`) | `0.00` |
| PERQ-S02 | Fund exact `750000.00` exempt BOTH (`V02`) | `400k+250k+100k=750k -> 0.00` |
| PERQ-S03 | Fund `750000.01` 1-paisa excess (`V03`) | `750000.01 - 750000.00 = 0.01` BOTH |
| PERQ-S04 | Two employers aggregate `900000.00` (`V04`) | `E1=0.00, E2=150000.00`, total `150000.00` BOTH |
| PERQ-S05 | Meals 200 cost `14000`, rec `1000` (`V05`) | OLD `3000.00`; NEW `13000.00` (ADR-011 `alt=3000.00`) |
| PERQ-S06 | Meals exact `50/meal` OLD (`V06`) | `5000 - 100*50 = 0.00` |
| PERQ-S07 | Tea/snacks/remote exempt BOTH (`V07`) | `0.00` NEW and OLD |
| PERQ-S08 | Non-cash gift exact `5000.00` exempt (`V08`) | `5000.00 <= 5000.00 -> 0.00` |
| PERQ-S09 | Non-cash gift `5000.01` ADR-011 (`V09`) | Primary whole `5000.01`; `alt=0.01` |
| PERQ-S10 | Two employers gift `6000` + cash `1000` (`V10`) | Primary `7000.00`; `alt=2000.00` |
| PERQ-S11 | Mixed 3 perks + `1000000.00` base (`V11`) | OLD `153500.00`; NEW `158500.00` (`alt=153500.00`) |
| PERQ-S12 | ESOP/RSU claimed (`V12`) | `SCOPE_BLOCKED ESOP_RSU_USE_ESOP_PACK` |
| PERQ-S13 | Motor car / RFA unmodelled (`V13`) | `SCOPE_BLOCKED PERQUISITE_NOT_MODELLED` |
| PERQ-S14 | s.17(2)(viia) accretion flag (`V14`) | `SCOPE_BLOCKED PERQUISITE_NOT_MODELLED` |
| PERQ-S15 | Meal recovery exceeding cost (`I05`) | `INPUT_REJECTED INCONSISTENT_MEAL_RECOVERY` |
| PERQ-S16 | `21` employers exceeding limit (`I12`) | `INPUT_REJECTED ARRAY_BOUNDS` |

## 6. Parameter Table (`params/FY2025-26.json`)
| Parameter | Value | Citation (Act 1961 / 2025) | Reading Level |
|---|---|---|---|
| `supported_period`, `supported_act` | `FY2025-26`, `ITA_1961` | TaxDesk scope / UNMAPPED | `PRIMARY_TEXT_READ` |
| `regimes` | `["NEW", "OLD"]` | s.115BAC(1A) / UNMAPPED | `PRIMARY_TEXT_READ` |
| `max_json_bytes`, `depth`, `employers`, `id_len`, `money_chars` | `524288`, `16`, `20`, `64`, `18` | Safety & ICI_0_1 / UNMAPPED | `PRIMARY_TEXT_READ` |
| `fy_end_month`, `day`, `senior_age`, `super_senior_age` | `3`, `31`, `60`, `80` | s.2(34) & ICI_0_1 / UNMAPPED | `PRIMARY_TEXT_READ` |
| `fund_excess_threshold` | `750000.00` | s.17(2)(vii) / UNMAPPED | `SECONDARY_SOURCE` |
| `meal_exempt_per_meal` | `50.00` | Rule 3(7)(iii) (Rules 1962) / UNMAPPED | `SECONDARY_SOURCE` |
| `meal_exemption_allowed_new` | `false` | s.115BAC(2)(i) / UNMAPPED | `SECONDARY_SOURCE` |
| `gift_exempt_threshold` | `5000.00` | Rule 3(7)(iv) (Rules 1962) / UNMAPPED | `SECONDARY_SOURCE` |
| `gift_taxable_whole_above_threshold` | `true` | Rule 3(7)(iv) literal / UNMAPPED | `SECONDARY_SOURCE` |

## 7. Gap List (`GAPS.md`)
- `G-PERQ-01 (H)`: Statutory rules rely on `SECONDARY_SOURCE`; `ITA_2025` is `UNMAPPED`.
- `G-PERQ-02 (H)`: s.17(2)(viia) annual accretion blocked (`PERQUISITE_NOT_MODELLED`).
- `G-PERQ-03 (H)`: `RETURN_INPUT_V1` lacks RPF/superannuation/meals/gifts fields.
- `G-PERQ-04 (M)`: Other Rule 3 perks (RFA, motor car, domestic servant, loans, club) stay `SCOPE_BLOCKED`.
- `G-PERQ-05 (L)`: Non-employer gifts u/s 56(2)(x) belong to other sources, not here.

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
- `OQ-PERQ-01`: Rules 1962 (`50`/`5,000`) vs draft 2026 (`200`/`15,000`) transition timing for AY2026-27.
- `OQ-PERQ-02`: Rule 3(7)(iii) NEW regime (`13000.00` disallowed vs `3000.00` canteen exempt `V05`).
- `OQ-PERQ-03`: Rule 3(7)(iv) > `5,000` whole-vs-excess (`5000.01` vs `0.01` `V09`).
- `OQ-PERQ-04`: Sequential Rs `7,50,000` allocation across multiple employers (`V04`).

## 9. What I Did NOT Do
- Did NOT edit `SALEXEMP_FY2526`, `ASSEMBLER_FY2526`, `integration/engine`, `RETURN_INPUT_V1`, `ICI_0_1`, or `taxdesk/`.
- Did NOT model s.17(2)(viia) interest accretion, ESOP/RSU, RFA, motor car, or other Rule 3 perquisites.
- Did NOT read bare-Act statutory pages directly (`SECONDARY_SOURCE` only) or obtain CA approval (`0/30` golden).

## 10. Section 10 Self-Check (Fresh Unzip & Archive Listing)
Executed inside an isolated empty `fresh/` directory from `build/DEV-01_SALPERQ_FY2526_M1_r1.zip`:
```text
ZIP_BUILT: DEV-01_SALPERQ_FY2526_M1_r1.zip (entries=44, bytes=45187)
SELF_CHECK_SCAN: CLEAN
FRESH_UNITTEST: 0 (Ran 9 tests in 0.140s - OK (skipped=1 sibling integration test); 9/9 pass inside full repo)
FRESH_MANIFEST: 0 manifest OK: 41 file(s)
FRESH_MUTATIONS: 0 mutants planted: 25, killed: 25
```
`python3 -I -B -m zipfile -l build/DEV-01_SALPERQ_FY2526_M1_r1.zip`:
- `contrib/DEV-01/SALPERQ_FY2526_M1_HANDOFF.md` (`2761`)
- `contrib/DEV-01/SALPERQ_FY2526_M1_REPORT.md`
- `rulepacks/SALPERQ_FY2526/CHANGELOG.md` (`970`), `DECISIONS.md` (`1623`), `DESIGN.md` (`2338`), `GAPS.md` (`1232`), `MANIFEST.sha256` (`4265`), `OPEN_QUESTIONS.md` (`1817`), `SPEC.md` (`3710`), `check_mutations.py` (`5448`), `make_manifest.py` (`2725`), `pack.json` (`572`), `params/FY2025-26.json` (`6943`), `reference_model.py` (`24604`), `scenarios.json` (`5645`), `sources.json` (`2752`), `test_integration_salexemp.py` (`3421`), `test_pack.py` (`17623`)
- `rulepacks/SALPERQ_FY2526/examples/valid/V01..V14` (`14` JSON files)
- `rulepacks/SALPERQ_FY2526/examples/invalid/I01..I12` (`12` JSON files)
