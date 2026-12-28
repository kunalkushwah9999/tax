# CG_EXEMPT_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/CG_EXEMPT_FY2526/SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `CHANGELOG.md`, `pack.json`, `sources.json`
- `rulepacks/CG_EXEMPT_FY2526/params/FY2025-26.json`: Sourced `ss.54, 54F, 54EC, 54B` caps (`10 Cr`, `2 Cr` two-house, `50 L` 54EC), windows (`1y/2y/3y/6m`), eligible buckets, and `RD-CGX-01..02`.
- `rulepacks/CG_EXEMPT_FY2526/reference_model.py`: Pure stdlib reinvestment exemption evaluator, exact rational `s.54F` proportioning, CGAS timely-deposit rule, fail-closed unsourced sections, post-filing lock-in non-tracking notice, Section 8 adapters.
- `rulepacks/CG_EXEMPT_FY2526/scenarios.json`: 18 hand-derived vectors (`EX-01..EX-18`).
- `rulepacks/CG_EXEMPT_FY2526/examples/{valid,invalid}/*.json`: 12 valid + 12 invalid fixtures.
- `rulepacks/CG_EXEMPT_FY2526/test_pack.py`: `unittest` suite with `Fraction` oracle, 240 randomized property cases, hostile checks, param fail-closed/override checks, AST guard, ICI 0.1.0 & RETURN_INPUT_V1 adapters.
- `rulepacks/CG_EXEMPT_FY2526/check_mutations.py`: 25-mutant check on isolated temp copies.
- `rulepacks/CG_EXEMPT_FY2526/make_manifest.py` & `MANIFEST.sha256`.
- `contrib/DEV-02/CG_EXEMPT_FY2526_M1_REPORT.md` & `CG_EXEMPT_FY2526_M1_HANDOFF.md`.

