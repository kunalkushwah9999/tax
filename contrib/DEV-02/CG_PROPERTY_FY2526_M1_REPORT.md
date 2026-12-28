# CG_PROPERTY_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/CG_PROPERTY_FY2526/SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `CHANGELOG.md`, `pack.json`, `sources.json`
- `rulepacks/CG_PROPERTY_FY2526/params/FY2025-26.json`: Full CBDT CII table (`2001-02 = 100` to `2025-26 = 376`), s.50C tolerance, 2001 base date, 23-Jul-2024 cutoff, rates, `RD-CGP-01..03`, and `product_policy`.
- `rulepacks/CG_PROPERTY_FY2526/reference_model.py`: Pure stdlib implementation + Section 8 adapters (`from_return_input`, `to_ici_part`).
- `rulepacks/CG_PROPERTY_FY2526/scenarios.json`: 22 hand-derived scenarios (`PV-01`..`PV-22`).
- `rulepacks/CG_PROPERTY_FY2526/examples/{valid,invalid}/*.json`: 12 valid + 12 invalid fixtures.
- `rulepacks/CG_PROPERTY_FY2526/test_pack.py`: `unittest` suite with `Fraction` oracle, 240 randomized cases, CII missing checks, hostile inputs, missing-parameter checks, ICI 0.1.0 & RETURN_INPUT_V1 adapters.
- `rulepacks/CG_PROPERTY_FY2526/check_mutations.py`: 25-mutant check on isolated copies.
- `rulepacks/CG_PROPERTY_FY2526/make_manifest.py` & `MANIFEST.sha256`.
- `contrib/DEV-02/CG_PROPERTY_FY2526_M1_REPORT.md` & `CG_PROPERTY_FY2526_M1_HANDOFF.md`.

