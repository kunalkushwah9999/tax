# ESOP_RSU_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/ESOP_RSU_FY2526/SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `CHANGELOG.md`, `pack.json`, `sources.json`
- `rulepacks/ESOP_RSU_FY2526/params/FY2025-26.json`: `12m`/`24m` post-FA2024 holding params, `L_112A_EXEMPT_THRESHOLD`, `L_STARTUP_DEFERRAL_SUPPORTED = false`, INR currency requirement, `RD-ESOP-01..02`.
- `rulepacks/ESOP_RSU_FY2526/reference_model.py`: Pure stdlib `s.17(2)(vi)` perquisite (`perquisite_taxable`), `s.49(2AA)` sale capital gains with user-supplied FMV & `valuation_source_note`, `s.70` intra-pack set-off, Section 8 adapters.
- `rulepacks/ESOP_RSU_FY2526/scenarios.json`: 18 hand-derived vectors (`ES-01..ES-18`).
- `rulepacks/ESOP_RSU_FY2526/examples/{valid,invalid}/*.json`: 12 valid + 12 invalid fixtures.
- `rulepacks/ESOP_RSU_FY2526/test_pack.py`: `unittest` suite with `Fraction` oracle, 240 randomized property cases, hostile checks, param fail-closed/override tests, AST guard, ICI 0.1.0 & RETURN_INPUT_V1 adapters.
- `rulepacks/ESOP_RSU_FY2526/check_mutations.py`: 25-mutant check on isolated copies.
- `rulepacks/ESOP_RSU_FY2526/make_manifest.py` & `MANIFEST.sha256`.
- `contrib/DEV-02/ESOP_RSU_FY2526_M1_REPORT.md` & `ESOP_RSU_FY2526_M1_HANDOFF.md`.