## 3. Baseline & Final Numbers
- **Baseline (`origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `CG_EXEMPT_FY2526`:** `18` hand-derived vectors (`EX-01..EX-18`), `12` valid + `12` invalid examples, `240` randomized `Fraction`-oracle/permutation cases, `9/9` in-repo tests (`0.731s`), `8/8` executed + `1` skipped in fresh zip unpack (`0.577s`, `_contracts` not in single-pack zip), `25/25` mutants killed, `38` manifest files verified, `41` zip entries (`47515` bytes initially, updated with report text).

## 4. Exact Commands Run & Verbatim Summary Output
```text
python.exe -I -B -m unittest discover -s rulepacks/CG_EXEMPT_FY2526 -p 'test*.py' -v
-> Ran 9 tests in 0.731s | OK

python.exe -I -B rulepacks/CG_EXEMPT_FY2526/make_manifest.py
-> wrote MANIFEST.sha256: 38 file(s)

python.exe -I -B rulepacks/CG_EXEMPT_FY2526/check_mutations.py
-> mutants planted: 25, killed: 25

python.exe -I -B build/pack_dev02.py CG_EXEMPT_FY2526
-> SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
-> FRESH_UNITTEST_RC: 0 | Ran 9 tests in 0.577s | OK (skipped=1)
-> FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
-> FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| EX-01 | Empty gains & claims -> 0.00 | `scenarios.json#EX-01` |
| EX-02..EX-03 | s.54 partial purchase & exact 12m pre-sale boundary | `scenarios.json#EX-02..03` |
| EX-04 | s.54 Finance Act 2023 Rs 10 crore ceiling | `scenarios.json#EX-04` |
| EX-05..EX-06 | s.54 CGAS timely vs late (`cgas_deposited_on_time`) | `scenarios.json#EX-05..06` |
| EX-07..EX-08 | s.54 two-house option at Rs 1.8Cr OK vs Rs 2Cr+0.01 disallowed | `scenarios.json#EX-07..08` |
| EX-09..EX-12 | s.54F full, proportionate `500k/3`, 10Cr pre-proportion cap, >1 house block | `scenarios.json#EX-09..12` |
| EX-13..EX-15 | s.54EC 6m exact deadline, 6m+1d late, 50L aggregate & `RD-CGX-02` | `scenarios.json#EX-13..15` |
| EX-16 | s.54B STCG urban agri land + timely CGAS | `scenarios.json#EX-16` |
| EX-17 | `RD-CGX-01` pre-sale construction `ORDER_DEPENDENT` | `scenarios.json#EX-17` |
| EX-18 | Multi-claim bucket ceiling prevents negative taxable gain | `scenarios.json#EX-18` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_SUPPORTED_SECTIONS` | `54, 54F, 54EC, 54B` | ss.54, 54F, 54EC, 54B / ss.82, 86, 85 | `OFFICIAL_SUMMARY_READ` |
| `L_54_MAX_COST_CAP` | `100000000.00` | s.54(1) proviso / s.82 | `SECONDARY_SOURCE` |
| `L_54_TWO_HOUSE_GAIN_CAP` | `20000000.00` | s.54(1) first proviso / s.82 | `SECONDARY_SOURCE` |
| `L_54F_MAX_COST_CAP` | `100000000.00` | s.54F(1) proviso / s.86 | `OFFICIAL_SUMMARY_READ` |
| `L_54EC_MAX_CAP` | `5000000.00` | s.54EC(1) second proviso / s.85 | `OFFICIAL_SUMMARY_READ` |
| `L_PURCHASE_BEFORE/AFTER` | `12m / 24m` | ss.54(1), 54F(1), 54B(1) / `UNMAPPED` | `SECONDARY_SOURCE` / `OFFICIAL_SUMMARY_READ` |
| `L_54EC_WINDOW_MONTHS` | `6m` | s.54EC(1) / s.85 | `OFFICIAL_SUMMARY_READ` |
| `RD-CGX-01` / `RD-CGX-02` | `STRICT_POST_TRANSFER_ONLY` / `HIGHEST_TAX_RATE_BUCKET_FIRST` | ss.54, 54F, 54EC | `NEEDS_VERIFICATION` |

## 7. Gap List
- `G-CGX-01` (H): Bare-Act PDFs not opened (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE` / `NEEDS_VERIFICATION`).
- `G-CGX-02` (H): `RETURN_INPUT_V1` v1.0 lacks Schedule CG reinvestment claims (`EXEMPTION_SCHEDULE_MISSING`).
- `G-CGX-03` (M): Post-filing 3y/5y lock-in & unutilized CGAS clawback not tracked across future AYs.
- `G-CGX-04` (M): Unsourced sections (`54D`, `54G`, `54GA`, `54GB`, `54EE`) blocked cleanly (`UNSUPPORTED_EXEMPTION_SECTION`).
- `G-CGX-05` (M): Ordering between `s.54F` on `LTCG_112A` and annual Rs 1,25,000 threshold needs pipeline spec.
- `G-CGX-06` (L): `qa/namespaces.json` on `origin/main` predates `CG_EXEMPT_FY2526`.

## 8. Open Legal Questions for a CA
- `OQ-CGX-01` (`RD-CGX-01`): Construction commenced before sale (`EX-17`).
- `OQ-CGX-02` (`RD-CGX-02`): Aggregate 50L `54EC` allocation priority (`EX-15`).
- `OQ-CGX-03`: Ordering `s.54F` against `s.112A` Rs 1,25,000 exemption threshold.
- `OQ-CGX-04`: Priority between simultaneous `s.54` + `s.54EC` claims exceeding single property gain.

## 9. What I Did NOT Do
- Did NOT model unsourced sections (`54D`, `54G`, `54GA`, `54GB`, `54EE`) or track post-filing lock-in.
- Did NOT compute slab rates, surcharge, or basic exemption (`LIABILITY_FY2526`).
- Did NOT obtain CA sign-off (`DRAFT_UNAPPROVED`).

## 10. Section 10 Self-Check Output
```text
Archive: build/DEV-02_CG_EXEMPT_FY2526_M1_r1.zip (41 entries)
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 9 tests in 0.577s, OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
Zip members: 38 rulepacks/CG_EXEMPT_FY2526/* files + 38-file MANIFEST.sha256 + 2 contrib/DEV-02/CG_EXEMPT_FY2526_M1_{REPORT,HANDOFF}.md files (all LF, fixed timestamp 1980-01-01, SHA-256 verified).
```
