# ITRFORM_SELECT_FY2526 M1 - REPORT (DRAFT_UNAPPROVED)

## 1. Verdict Claimed
`DRAFT_UNAPPROVED`, ready for lead review (`approved=false`, `ca_reviewed=false`, `filing_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `production_ready=false`, `public_release_authorized=false`). No CA sign-off exists today.

## 2. What Was Built
- `rulepacks/ITRFORM_SELECT_FY2526/SPEC.md` - Interface, input schema, statutory Rule 12 form selection rules (`ITR-1..4`), and ADR-011 readings.
- `rulepacks/ITRFORM_SELECT_FY2526/DESIGN.md` - Decimal & boolean-safe decision engine, strict cross-field invariants, and `ORDER_DEPENDENT` evaluator.
- `rulepacks/ITRFORM_SELECT_FY2526/DECISIONS.md` - Design decisions `D-ITR-01..04`.
- `rulepacks/ITRFORM_SELECT_FY2526/GAPS.md` - Known gaps `G-ITR-01..04` with H/M/L severities.
- `rulepacks/ITRFORM_SELECT_FY2526/OPEN_QUESTIONS.md` - Open legal questions `OQ-ITR-01..04` for human CA verification.
- `rulepacks/ITRFORM_SELECT_FY2526/CHANGELOG.md` - Initial `0.1.0` changelog.
- `rulepacks/ITRFORM_SELECT_FY2526/pack.json` - Pack descriptor with cited parameters and all 8 `false` claims.
- `rulepacks/ITRFORM_SELECT_FY2526/sources.json` - Sources (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`).
- `rulepacks/ITRFORM_SELECT_FY2526/params/FY2025-26.json` - Parameterized statutory ceilings & readings for `FY2025-26` (`AY2026-27`).
- `rulepacks/ITRFORM_SELECT_FY2526/reference_model.py` - Pure stdlib engine (`run`, `compute`, `run_json`, `from_return_input`, `to_ici_part`).
- `rulepacks/ITRFORM_SELECT_FY2526/scenarios.json` - `33` hand-derived vectors (`ITR-01..ITR-33`).
- `rulepacks/ITRFORM_SELECT_FY2526/examples/valid/*.json` & `examples/invalid/*.json` - `12` valid and `12` invalid `.input.json`/`.output.json` fixture pairs (`V01..V12`, `I01..I12`).
- `rulepacks/ITRFORM_SELECT_FY2526/test_pack.py` - `6` top-level `unittest` methods covering all `33` hand scenarios, independent decision-table oracle, `12+12` examples, `300`-case randomized property/monotonicity/exclusivity tests (`seed=12345`), hostile inputs, parameter deletion fail-closed tests, AST no-float check, and `RETURN_INPUT_V1` / `ICI 0.1` adapters.
- `rulepacks/ITRFORM_SELECT_FY2526/check_mutations.py` - `30`-mutant suite on temporary copies (`100%` killed).
- `rulepacks/ITRFORM_SELECT_FY2526/make_manifest.py` & `MANIFEST.sha256` - Both-ways SHA-256 manifest (`62` files).
- `contrib/DEV-04/ITRFORM_SELECT_FY2526_M1_REPORT.md` & `ITRFORM_SELECT_FY2526_M1_HANDOFF.md`.

## 3. Baseline and Final Numbers
- **Python runtime:** Python 3.14.3 (`python -I -B`)
- **Final unit tests:** `6` top-level `unittest` methods passing (`0` skipped, `0` failures):
  - `33` hand-derived vectors (`ITR-01..ITR-33`) matching both `reference_model.py` and the independent oracle
  - `12` valid + `12` invalid `.input.json`/`.output.json` fixture pairs
  - `300` randomized seed-12345 oracle/exclusivity/monotonicity property tests
  - Hostile inputs (incl. `"1200000.00\n"`, `bool` as `int`, `HUF`/`FIRM`/`COMPANY`, duplicate JSON keys, floats, unknown fields), all `22` parameter deletion fail-closed tests, AST no-float scan, and adapters
