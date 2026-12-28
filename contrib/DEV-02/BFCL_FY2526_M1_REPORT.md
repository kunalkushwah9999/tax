# BFCL_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/BFCL_FY2526/SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `CHANGELOG.md`, `pack.json`, `sources.json`
- `rulepacks/BFCL_FY2526/params/FY2025-26.json`: Legal params (`L_BFCL_CARRY_FORWARD_YEARS = 8`, `STCL`/`LTCL` targets, `VDA_115BBH` no-setoff, `s.80` timely return rule), `RD-BFCL-01..03`, `P_BUCKET_ORDERS`, and policy ceilings.
- `rulepacks/BFCL_FY2526/reference_model.py`: Pure stdlib s.74 FIFO set-off, 8-AY expiry (`AY2017-18` expired prior, `AY2018-19` final year), s.80 belated ADR-011 handling, s.115BBH(2) VDA isolation, optional CY loss append, Section 8 adapters (`from_return_input`, `to_ici_part`).
- `rulepacks/BFCL_FY2526/scenarios.json`: 18 hand-derived vectors (`BF-01..BF-18`).
- `rulepacks/BFCL_FY2526/examples/{valid,invalid}/*.json`: 12 valid + 12 invalid fixtures.
- `rulepacks/BFCL_FY2526/test_pack.py`: `unittest` suite with `Fraction` oracle, 240 randomized property/permutation/monotonicity cases, hostile inputs, missing-param checks, custom-param verification, AST guard, ICI 0.1.0 & RETURN_INPUT_V1 adapters.
- `rulepacks/BFCL_FY2526/check_mutations.py`: 25-mutant check on isolated copies.
- `rulepacks/BFCL_FY2526/make_manifest.py` & `MANIFEST.sha256`.
- `contrib/DEV-02/BFCL_FY2526_M1_REPORT.md` & `BFCL_FY2526_M1_HANDOFF.md`.

