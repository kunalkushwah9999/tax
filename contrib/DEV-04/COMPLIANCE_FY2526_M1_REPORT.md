# COMPLIANCE_FY2526 M1 - REPORT (DRAFT_UNAPPROVED)

## 1. Verdict Claimed
`DRAFT_UNAPPROVED`, ready for lead review (`approved=false`, `ca_reviewed=false`, `filing_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `production_ready=false`, `public_release_authorized=false`). No CA sign-off exists today.

## 2. What Was Built
- `rulepacks/COMPLIANCE_FY2526/SPEC.md` - Interface and statutory specification (`ss. 234A/234B/234C/234F/244A`, `Rule 119A`).
- `rulepacks/COMPLIANCE_FY2526/DESIGN.md` - Rational `Fraction` arithmetic design and calendar-month Rule 119A stepper.
- `rulepacks/COMPLIANCE_FY2526/DECISIONS.md` - Decisions `D-COMP-01..05`.
- `rulepacks/COMPLIANCE_FY2526/GAPS.md` - Gaps `G-COMP-01..05` with H/M/L severities.
- `rulepacks/COMPLIANCE_FY2526/OPEN_QUESTIONS.md` - Open legal questions `OQ-COMP-01..04`.
- `rulepacks/COMPLIANCE_FY2526/CHANGELOG.md` - Initial `0.1.0` changelog.
- `rulepacks/COMPLIANCE_FY2526/pack.json` - Pack metadata with cited parameter summaries and all 8 `false` claims.
- `rulepacks/COMPLIANCE_FY2526/sources.json` - Sources (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`).
- `rulepacks/COMPLIANCE_FY2526/params/FY2025-26.json` - Dated FY2025-26 parameters with citations and honest reading levels.
- `rulepacks/COMPLIANCE_FY2526/reference_model.py` - Pure stdlib engine (`run`, `run_json`, `compute`, `from_return_input`, `to_ici_part`).
- `rulepacks/COMPLIANCE_FY2526/scenarios.json` - 28 hand-derived vectors (`COMP-01..COMP-28`).
- `rulepacks/COMPLIANCE_FY2526/examples/valid/*.json` & `examples/invalid/*.json` - 12 valid and 12 invalid `.input.json`/`.output.json` fixture pairs.
- `rulepacks/COMPLIANCE_FY2526/test_pack.py` - Unit suite, independent `Fraction` oracle, 260 seed-12345 randomized property checks, hostile inputs, parameter deletion fail-closed checks, AST no-float verification, and adapters.
- `rulepacks/COMPLIANCE_FY2526/check_mutations.py` - 29-mutant suite on temporary pack copies.
- `rulepacks/COMPLIANCE_FY2526/make_manifest.py` & `MANIFEST.sha256` - Both-ways SHA-256 manifest (`62` files).
- `contrib/DEV-04/COMPLIANCE_FY2526_M1_REPORT.md` & `COMPLIANCE_FY2526_M1_HANDOFF.md`.

## 3. Baseline and Final Numbers
- **Python runtime:** Python 3.14.3 (`python -I -B`)
- **Final unit tests:** `5` top-level `unittest` methods passing (`0` skipped, `0` failures):
  - `28` hand-derived vectors (`COMP-01..COMP-28`) matched identically by `reference_model.py` and the independent `fractions.Fraction` oracle
  - `12` valid + `12` invalid `.input.json`/`.output.json` fixture pairs (`test_valid_and_invalid_examples`)
  - `260` randomized seed-12345 oracle/monotonicity/permutation/base-100 property checks + Rule 119A direct boundary assertions
  - Hostile inputs, all `26` runtime parameter deletion fail-closed tests, AST no-float check, and `ICI 0.1` / `RETURN_INPUT_V1` adapters
- **Pack Intake Gate (`integration/engine/pack_intake.py`):** `PACK INTAKE: COMPLIANCE_FY2526 -> PASS` (`7/7` checks).
- **Mutation result:** `mutants planted: 29, killed: 28` (`1` documented equivalent mutant: `M03_234a_due_date_exclusive` changing `if filing_date <= due_date:` to `<` is equivalent because `_rule_119a_months(due_date, filing_date)` returns `0` when equal). Non-equivalent kill rate: `28/28` (`100%`).
- **Manifest coverage:** `62` files verified both ways (`MANIFEST OK`).