- **Pack Intake Gate (`integration/engine/pack_intake.py`):** `PACK INTAKE: ITRFORM_SELECT_FY2526 -> PASS` (`7/7` checks, `10` cited param/reading items verified).
- **Mutation result:** `mutants planted: 30, killed: 30` (`0` surviving mutants, `100%` kill rate).
- **Manifest coverage:** `62` files verified both ways (`MANIFEST OK`).

## 4. Commands Run and Real Output
```text
python -I -B -m unittest discover -s rulepacks/ITRFORM_SELECT_FY2526 -p 'test*.py' -v
Ran 6 tests in 0.835s
OK

python -I -B integration/engine/pack_intake.py rulepacks/ITRFORM_SELECT_FY2526
PACK INTAKE: ITRFORM_SELECT_FY2526 -> PASS

python -I -B rulepacks/ITRFORM_SELECT_FY2526/make_manifest.py --check
MANIFEST OK (62 files)

python -I -B rulepacks/ITRFORM_SELECT_FY2526/check_mutations.py
mutants planted: 30, killed: 30
```

## 5. Hand-Derived Vector Table (`ITR-01 .. ITR-33`)
| ID | Scenario Summary | Expected |
|---|---|---|
| `ITR-01` | Simple salaried `ROR`, `TI=12L` | `ITR-1` (`[ITR-1, ITR-2, ITR-3]`) |
| `ITR-02` | Exact `TI=50,00,000.00` inclusive | `ITR-1` |
| `ITR-03` | `TI=50,00,000.01` (+1 paisa) | `ITR-2` (`[ITR-2, ITR-3]`) |
| `ITR-04` | `LTCG s.112A=1,25,000.00` (no loss/other CG) | `ITR-1` |
| `ITR-05` | `LTCG s.112A=1,25,000.01` (> 1.25L) | `ITR-2` |
| `ITR-06` | `STCG s.111A` (`has_other_capital_gains=true`) | `ITR-2` |
| `ITR-07` | Two house properties (`RD-ITR-01` Notif 45/2026) | `ITR-1`, `ORDER_DEPENDENT` (`alt ITR-2`) |
| `ITR-08` | Three house properties | `ITR-2` (unconditional) |
| `ITR-09` | Agricultural income `5000.00` inclusive | `ITR-1` |
| `ITR-10` | Agricultural income `5000.01` | `ITR-2` |
| `ITR-11` | `RNOR` residency (salary only) | `ITR-2` |
| `ITR-12` | `NON_RESIDENT` with presumptive business | `ITR-3` (`[ITR-3]`) |
| `ITR-13` | Company director | `ITR-2` |
| `ITR-14` | Unlisted equity shares + 44ADA | `ITR-3` |
| `ITR-15` | Foreign assets + deferred ESOP tax | `ITR-2` |
| `ITR-16` | Capital loss carry-forward | `ITR-2` |
| `ITR-17` | Brought-forward business/speculative loss | `ITR-3` |
| `ITR-18` | `44AD` `1.5Cr` turnover, `TI=15L` | `ITR-4` (`[ITR-4, ITR-3]`) |
| `ITR-19` | Digital `44AD` `2.8Cr <= 3Cr` (`OLD` regime) | `ITR-4`, `form_10iea_context_relevant=true` |
| `ITR-20` | `44AD` `2.2Cr` without `cash<=5%` (> `2Cr`) | `ITR-3` |
| `ITR-21` | Digital `44ADA` `75L` inclusive + `112A 1.25L` | `ITR-4` |
| `ITR-22` | `44ADA` `75,00,000.01` receipts | `ITR-3` |
| `ITR-23` | `44AE` `10` goods carriages inclusive | `ITR-4` |
| `ITR-24` | `44AE` `11` goods carriages | `ITR-3` |
| `ITR-25` | `FNO_TRADING` (`s.43(5)` proviso) | `ITR-3` |
| `ITR-26` | Firm partner remuneration (`s.28(v)`) | `ITR-3` |
| `ITR-27` | Investor VDA (`s.115BBH`, `vda_is_business=false`) | `ITR-2` |
| `ITR-28` | `44AD` with `s.194N` TDS (`RD-ITR-02`) | `ITR-4`, `ORDER_DEPENDENT` (`alt ITR-3`) |
| `ITR-29` | Lottery/horse race `s.115BB` | `ITR-2` |
| `ITR-30` | Special rate `s.115BBE` | `ITR-2` |
| `ITR-31` | `44AD` exact `2,00,00,000.00` standard cap | `ITR-4` |
| `ITR-32` | `44AD` exact `3,00,00,000.00` digital cap | `ITR-4` |
| `ITR-33` | Salaried with `s.194N` TDS | `ITR-2` |