## 3. Baseline & Final Numbers
- **Baseline (`origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `BFCL_FY2526`:** `18` hand-derived vectors (`BF-01..BF-18`), `12` valid + `12` invalid examples, `240` randomized `Fraction`-oracle property cases, `9/9` in-repo tests (`0.891s`), `8/8` executed + `1` skipped in fresh zip unpack (`0.861s`, `_contracts` not in single-pack zip), `25/25` mutants killed, `38` manifest files verified, `41` zip entries (`51414` bytes initially, updated with report text).

## 4. Exact Commands Run & Verbatim Summary Output
```text
python.exe -I -B -m unittest discover -s rulepacks/BFCL_FY2526 -p 'test*.py' -v
-> Ran 9 tests in 0.891s | OK

python.exe -I -B rulepacks/BFCL_FY2526/make_manifest.py
-> wrote MANIFEST.sha256: 38 file(s)

python.exe -I -B rulepacks/BFCL_FY2526/check_mutations.py
-> mutants planted: 25, killed: 25

python.exe -I -B build/pack_dev02.py BFCL_FY2526
-> SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
-> FRESH_UNITTEST_RC: 0 | Ran 9 tests in 0.861s | OK (skipped=1)
-> FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
-> FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| BF-01 | Empty gains & empty lots -> 0.00 | `scenarios.json#BF-01` |
| BF-02 | STCL offsets STCG buckets then flows to LTCG_112A | `scenarios.json#BF-02` |
| BF-03 | LTCL offsets LTCG only, never STCG | `scenarios.json#BF-03` |
| BF-04 | FIFO by assessment year invariant to array shuffle | `scenarios.json#BF-04` |
| BF-05 | Year-8 (`AY2018-19`) partial set-off + end-of-year expiry | `scenarios.json#BF-05` |
| BF-06 | `> 8` AY (`AY2017-18`) expired prior to `AY2026-27` | `scenarios.json#BF-06` |
| BF-07 | Year-8 (`AY2018-19`) with zero gain expires in full | `scenarios.json#BF-07` |
| BF-08 | 4-AY waterfall (`AY2017-18..AY2025-26`) | `scenarios.json#BF-08` |
| BF-09..BF-10 | Belated s.80 default (`DISALLOW_BELATED`) vs explicit `ALLOW_PROVISIONAL` (`RD-BFCL-01`) | `scenarios.json#BF-09..10` |
| BF-11 | `CONDONED_119_2B` allowed with audit info | `scenarios.json#BF-11` |
| BF-12 | `s.115BBH(2)` VDA_115BBH untouched by BFCL | `scenarios.json#BF-12` |
| BF-13 | `RD-BFCL-02` bucket priority `ORDER_DEPENDENT` | `scenarios.json#BF-13` |
| BF-14 | `RD-BFCL-03` Year-8 STCL vs newer LTCL on LTCG `ORDER_DEPENDENT` | `scenarios.json#BF-14` |
| BF-15 | Mixed STCL + LTCL across STCG & LTCG | `scenarios.json#BF-15` |
| BF-16..BF-17 | Current-year loss append (`ON_TIME` vs `BELATED`) | `scenarios.json#BF-16..17` |
| BF-18 | Max ceiling `9999999999999.99` - `0.01` exact paise | `scenarios.json#BF-18` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_BFCL_CARRY_FORWARD_YEARS` | `8` | s.74(2) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_BFCL_STCL_TARGET_BUCKETS` | `STCG_NORMAL, STCG_111A, LTCG_*` | s.74(1)(a) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_BFCL_LTCL_TARGET_BUCKETS` | `LTCG_112_INDEXED_OPTION, LTCG_112_NO_INDEX, LTCG_112A` | s.74(1)(b) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_BFCL_NO_SETOFF_BUCKETS` | `["VDA_115BBH"]` | s.115BBH(2) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_BFCL_REQUIRES_TIMELY_RETURN` | `true` | s.80 r.w. s.139(1),(3) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `RD-BFCL-01` | `DISALLOW_BELATED` (alt `ALLOW_PROVISIONAL`) | s.80, s.139(4), s.119(2)(b) | `MEMORY_ONLY` |
| `RD-BFCL-02` / `RD-BFCL-03` | `TAX_RATE_DESCENDING` / `RESTRICTED_LTCL_FIRST` | s.74(1) | `NEEDS_VERIFICATION` |

## 7. Gap List
- `G-BFCL-01` (H): Bare-Act PDFs not directly opened (`OFFICIAL_SUMMARY_READ` / `MEMORY_ONLY` / `NEEDS_VERIFICATION`); `ITA_2025` `UNMAPPED`.
- `G-BFCL-02` (H): `RETURN_INPUT_V1` v1.0 lacks prior-AY BFCL schedule (`BROUGHT_FORWARD_LEDGER_MISSING`).
- `G-BFCL-03` (M): `s.112A` Rs 1,25,000 exemption vs BFCL absorption order depends on upstream `CG_FY2526` output convention.
- `G-BFCL-04` (M): Updated return (`s.139(8A)`) and partial rectification edge cases excluded.
- `G-BFCL-05` (L): Individual scope only (`HUF`/firm/company excluded).
- `G-BFCL-06` (L): `qa/namespaces.json` on `origin/main` predates `BFCL_FY2526`.

## 8. Open Legal Questions for a CA
- `OQ-BFCL-01` (`RD-BFCL-01`): Scope of `ALLOW_PROVISIONAL` vs hard disallowance under `s.80` for `BELATED` historical losses.
- `OQ-BFCL-02` (`RD-BFCL-03`): Consuming Year-8 expiring `STCL` (`AY2018-19`) ahead of newer `LTCL` (`AY2024-25`) on LTCG (`BF-14`).
- `OQ-BFCL-03` (`RD-BFCL-02`): Ordering `LTCG_112A` relative to `LTCG_112_NO_INDEX` near the Rs 1,25,000 exemption threshold.
- `OQ-BFCL-04`: Upstream integration order between `CG_FY2526` and `BFCL_FY2526` in `RETURN_INPUT_V1` Stage B.

## 9. What I Did NOT Do
- Did NOT model non-CG brought-forward losses (`HP`, `business`, `speculative`, `35AD`, `74A`).
- Did NOT model `s.139(8A)` updated returns, appeals, or clubbing.
- Did NOT open bare-Act PDFs or obtain CA sign-off (`DRAFT_UNAPPROVED`).

## 10. Section 10 Self-Check Output
```text
Archive: build/DEV-02_BFCL_FY2526_M1_r1.zip (41 entries)
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 9 tests in 0.861s, OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
Zip members: 38 rulepacks/BFCL_FY2526/* files + 38-file MANIFEST.sha256 + 2 contrib/DEV-02/BFCL_FY2526_M1_{REPORT,HANDOFF}.md files (all LF, fixed timestamp 1980-01-01, SHA-256 verified).
```