## 3. Baseline & Final Numbers
- **Baseline (`origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `ESOP_RSU_FY2526`:** `18` hand-derived vectors (`ES-01..ES-18`), `12` valid + `12` invalid examples, `240` randomized `Fraction`-oracle/permutation cases, `9/9` in-repo tests (`0.441s`), `8/8` executed + `1` skipped in fresh zip unpack (`0.412s`, `_contracts` not in single-pack zip), `25/25` mutants killed, `38` manifest files verified, `41` zip entries (`48967` bytes initially, updated with report text).

## 4. Exact Commands Run & Verbatim Summary Output
```text
python.exe -I -B -m unittest discover -s rulepacks/ESOP_RSU_FY2526 -p 'test*.py' -v
-> Ran 9 tests in 0.441s | OK

python.exe -I -B rulepacks/ESOP_RSU_FY2526/make_manifest.py
-> wrote MANIFEST.sha256: 38 file(s)

python.exe -I -B rulepacks/ESOP_RSU_FY2526/check_mutations.py
-> mutants planted: 25, killed: 25

python.exe -I -B build/pack_dev02.py ESOP_RSU_FY2526
-> SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
-> FRESH_UNITTEST_RC: 0 | Ran 9 tests in 0.412s | OK (skipped=1)
-> FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
-> FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| ES-01 | Empty allotments/sales -> 0.00 | `scenarios.json#ES-01` |
| ES-02 | Listed ESOP exercise in FY2025-26 (`perquisite_taxable` only) | `scenarios.json#ES-02` |
| ES-03 | Same-FY RSU exercise + sell-to-cover short sale (`STCG_111A`) | `scenarios.json#ES-03` |
| ES-04..ES-05 | Prior-FY listed exercise -> `0` perq, `LTCG_112A` with vs without Rs 1.25L threshold | `scenarios.json#ES-04..05` |
| ES-06..ES-07 | Foreign NASDAQ RSU: 18m SHORT (`STCG_NORMAL`) vs >24m LONG (`LTCG_112_NO_INDEX`) | `scenarios.json#ES-06..07` |
| ES-08 | Unlisted Indian ESOP w/ Rule 3(9) merchant banker report | `scenarios.json#ES-08` |
| ES-09..ES-10 | Listed 12m anniversary exact boundary (SHORT vs +1d LONG) | `scenarios.json#ES-09..10` |
| ES-11 | `RD-ESOP-01` leap-731d `ORDER_DEPENDENT` | `scenarios.json#ES-11` |
| ES-12 | Underwater exercise (0.00 perq, `RD-ESOP-02` `ORDER_DEPENDENT`) | `scenarios.json#ES-12` |
| ES-13 | Fractional RSUs (`0.3333`) end-only `ROUND_HALF_UP` | `scenarios.json#ES-13` |
| ES-14..ES-18 | Partial sales, off-market without STT, day-0 sell-to-cover, s.70 setoff, sweat equity at 1.25L cap | `scenarios.json#ES-14..18` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_HOLDING_MONTHS_LISTED_INDIA` | `12` | s.2(42A) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_UNLISTED_OR_FOREIGN` | `24` | s.2(42A) FA2024 / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_112A_EXEMPT_THRESHOLD` | `125000.00` | s.112A(2)(a) / s.198 | `SECONDARY_SOURCE` |
| `L_ALLOW_INTRA_LOSS_SETOFF` | `true` | s.70(2),(3) / `UNMAPPED` | `SECONDARY_SOURCE` |
| `L_STARTUP_DEFERRAL_SUPPORTED` | `false` | s.17(2)(vi), s.192(1C), s.80-IAC | `SECONDARY_SOURCE` |
| `RD-ESOP-01` / `RD-ESOP-02` | `CALENDAR_MONTHS` / `FMV_ONLY_S49_2AA` | s.2(42A) / s.49(2AA) | `NEEDS_VERIFICATION` |
| `P_REQUIRED_CURRENCY` | `INR` | External Rule 115 FX conversion | `CONTRACT_POLICY` |

## 7. Gap List
- `G-ESOP-01` (H): Bare-Act / Rule 3(8)-(9) PDFs not opened (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`).
- `G-ESOP-02` (H): `RETURN_INPUT_V1` v1.0 lacks ESOP schedules (`STARTUP_DEFERRAL_NOT_MODELLED` / `ESOP_SCHEDULE_MISSING`).
- `G-ESOP-03` (M): Eligible 80-IAC startup ESOP deferral u/s `192(1C)` blocked cleanly (`SCOPE_BLOCKED`).
- `G-ESOP-04` (M): Rule 115 FX conversion, Schedule FA, and Form 67 FTC outside scope.
- `G-ESOP-05` (M): Shared annual Rs 1,25,000 `s.112A` threshold requires orchestrator disabling local 112A deduction when aggregating with `CG_FY2526`.
- `G-ESOP-06` (L): `qa/namespaces.json` on `origin/main` predates `ESOP_RSU_FY2526`.

## 8. Open Legal Questions for a CA
- `OQ-ESOP-01` (`RD-ESOP-01`): `CALENDAR_MONTHS` vs `EXACT_DAYS_365_730` leap-day holding boundary (`ES-11`).
- `OQ-ESOP-02`: Broker day-0 `sell-to-cover` withholding spread/fee loss reporting.
- `OQ-ESOP-03` (`RD-ESOP-02`): Underwater exercise (`FMV < strike`) cost basis u/s `49(2AA)` (`ES-12`).
- `OQ-ESOP-04`: Orchestrator handshake between `SALPERQ`/`SALARY` and `ESOP_RSU_FY2526` `perquisite_taxable`.

## 9. What I Did NOT Do
- Did NOT compute Rule 3(8)/(9) FMV or Rule 115 SBI TTBR FX rates.
- Did NOT model s.192(1C) eligible startup deferral or Schedule FA disclosures.
- Did NOT obtain CA review (`DRAFT_UNAPPROVED`).

## 10. Section 10 Self-Check Output
```text
Archive: build/DEV-02_ESOP_RSU_FY2526_M1_r1.zip (41 entries)
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 9 tests in 0.412s, OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
Zip members: 38 rulepacks/ESOP_RSU_FY2526/* files + 38-file MANIFEST.sha256 + 2 contrib/DEV-02/ESOP_RSU_FY2526_M1_{REPORT,HANDOFF}.md files (all LF, fixed timestamp 1980-01-01, SHA-256 verified).
```