## 6. Parameter Table (`params/FY2025-26.json`)
| ID | Value | Citation (ITA 1961) | Reading Level |
|---|---|---|---|
| `L_SIMPLIFIED_ALLOWED_RESIDENCIES` | `["ROR"]` | Rule 12(1)(a)/(ca) | `OFFICIAL_SUMMARY_READ` |
| `L_ITR1_4_MAX_TOTAL_INCOME` | `5000000.00` | Rule 12(1)(a)/(ca) | `OFFICIAL_SUMMARY_READ` |
| `L_ITR1_4_MAX_AGRO_INCOME` | `5000.00` | Rule 12(1)(a)(iv)/(ca) | `OFFICIAL_SUMMARY_READ` |
| `L_ITR1_4_MAX_112A_LTCG` | `125000.00` | Rule 12 & `s.112A` | `OFFICIAL_SUMMARY_READ` |
| `L_44AD_MAX_TURNOVER_STD` | `20000000.00` | `s.44AD` Expl.(b) | `OFFICIAL_SUMMARY_READ` |
| `L_44AD_MAX_TURNOVER_DIGITAL` | `30000000.00` | `s.44AD` Proviso | `OFFICIAL_SUMMARY_READ` |
| `L_44ADA_MAX_RECEIPTS_STD` | `5000000.00` | `s.44ADA(1)` | `OFFICIAL_SUMMARY_READ` |
| `L_44ADA_MAX_RECEIPTS_DIGITAL` | `7500000.00` | `s.44ADA(1)` Proviso | `OFFICIAL_SUMMARY_READ` |
| `L_44AE_MAX_CARRIAGES` | `10` | `s.44AE(1)` | `OFFICIAL_SUMMARY_READ` |
| `RD-ITR-01` | `TWO_HOUSE_PROPERTIES` | Rule 12 (Notif 45/2026) | `NEEDS_VERIFICATION` |
| `RD-ITR-02` | `ALLOW_ITR4_FOR_PRESUMPTIVE` | Rule 12(1)(ca) & `s.194N` | `NEEDS_VERIFICATION` |

## 7. Gap List (`GAPS.md`)
- `G-ITR-01` (**H**): Bare Notification `45/2026` Gazette PDF & AY2026-27 schema not directly inspected; `RD-ITR-01..02` sit at `NEEDS_VERIFICATION`.
- `G-ITR-02` (**M**): Non-individual returns (`HUF`/`FIRM`/`LLP`/`COMPANY`) fail closed (`UNSUPPORTED_TAXPAYER_TYPE`).
- `G-ITR-03` (**M**): `s.115BBDA`, `s.89A`, clubbing of minor income, and `ITR-U` (`s.139(8A)`) outside M1.
- `G-ITR-04` (**L**): `RETURN_INPUT_V1` requires `context` disambiguating `total_income`, `business_mode`, and `112A`/`other_cg`.

## 8. Open Questions (`OPEN_QUESTIONS.md`)
- `OQ-ITR-01..04`: Gazette text confirmation on `2` house properties in Notif `45/2026`, `s.194N` in `ITR-4`, zero-net `112A` edge handling, and concurrent `44AD`+`44ADA` filings.

## 9. What I Did NOT Do
- Did NOT model `HUF`, `FIRM`, `LLP`, `COMPANY`, or `TRUST` returns (`ITR-5`/`6`/`7`).
- Did NOT generate actual CBDT ITR XML/JSON utility payloads.
- Did NOT obtain independent CA sign-off (`0/33` CA-approved).

## 10. Self-Check Summary
Pack archive `build/DEV-04_ITRFORM_SELECT_FY2526_M1_r1.zip` built and verified in an isolated temporary directory (`unittest`, `make_manifest.py --check`, `check_mutations.py`, strict ASCII/LF/leak scan).