## 3. Baseline & Final Numbers
- **Baseline (`origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `CG_PROPERTY_FY2526`:** `22` hand-derived vectors (`PV-01..PV-22`), `12` valid + `12` invalid examples, `240` randomized property-oracle cases, `8/8` in-repo tests (`0.354s`), `7/7` executed + `1` skipped in fresh zip unpack (`0.308s`, `_contracts` not in single-pack zip), `25/25` mutants killed, `38` manifest files verified, `41` zip entries (`51263` bytes initially, updated after report fill).

## 4. Exact Commands Run & Verbatim Summary Output
```text
python.exe -I -B -m unittest discover -s rulepacks/CG_PROPERTY_FY2526 -v
-> Ran 8 tests in 0.354s | OK

python.exe -I -B rulepacks/CG_PROPERTY_FY2526/make_manifest.py
-> wrote MANIFEST.sha256: 38 file(s)

python.exe -I -B build/pack_dev02.py CG_PROPERTY_FY2526
-> SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
-> FRESH_UNITTEST_RC: 0 | Ran 8 tests in 0.308s | OK (skipped=1)
-> FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
-> FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| PV-01 | Empty list -> 0.00 | `scenarios.json#PV-01` |
| PV-02 | Short-term property <= 24m -> `STCG_NORMAL` | `scenarios.json#PV-02` |
| PV-03..PV-04 | s.50C exact 110.00% vs 110% + Rs 0.01 | `scenarios.json#PV-03..04` |
| PV-05..PV-07 | Pre-2001 FMV vs actual cost & 2001 SDV proviso cap | `scenarios.json#PV-05..07` |
| PV-08..PV-09 | Pre-2001 ignored improvements & unrounded fractional CII terms | `scenarios.json#PV-08..09` |
| PV-10..PV-11 | Resident pre-23-Jul-2024 20% indexed vs 12.5% unindexed option | `scenarios.json#PV-10..11` |
| PV-12..PV-14 | Post-cutoff 24m SHORT, `OTHER_LONG_TERM_ASSET`, `NON_RESIDENT` exclusion | `scenarios.json#PV-12..14` |
| PV-15 | `RD-CGP-02` positive unindexed vs negative indexed gain | `scenarios.json#PV-15` |
| PV-16..PV-18 | Leap-day `2024-02-29` & 731d `RD-CGP-03` | `scenarios.json#PV-16..18` |
| PV-19..PV-22 | Mixed STCL+LTCG, explicit `RD-CGP-01` override, 2001-03-31 boundary, pre-acq imp block | `scenarios.json#PV-19..22` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_HOLDING_MONTHS_PROPERTY` | `24` | s.2(42A) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_BASE_DATE` / `L_BASE_FY` | `2001-04-01` / `2001-02` | s.55(2)(b), s.48 / s.90, s.72 | `OFFICIAL_SUMMARY_READ` |
| `L_50C_TOLERANCE_PERCENT` | `10` | s.50C(1) third proviso / s.78 | `SECONDARY_SOURCE` |
| `L_PROPERTY_OPTION_CUTOFF_ACQ_DATE` | `2024-07-23` | s.112(1)(a) second proviso / s.197 | `SECONDARY_SOURCE` |
| `L_RATE_112_NO_INDEX` / `L_RATE_112_INDEXED` | `0.125` / `0.20` | s.112(1)(a) / s.197 | `OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE` |
| `L_CII_TABLE` | `2001-02: 100 .. 2025-26: 376` | s.48 Expl. (v), Notif. 70/2025 / s.72 | `OFFICIAL_SUMMARY_READ` |
| `RD-CGP-01..03` | `LOWER_TAX_AUTO`, `FLOORED_ZERO_TAX_CAP`, `CALENDAR_MONTHS` | ss.112(1)(a), 48, 2(42A) / s.197 | `NEEDS_VERIFICATION` |

## 7. Gap List
- `G-CGP-01` (H): No bare-Act `PRIMARY_TEXT_READ`; `RD-CGP-01..03` await CA review.
- `G-CGP-02` (H): `RETURN_INPUT_V1` v1.0 lacks property CG array (`CAPITAL_GAINS_PROPERTY_INPUT_MISSING`).
- `G-CGP-03` (M): Agreement-date s.50C proviso & DVO valuation not modelled separately.
- `G-CGP-04` (M): `s.49(1)` inherited/gift previous owner period/cost not flagged separately.
- `G-CGP-05` (M): Co-ownership split & s.54/54EC/54F reinvestment exemptions handled externally (`CG_EXEMPT_FY2526`).
- `G-CGP-06` (L): `qa/namespaces.json` on `origin/main` predates 15-Dec-2026 prompt (`CG_PROPERTY_FY2526`).
- `G-CGP-07` (L): Sandbox measurements only; NOT_REPRESENTATIVE.

## 8. Open Legal Questions for a CA
- `OQ-CGP-01` (`RD-CGP-01`): 12.5% unindexed (`Rs 70,00,000.00`) vs 20% indexed (`Rs 32,45,508.98`) on `PV-10`.
- `OQ-CGP-02` (`RD-CGP-02`): Proviso negative indexed gain floor (`0.00` vs `9,21,259.84` LTCL on `PV-15`).
- `OQ-CGP-03` (`RD-CGP-03`): Leap-year 731d boundary (`STCG_NORMAL` vs `LTCG_112_NO_INDEX` on `PV-18`).

## 9. What I Did NOT Do
- Did NOT compute s.54/54EC/54F reinvestment exemptions (`CG_EXEMPT_FY2526`).
- Did NOT compute slab tax, surcharge, or basic exemption interplay (`LIABILITY_FY2526`).
- Did NOT verify against bare-Act PDFs or obtain CA approval.

## 10. Section 10 Self-Check Output
```text
Archive: build/DEV-02_CG_PROPERTY_FY2526_M1_r1.zip (41 entries)
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 8 tests in 0.308s, OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
Zip members: 38 rulepacks/CG_PROPERTY_FY2526/* files + 38-file MANIFEST.sha256 + 2 contrib/DEV-02/CG_PROPERTY_FY2526_M1_{REPORT,HANDOFF}.md files (all LF, fixed timestamp 1980-01-01, SHA-256 verified).
```