## 4. Commands Run and Real Output
```text
python -I -B -m unittest discover -s rulepacks/COMPLIANCE_FY2526 -p 'test*.py' -v
Ran 5 tests in 1.512s
OK

python -I -B integration/engine/pack_intake.py rulepacks/COMPLIANCE_FY2526
PACK INTAKE: COMPLIANCE_FY2526 -> PASS

python -I -B rulepacks/COMPLIANCE_FY2526/make_manifest.py --check
MANIFEST OK (62 files)

python -I -B rulepacks/COMPLIANCE_FY2526/check_mutations.py
EQUIVALENT MUTANTS (documented in REPORT): ['M03_234a_due_date_exclusive']
mutants planted: 29, killed: 28
```

## 5. Hand-Derived Vector Table (`COMP-01 .. COMP-28`)
| ID | What It Checks | Derivation / Expected |
|---|---|---|
| `COMP-01` | Filed on due date `2026-07-31` | Full TDS `109200` -> `0.00` |
| `COMP-02` | One day late `2026-08-01` | `234A 200 + 234B 1000 + 234C 1010 + 234F 5000 = 7210.00` |
| `COMP-03` | `2026-07-31` -> `2026-08-31` inclusive | Exact `1m` `234A` = `90.00`, `total=5090.00` |
| `COMP-04` | `2026-07-31` -> `2026-09-01` +1 day | `2m` `234A` = `180.00`, `total=5180.00` |
| `COMP-05` | Mid-month `2026-09-15` -> `2026-10-15` | Exact `1m` `234A` = `50.00` |
| `COMP-06` | Mid-month `2026-09-15` -> `2026-10-16` | `2m` `234A` = `100.00` |
| `COMP-07` | Adv tax on exact due dates | `15/45/75/100%` -> `0.00` |
| `COMP-08` | Shortfall `0.01` across all dates | Rule 119A floors `< Rs 100` to `0.00` |
| `COMP-09` | Shortfall `99.99` | Floor `100` -> `0.00` (`234A=0.00`) |
| `COMP-10` | Shortfall `100.00` | Floor `100` -> `100.00` (`234A=1.00`) |
| `COMP-11` | `12%` (Jun 15) & `36%` (Sep 15) safe harbor | Safe harbors met -> `234C=0.00` |
| `COMP-12` | Miss `12%` by `0.01` (`11999.99`) | Shortfall from `15%` (`3000 * 3%`) = `90.00` |
| `COMP-13` | `2026-03-20` advance tax | Clears `90%` `234B=0.00`, still `234C=250.00` |
| `COMP-14` | Below `90%` (`89999` / `100000`) | `234B 400.00` (`4m`) + `234C 100.00` = `500.00` |
| `COMP-15` | `s.208` `9999.99` `< 10,000` | Exempt from `234B/234C` -> `0.00` |
| `COMP-16` | `s.208` exact `10000.00` | Liable -> `234B 400 + 234C 505 = 905.00` |
| `COMP-17` | Senior citizen no business (`s.207`) | Exempt -> `234B=0.00, 234C=0.00` |
| `COMP-18` | Senior citizen with business | Liable -> `234B 8000 + 234C 10100 = 18100.00` |
| `COMP-19` | Presumptive `44AD/44ADA` Mar 15 | Single installment -> `0.00` |
| `COMP-20` | `s.234C(1)` CG event First Proviso | `Dec 20` CG paid `Mar 15` -> `0.00` |
| `COMP-21` | `s.234B(2)` mid-year SAT step-down | `May 10` `60k` reduces Jun-Jul -> `234B=2800.00` |
| `COMP-22` | `s.234F` `TI=500000.00` late | Reduced `1000.00` fee |
| `COMP-23` | `s.234F` `TI=500000.01` late | High `5000.00` fee |
| `COMP-24` | `RD-COMP-01` `ORDER_DEPENDENT` SAT post-due | `234A 1500` vs `500` (`11525.00` vs `alt 10525.00`) |
| `COMP-25` | `s.244A` timely refund (`7m`) | `100000 * 0.5% * 7 = 3500.00`, net `103500.00` |
| `COMP-26` | `s.244A` belated refund (`3m`) + `234F` | From `filing_date` -> `1500.00`, net `96500.00` |
| `COMP-27` | `RD-COMP-02` `ORDER_DEPENDENT` below BEL | `0.00` vs `alt 1000.00` |
| `COMP-28` | `s.244A` `<10%` refund threshold | Refund `5000 < 10%` -> `interest_244a=0.00` |

