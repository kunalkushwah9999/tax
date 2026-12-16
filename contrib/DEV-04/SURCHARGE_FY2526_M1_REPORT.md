# SURCHARGE_FY2526 M1 - REPORT (DRAFT_UNAPPROVED)

## 1. Verdict Claimed
`DRAFT_UNAPPROVED`, ready for lead review (`approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `public_release_authorized=false`). No CA approval exists for any case today.

## 2. What Was Built
- `rulepacks/SURCHARGE_FY2526/SPEC.md` - Specification covering interface, statutory rules, reason codes, scope blocks, and Section 8 adapters.
- `rulepacks/SURCHARGE_FY2526/DESIGN.md` - Rational Fraction arithmetic architecture, boundary marginal relief recursion, and end-stage paise quantization invariants.
- `rulepacks/SURCHARGE_FY2526/DECISIONS.md` - Design decisions `D-SUR-01..04` (`_floor_frac_to_dec` cap, exclusion proviso, NEW 25% cap, standalone boundary inference).
- `rulepacks/SURCHARGE_FY2526/GAPS.md` - Known gaps `G-SUR-01..06` with severities H/M/L.
- `rulepacks/SURCHARGE_FY2526/OPEN_QUESTIONS.md` - CA open questions `OQ-SUR-01..04` covering statutory confirmation items.
- `rulepacks/SURCHARGE_FY2526/CHANGELOG.md` - Initial M1 changelog (`0.1.0`).
- `rulepacks/SURCHARGE_FY2526/pack.json` - Machine-readable pack descriptor with `parameters.{legal,reading}` summary (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`, `NEEDS_VERIFICATION`) and all `claims` flags set `false`.
- `rulepacks/SURCHARGE_FY2526/sources.json` - Legal and contract sources (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`).
- `rulepacks/SURCHARGE_FY2526/params/FY2025-26.json` - Dated FY2025-26 parameter table with citations and honest reading levels.
- `rulepacks/SURCHARGE_FY2526/reference_model.py` - Pure Python stdlib implementation (`run`, `run_json`, `compute`, `from_return_input`, `to_ici_part`).
- `rulepacks/SURCHARGE_FY2526/scenarios.json` - 27 hand-derived test scenarios (`SUR-01..SUR-25` plus `SUR-03B`, `SUR-03C`).
- `rulepacks/SURCHARGE_FY2526/examples/valid/*.json` - 12 valid `.input.json` / `.output.json` fixture pairs (`V01..V12`).
- `rulepacks/SURCHARGE_FY2526/examples/invalid/*.json` - 12 invalid `.input.json` / `.output.json` fixture pairs (`I01..I12`) each naming the violated rule.
- `rulepacks/SURCHARGE_FY2526/test_pack.py` - Unit tests, independent `Fraction` oracle, >5,500-income monotonicity grid, 260 randomized property checks (`seed=12345`), hostile inputs, parameter deletion/custom override, AST float ban, and Section 8 adapter tests.
- `rulepacks/SURCHARGE_FY2526/check_mutations.py` - Mutation harness planting 26 code & parameter mutants on temporary copies.
- `rulepacks/SURCHARGE_FY2526/make_manifest.py` - Deterministic `MANIFEST.sha256` writer and verifier.
- `rulepacks/SURCHARGE_FY2526/MANIFEST.sha256` - Both-ways SHA-256 manifest covering every file in the pack.
- `contrib/DEV-04/SURCHARGE_FY2526_M1_REPORT.md` - This milestone report.
- `contrib/DEV-04/SURCHARGE_FY2526_M1_HANDOFF.md` - One-page maintainer and integration handoff guide.

## 3. Baseline and Final Numbers
- **Python runtime (sandbox):** Python 3.14.3
- **Preflight repo baselines measured before DEV-04 changes:** `ICI_0_1` 51 tests (`0.520s`); `DEDVIA_FY2526` 235 tests (`4.155s`); `LIABILITY_FY2526` 35 tests (`0.235s`), `63/63` mutants killed; `ASSEMBLER_FY2526` 10 tests (`0.716s`); `integration/run_all_tests.py` 16/16 suites PASSED.
- **`SURCHARGE_FY2526` final test count:** `7` top-level `unittest` methods passing (`0.0` skipped, `0` failures):
  - `27` hand-derived scenarios checked against both `reference_model.py` and an independent `fractions.Fraction` oracle (`test_hand_derived_scenarios_and_fraction_oracle`)
  - `12` valid + `12` invalid `.input.json`/`.output.json` fixture pairs (`test_valid_and_invalid_examples`)
  - `>5,500`-income monotonicity property grid (`NEW` & `OLD` regimes) + mixed proviso monotonicity across `2Cr` + `260` randomized seed-12345 oracle/algebraic checks
  - Hostile inputs, all-20-parameter deletion fail-closed checks, custom parameter override, AST no-float check, and real `ICI_0_1` / `RETURN_INPUT_V1` adapter tests
- **Mutation result:** `mutants planted: 26, killed: 24` (`2` documented equivalent mutants: `M02_zero_income_guard` where `lower=0.00` strict `< income` loop already returns `(0, None)` for `0.00`; `M08_drop_mr_subtraction` where `D-SUR-01` post-rounding `cap_surcharge_dec` independently clamps top-level `surcharge_dec` to `floor(max_allowed) - basic_dec`). Non-equivalent kill rate: `24/24` (`100%`).
- **Manifest coverage:** `62` files verified both ways (`MANIFEST OK`).

## 4. Commands Run and Real Output
```text
python -I -B -m unittest discover -s rulepacks/SURCHARGE_FY2526 -p 'test*.py' -v
Ran 7 tests in 20.174s
OK

python -I -B integration/engine/pack_intake.py rulepacks/SURCHARGE_FY2526
PACK INTAKE: SURCHARGE_FY2526 -> PASS (7/7 checks passed; 6 cited param/reading items verified)

python -I -B rulepacks/SURCHARGE_FY2526/make_manifest.py --check
MANIFEST OK (62 files)

python -I -B rulepacks/SURCHARGE_FY2526/check_mutations.py
EQUIVALENT MUTANTS (documented in REPORT): ['M02_zero_income_guard', 'M08_drop_mr_subtraction']
mutants planted: 26, killed: 24
```

## 5. Hand-Derived Vector Table (`scenarios.json`)
| ID | What It Checks | Derivation Summary / Expected Output |
|---|---|---|
| `SUR-01` | Zero income NEW regime | `TI=0.00 -> surcharge=0.00` |
| `SUR-02` | Exact 50,00,000.00 threshold NEW | Inclusive 0% band -> `surcharge=0.00`, `payable=1080000.00` |
| `SUR-03` | `50L+0.01` NEW w/ explicit `tax_at_thresholds` | `max_allowed=1080000.01 -> surcharge=0.01`, `MR=107999.99` |
| `SUR-03B` | `50L+0.01` NEW w/o `tax_at_thresholds` | Inferred sub-paisa ceiling `1080000.007` floored -> `surcharge=0.00` |
| `SUR-03C` | `50L+0.02` NEW w/o `tax_at_thresholds` | Basic tax `1080000.01`, floor `1080000.02 -> surcharge=0.01` |
| `SUR-04` | `50L+1,000` NEW marginal relief | `tax=1080300`, `max=1081000 -> surcharge=700.00`, `MR=107330.00` |
| `SUR-05` | `60L` NEW un-relieved 10% | `tax=1380000 -> surcharge=138000.00`, `MR=0.00` |
| `SUR-06` | `1Cr-0.01` OLD 10% band | `tax=2812500 -> surcharge=281250.00` |
| `SUR-07` | Exact `1Cr` OLD inclusive 10% | `tax=2812500 -> surcharge=281250.00` |
| `SUR-08` | `1Cr+0.01` OLD inferred MR | `floor(3093750.0067) -> surcharge=281250.00`, `MR=140625.00` |
| `SUR-09` | `1Cr+0.01` OLD explicit `tax_at_thresholds` | `max_allowed=3093750.01 -> surcharge=281250.01`, `MR=140624.99` |
| `SUR-10` | `1Cr+1,000` OLD marginal relief | `max_allowed=3094750 -> surcharge=281950.00`, `MR=139970.00` |
| `SUR-11` | Exact `2Cr` NEW inclusive 15% | `0.15 * 5580000 = 837000.00` |
| `SUR-12` | `2Cr+1,000` NEW marginal relief | `max_allowed=6418000 -> surcharge=837700.00`, `MR=557375.00` |
| `SUR-13` | Exact `5Cr` OLD inclusive 25% | `0.25 * 14812500 = 3703125.00` |
| `SUR-14` | `5Cr+1,000` OLD MR (25% -> 37%) | `max_allowed=18516625 -> surcharge=3703825.00`, `MR=1776911.00` |
| `SUR-15` | `5Cr+1,000` NEW 25% cap | Capped at 25% -> `surcharge=3645075.00`, `MR=0.00` |
| `SUR-16` | `6Cr` OLD full 37% | `0.37 * 17812500 = 6590625.00` |
| `SUR-17` | `3Cr` NEW pure `LTCG_112A` 15% cap | `0.15 * 3734375 = 560156.25` |
| `SUR-18` | `3Cr` OLD `1.5Cr normal + 1.5Cr STCG_111A` | Exclusion proviso (`TI_excl=1.5Cr<=2Cr`) -> both 15% = `1096875.00` |
| `SUR-19` | `6Cr` OLD `3Cr normal + 3Cr LTCG_112A` | Normal capped to 25% + 112A 15% -> `2763281.25` |
| `SUR-20` | `3Cr` NEW `VDA_115BBH + WINNINGS_115BB` | Uncapped special buckets -> full 25% = `2250000.00` |
| `SUR-21` | `6Cr` OLD `4Cr normal + 2Cr VDA_115BBH` | Uncapped VDA -> full 37% on both = `6590625.00` |
| `SUR-22` | Dual-threshold proviso MR (`2Cr+1,000` normal + `50L` 112A) | Proviso excess `1,000` caps jump -> `surcharge=931450.00`, `MR=557375.00` |
| `SUR-23` | `RD-SUR-01` `ORDER_DEPENDENT` | `799500.00` vs `alt=1207500.00` when `capped_15_income` omitted |
| `SUR-24` | `RD-SUR-02` `ORDER_DEPENDENT` | `700.00` vs `alt=875.00` when `tax_at_thresholds` omitted |
| `SUR-25` | Pure `LTCG_112A` at `50L+1,000` | Peels from `LTCG_112A` (`normal=0`) -> `875.00`, `MR=60075.00` |

## 6. Parameter Table (`params/FY2025-26.json`)
| ID | Value | Citation (ITA 1961) | Reading Level |
|---|---|---|---|
| `P_EXPECTED_PERIOD` | `FY2025-26` | `s.2(34)` | `CONTRACT_POLICY` |
| `P_EXPECTED_ACT` | `ITA_1961` | Income-tax Act, 1961 | `CONTRACT_POLICY` |
| `P_ALLOWED_REGIMES` | `["NEW", "OLD"]` | `s.115BAC(1A)` / regular | `OFFICIAL_SUMMARY_READ` |
| `P_ALLOWED_TAXPAYER_TYPES` | `["INDIVIDUAL"]` | `s.2(31)` | `CONTRACT_POLICY` |
| `P_ALLOWED_RESIDENCIES` | `["ROR", "RNOR", "NON_RESIDENT"]` | `s.6` | `CONTRACT_POLICY` |
| `L_SURCHARGE_BANDS_BY_REGIME` | `OLD 0/10/15/25/37%`; `NEW 0/10/15/25%` | Finance Act First Sched. Para A / `s.115BAC(1A)` | `OFFICIAL_SUMMARY_READ` |
| `L_NEW_SURCHARGE_MAX_RATE` | `0.25` | Finance Act `s.2` / First Sched. Proviso | `OFFICIAL_SUMMARY_READ` |
| `L_CAPPED_15_BUCKETS` | `STCG_111A, LTCG_112A, LTCG_112_NO_INDEX, LTCG_112_INDEXED_OPTION, DIVIDEND` | Finance Act First Sched. Provisos | `OFFICIAL_SUMMARY_READ` |
| `L_UNCAPPED_SPECIAL_BUCKETS` | `VDA_115BBH, WINNINGS_115BB` | Finance Act First Sched. Para A | `OFFICIAL_SUMMARY_READ` |
| `L_CAPPED_15_MAX_RATE` | `0.15` | Finance Act First Sched. Proviso | `OFFICIAL_SUMMARY_READ` |
| `L_TOP_NORMAL_MARGINAL_RATE` | `0.30` | `s.115BAC(1A)` >24L / Regular >10L | `OFFICIAL_SUMMARY_READ` |
| `L_SPECIAL_FLAT_RATES` | `111A:0.20, 112A/112_NI:0.125, 112_IDX:0.20, VDA/115BB/DIV:0.30` | `ss.111A, 112A, 112, 115BBH, 115BB` | `SECONDARY_SOURCE` |
| `RD-SUR-01` | `ESTIMATE_CAPPED_INCOME_FROM_TAX` | First Sched. exclusion proviso | `NEEDS_VERIFICATION` |
| `RD-SUR-02` | `NORMAL_ON_TOP` | Boundary inference stacking order | `NEEDS_VERIFICATION` |
| `P_MONEY_QUANTUM` | `0.01` | Product Policy | `CONTRACT_POLICY` |
| `P_MONEY_ROUNDING` | `ROUND_HALF_UP` | Product Policy | `CONTRACT_POLICY` |
| `P_MAX_ABS_AMOUNT` | `9999999999999.99` | Product Policy | `CONTRACT_POLICY` |
| `P_MAX_INPUT_BYTES` | `1048576` | Product Policy | `CONTRACT_POLICY` |
| `P_MAX_JSON_DEPTH` | `16` | Product Policy | `CONTRACT_POLICY` |
| `P_MAX_DIGIT_CHARS` | `64` | Product Policy | `CONTRACT_POLICY` |

## 7. Gap List (`GAPS.md`)
- `G-SUR-01` (**H**): Bare Finance Act PDF / First Schedule text not directly opened (`OFFICIAL_SUMMARY_READ` for slabs/15%/25% cap; `SECONDARY_SOURCE` / `NEEDS_VERIFICATION` for `RD-SUR-01..02`). Needs CA sign-off.
- `G-SUR-02` (**H**): Standalone calls without `tax_at_thresholds` cannot know exact basic-tax slab breakdown below `50L` if deductions/slabs mixed special rates; `LIABILITY_FY2526` passes exact `tax_at_thresholds` when integrated.
- `G-SUR-03` (**M**): `RETURN_INPUT_V1` v1.0 carries income screening flags, not upstream tax amounts (`UPSTREAM_TAX_INPUT_MISSING`).
- `G-SUR-04` (**M**): Marginal relief interaction when `capped_15_income` pushes `total_income` past `2Cr`/`5Cr` while `TI_excl_capped` later crosses `2Cr` simultaneously (`OQ-SUR-03`).
- `G-SUR-05` (**L**): Non-individual surcharge bands (HUF/AOP/domestic companies) excluded.
- `G-SUR-06` (**L**): `qa/namespaces.json` on `origin/main` predates 15-Dec-2026 DEV-04 prompt list.

## 8. Open Legal Questions for a CA (`OPEN_QUESTIONS.md`)
- `OQ-SUR-01`: Confirm FY2025-26 Finance Act 2025 preserves the 25% surcharge ceiling above Rs 5 crore under `s.115BAC(1A)` across all normal & uncapped (`115BBH`, `115BB`) heads.
- `OQ-SUR-02` (`RD-SUR-01`): Confirm whether standalone calls omitting `capped_15_income` should estimate it (`ESTIMATE_CAPPED_INCOME_FROM_TAX`) vs apply enhanced rates (`USE_TOTAL_INCOME_THRESHOLD`).
- `OQ-SUR-03`: Confirm dual-threshold proviso marginal relief ceiling (`excess = TI_excl_capped - 2Cr` on uncapped jump) preserving monotonicity.
- `OQ-SUR-04` (`RD-SUR-02`): Confirm standalone boundary-tax stacking order when `tax_at_thresholds` is omitted and both normal & special taxes are non-zero.

## 9. What I Did NOT Do
- Did NOT model non-individual surcharge tables (HUF, AOP, BOI, AJP, domestic/foreign companies, firms, co-operative societies).
- Did NOT compute slab tax, Section 87A rebate, or 4% Health & Education Cess (owned by `LIABILITY_FY2526`).
- Did NOT compute credits, advance tax, interest u/s 234A/234B/234C/234F, or ITR form selection (delivered separately in Z2, Z3, Z4).
- Did NOT obtain independent Chartered Accountant verification or sign-off (0 of 27 scenarios are CA-approved).
- Did NOT wire `SURCHARGE_FY2526` into `ASSEMBLER_FY2526` or `integration/engine` (owned by Team Lead / DEV-11).

## 10. Self-Check Output (Section 10)
```text
ZIP_BUILT: build/DEV-04_SURCHARGE_FY2526_M1_r2.zip entries=65
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 7 tests in 18.266s - OK)
FRESH_MANIFEST_RC: 0 MANIFEST OK (62 files)
FRESH_MUTATIONS_RC: 0 mutants planted: 26, killed: 24
```
Zip archive verified (`r2`) under `contrib/DEV-04/` and `rulepacks/SURCHARGE_FY2526/`, fixed `1980-01-01 00:00:00` timestamps, reproducible `ZIP_DEFLATED`, and `pack_intake.py` `7/7` PASS.