## 6. Parameter Table (`params/FY2025-26.json`)
| ID | Value | Citation (ITA 1961) | Reading Level |
|---|---|---|---|
| `L_234A_MONTHLY_RATE` | `0.01` | `s.234A(1)` | `OFFICIAL_SUMMARY_READ` |
| `L_234B_MONTHLY_RATE` / `_SAFE_THRESHOLD_RATIO` | `0.01` / `0.90` | `s.234B(1)` | `OFFICIAL_SUMMARY_READ` |
| `L_ADVANCE_TAX_MIN_LIABILITY` | `10000.00` | `s.208` | `OFFICIAL_SUMMARY_READ` |
| `L_234C_SCHEDULE_STANDARD` | `15%/45%/75%/100%` (`12/36%` safe) | `s.211 / s.234C(1)` | `OFFICIAL_SUMMARY_READ` |
| `L_234C_SCHEDULE_PRESUMPTIVE` | `2026-03-15` (`100%`) | `s.44AD / s.44ADA` | `OFFICIAL_SUMMARY_READ` |
| `L_RULE_119A_BASE_STEP` | `100.00` | `Rule 119A` | `OFFICIAL_SUMMARY_READ` |
| `L_234F_FEE_*` | `1000.00` (`<=5L`) / `5000.00` | `s.234F` | `OFFICIAL_SUMMARY_READ` |
| `L_244A_MONTHLY_RATE` / `_MIN_REFUND_RATIO` | `0.005` / `0.10` | `s.244A(1)(a)` | `OFFICIAL_SUMMARY_READ` |
| `RD-COMP-01` / `RD-COMP-02` | `REDUCE_ONLY_SAT_BY_DUE_DATE` / `EXEMPT_BELOW_BASIC_EXEMPTION` | `s.234A` / `s.234F` | `NEEDS_VERIFICATION` |

## 7. Gap List (`GAPS.md`)
- `G-COMP-01` (**H**): Statutory bare Act text not opened; parameters rely on `OFFICIAL_SUMMARY_READ` and `SECONDARY_SOURCE`.
- `G-COMP-02` (**M**): Foreign tax credit `s.90/91` and MAT/AMT credits excluded.
- `G-COMP-03` (**M**): `RD-COMP-01` (*Prannoy Roy* SC stop-clock vs portal) requires CA confirmation (`OQ-COMP-01`).
- `G-COMP-04` (**M**): Taxpayer-delay exclusion (`s.244A(2)`) not separately input-modeled.
- `G-COMP-05` (**L**): Updated return `140B` additional tax excluded.

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
`OQ-COMP-01` (`RD-COMP-01` `11525.00` vs `10525.00`), `OQ-COMP-02` (`RD-COMP-02` `0.00` vs `1000.00`), `OQ-COMP-03` (`s.234B(2)` SAT allocation order), `OQ-COMP-04` (`s.208` exact `10,000.00` edge).

## 9. What I Did NOT Do
- Did NOT model updated returns (`s.139(8A)` / `s.140B`), `MAT`/`AMT` (`s.115JC`), or foreign tax credit `s.90/91`.
- Did NOT wire `COMPLIANCE_FY2526` into `ASSEMBLER_FY2526` or `integration/engine`.
- Did NOT obtain independent CA sign-off (`0` cases approved).

## 10. Self-Check Output (Section 10)
```text
ZIP_BUILT: build/DEV-04_COMPLIANCE_FY2526_M1_r1.zip entries=65
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 5 tests in 1.331s - OK)
FRESH_MANIFEST_RC: 0 MANIFEST OK (62 files)
FRESH_MUTATIONS_RC: 0 mutants planted: 29, killed: 28
```
Zip archive entries verified via `python -m zipfile -l build/DEV-04_COMPLIANCE_FY2526_M1_r1.zip` (`65` files under `contrib/DEV-04/` and `rulepacks/COMPLIANCE_FY2526/`, fixed `1980-01-01 00:00:00` timestamps).
