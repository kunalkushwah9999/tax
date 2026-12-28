# CG_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/CG_FY2526/SPEC.md`: Bucket classification, s.70 loss rules, s.112A exemption, basic-exemption interplay note, and adapters.
- `rulepacks/CG_FY2526/DESIGN.md`: Architecture and 11 silent-failure modes mapped to catching tests.
- `rulepacks/CG_FY2526/DECISIONS.md`: Design decisions (`D-01`..`D-06`).
- `rulepacks/CG_FY2526/GAPS.md`: Open gaps (`G-CG-01`..`G-CG-08`) with H/M/L severities.
- `rulepacks/CG_FY2526/OPEN_QUESTIONS.md`: Open CA legal questions (`OQ-CG-01`..`OQ-CG-04`) with both numbers for `RD-CG-01..04`.
- `rulepacks/CG_FY2526/CHANGELOG.md`: Version `0.1.0` M1 changelog.
- `rulepacks/CG_FY2526/pack.json`: Machine-readable pack manifest (`DRAFT_UNAPPROVED`, all claims `false`).
- `rulepacks/CG_FY2526/params/FY2025-26.json`: Parameterized holding months, s.111A/s.112A eligibility, `125000.00` exemption limit, s.70 target buckets, `RD-CG-01..04`, and `product_policy`.
- `rulepacks/CG_FY2526/sources.json`: Source catalog with honest reading levels (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`, `NEEDS_VERIFICATION`).
- `rulepacks/CG_FY2526/reference_model.py`: Pure stdlib implementation (`run`, `run_json`, `compute`, `from_lotmatch_result`, `from_return_input`, `to_ici_part`).
- `rulepacks/CG_FY2526/scenarios.json`: 32 hand-derived test scenarios (`CG-01`..`CG-32`) written before running code.
- `rulepacks/CG_FY2526/examples/valid/*.json`: 12 valid input fixtures (`V01`..`V12`).
- `rulepacks/CG_FY2526/examples/invalid/*.json`: 12 invalid/blocked input fixtures (`I01`..`I12`).
- `rulepacks/CG_FY2526/test_pack.py`: `unittest` suite (32 hand vectors, `Fraction` oracle, 250 randomized property/conservation/order-independence cases, 1,000-row case, hostile inputs, missing-parameter checks, ICI 0.1.0 / RETURN_INPUT_V1 / sibling LOTMATCH tests).
- `rulepacks/CG_FY2526/check_mutations.py`: 25-mutant self-check running on isolated temporary copies.
- `rulepacks/CG_FY2526/make_manifest.py` & `MANIFEST.sha256`: Deterministic two-space pack-relative SHA-256 manifest (38 files).
- `contrib/DEV-02/CG_FY2526_M1_REPORT.md` & `CG_FY2526_M1_HANDOFF.md`: Delivery report and handoff note.

## 3. Baseline & Final Numbers
- **Baseline (measured on `origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `CG_FY2526`:**
  - `unittest` suite: **9 test methods OK** (in-repo, covering 32 hand vectors, 12 valid + 12 invalid fixtures, 250 randomized oracle/conservation/order-independence cases, 1,000-row stress case, hostile inputs, missing params, ICI/RETURN_INPUT_V1/LOTMATCH adapters).
  - Hand-derived vectors: **32** (`CG-01`..`CG-32`)
  - Mutants planted / killed: **25 / 25** (`mutants planted: 25, killed: 25`)
  - Manifest entries: **38** files

## 4. Exact Commands Run & Verbatim Summary Output
```text
python -I -B -m unittest discover -s rulepacks/CG_FY2526 -p "test*.py" -v
Ran 9 tests in 2.709s
OK

python -I -B rulepacks/CG_FY2526/make_manifest.py --check
manifest OK: 38 file(s)

python -I -B rulepacks/CG_FY2526/check_mutations.py
mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| CG-01 | All zero rows -> 0.00 buckets & 0.00 CF | `scenarios.json#CG-01` |
| CG-02..CG-03 | `STCG_111A` (`stt_paid=true`) vs `STCG_NORMAL` (`stt_paid=false`) | `scenarios.json#CG-02..03` |
| CG-04..CG-06 | `LTCG_112A` exemption at `124999.99`, `125000.00`, `125000.01` | `scenarios.json#CG-04..06` |
| CG-07..CG-08 | `LTCG_112_NO_INDEX` vs `LTCG_112_INDEXED_OPTION` | `scenarios.json#CG-07..08` |
| CG-09 | `SPECIFIED_MF_50AA` held 5y still deemed `SHORT` -> `STCG_NORMAL` | `scenarios.json#CG-09` |
| CG-10..CG-14 | Loss > gain, STCL->LTCG crossover, LTCL forbidden on STCG, mixed signs, simultaneous STCL+LTCL | `scenarios.json#CG-10..14` |
| CG-15..CG-19 | `RD-CG-01` inter-bucket order & `RD-CG-02` 112A threshold timing (ADR-011) | `scenarios.json#CG-15..19` |
| CG-20..CG-22 | `RD-CG-03` acquisition STT omitted vs explicit `false` vs Notif 60/2018 | `scenarios.json#CG-20..22` |
| CG-23..CG-27 | Same-day trade, leap-day 2024-02-29, leap-year 731d `RD-CG-04`, 12m boundary, MF units | `scenarios.json#CG-23..27` |
| CG-28..CG-30 | Ready matched rows, full 5-bucket mix, historical row exclusion | `scenarios.json#CG-28..30` |
| CG-31..CG-32 | `BROUGHT_FORWARD_UNSUPPORTED` & `INDEXATION_NOT_ALLOWED_FOR_BUCKET` | `scenarios.json#CG-31..32` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_HOLDING_MONTHS_*` (equity/MF/units/unlisted/other) | `12` / `24` / `0` | s.2(42A), s.50AA / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_111A_ELIGIBLE_CLASSES` | `["LISTED_EQUITY", "EQUITY_MF_UNITS", "LISTED_UNITS"]` | s.111A(1) / s.196 | `OFFICIAL_SUMMARY_READ` |
| `L_112A_ELIGIBLE_CLASSES` | `["LISTED_EQUITY", "EQUITY_MF_UNITS", "LISTED_UNITS"]` | s.112A(1) / s.198 | `OFFICIAL_SUMMARY_READ` |
| `L_112A_ACQ_STT_REQUIRED_CLASSES` | `["LISTED_EQUITY"]` | s.112A(1)(iii)(a) / s.198 | `OFFICIAL_SUMMARY_READ` |
| `L_112A_EXEMPTION_LIMIT` | `125000.00` | s.112A(2) proviso / s.198 | `OFFICIAL_SUMMARY_READ` |
| `L_STCG_111A_RATE` / `L_LTCG_112A_RATE` / `L_LTCG_112_*` | `0.20` / `0.125` / `0.125` / `0.20` | ss.111A, 112A, 112 / ss.196, 198, 197 | `OFFICIAL_SUMMARY_READ` |
| `L_STCL_ALLOWED_TARGET_BUCKETS` | all 5 CG buckets | s.70(2) / `UNMAPPED` | `SECONDARY_SOURCE` |
| `L_LTCL_ALLOWED_TARGET_BUCKETS` | 3 LTCG buckets | s.70(3) / `UNMAPPED` | `SECONDARY_SOURCE` |
| `RD-CG-01..04` | defaults `ASSESSEE_BENEFICIAL`, `LOSS_BEFORE_112A_EXEMPTION`, `ASSUME_ELIGIBLE_112A`, `CALENDAR_MONTHS` | ss.70, 112A, 2(42A) / `UNMAPPED` | `NEEDS_VERIFICATION` |

## 7. Gap List
- `G-CG-01` (H): No bare-Act `PRIMARY_TEXT_READ`; `RD-CG-01..04` await CA sign-off.
- `G-CG-02` (H): `RETURN_INPUT_V1` v1.0 lacks `capital_gains_rows`.
- `G-CG-03` (H): Brought-forward capital losses are `BROUGHT_FORWARD_UNSUPPORTED` in M1 (`BFCL_FY2526` models them).
- `G-CG-04` (M): `SETOFF_FY2526` compatibility with `normal_rate > 0` needs verification during Stage B wiring.
- `G-CG-05` (M): `CG_PROPERTY_FY2526` computes CII & pre-23-Jul-2024 property option before feeding `CG_FY2526`/`ICI`.
- `G-CG-06` (M): Basic-exemption shortfall absorption belongs to `LIABILITY_FY2526`.
- `G-CG-07` (L): `qa/verify_delivery.py` housekeeping for `contrib/DEV-02/*`.
- `G-CG-08` (L): Sandbox measurements only; NOT_REPRESENTATIVE.

## 8. Open Legal Questions for a CA
- `OQ-CG-01` (`RD-CG-01`): `ASSESSEE_BENEFICIAL` (`net_taxable_total` Rs 0.00 on `CG-15`) vs `REVERSE_BUCKET_ORDER` (Rs 1,00,000.00).
- `OQ-CG-02` (`RD-CG-02`): `LOSS_BEFORE_112A_EXEMPTION` (`CF LTCL` Rs 0.00 on `CG-17`/`CG-18`) vs `EXEMPTION_112A_BEFORE_LOSS` (`CF LTCL` Rs 1,00,000.00 / Rs 25,000.00).
- `OQ-CG-03` (`RD-CG-03`): Omitted `stt_paid_on_acquisition` on `LISTED_EQUITY` (`75,000.00` vs `2,00,000.00` on `CG-20`).
- `OQ-CG-04` (`RD-CG-04`): Leap-year 731d boundary (`STCG_NORMAL` vs `LTCG_112_NO_INDEX` on `CG-25`).

## 9. What I Did NOT Do
- Did NOT absorb brought-forward capital losses (`BROUGHT_FORWARD_UNSUPPORTED`, handled in `BFCL_FY2526`).
- Did NOT compute CII indexation or s.50C stamp duty (`CG_PROPERTY_FY2526`) or tax rates / basic exemption (`LIABILITY_FY2526`).
- Did NOT modify `taxdesk/`, `qa/`, `rulepacks/_contracts/`, or `LOTMATCH_FY2526`.

## 10. Section 10 Self-Check Output
```text
ZIP_BUILT: build/DEV-02_CG_FY2526_M1_r1.zip entries=41 bytes=56156
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 10 tests in 0.838s, OK; 2 repo-only tests skipped in isolated temp dir, 10/10 passed in-repo)
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25

python -m zipfile -l build/DEV-02_CG_FY2526_M1_r1.zip (41 entries, fixed 1980-01-01):
contrib/DEV-02/CG_FY2526_M1_HANDOFF.md         (2317)
contrib/DEV-02/CG_FY2526_M1_REPORT.md          (finalized)
rulepacks/CG_FY2526/CHANGELOG.md               (561)
rulepacks/CG_FY2526/DECISIONS.md               (2324)
rulepacks/CG_FY2526/DESIGN.md                  (2260)
rulepacks/CG_FY2526/GAPS.md                    (2583)
rulepacks/CG_FY2526/MANIFEST.sha256            (3918)
rulepacks/CG_FY2526/OPEN_QUESTIONS.md          (3202)
rulepacks/CG_FY2526/SPEC.md                    (5144)
rulepacks/CG_FY2526/check_mutations.py         (7444)
rulepacks/CG_FY2526/examples/invalid/I01_brought_forward_losses_unsupported.json (182)
rulepacks/CG_FY2526/examples/invalid/I02_indexation_without_option.json (258)
rulepacks/CG_FY2526/examples/invalid/I03_indexation_on_short_term.json (299)
rulepacks/CG_FY2526/examples/invalid/I04_missing_stt_paid_listed_equity.json (221)
rulepacks/CG_FY2526/examples/invalid/I05_term_date_mismatch.json (309)
rulepacks/CG_FY2526/examples/invalid/I06_sale_date_outside_fy.json (287)
rulepacks/CG_FY2526/examples/invalid/I07_float_money_proceeds.json (219)
rulepacks/CG_FY2526/examples/invalid/I08_negative_zero_cost.json (219)
rulepacks/CG_FY2526/examples/invalid/I09_stt_included_in_expenses.json (279)
rulepacks/CG_FY2526/examples/invalid/I10_duplicate_row_id.json (415)
rulepacks/CG_FY2526/examples/invalid/I11_unsupported_asset_class.json (218)
rulepacks/CG_FY2526/examples/invalid/I12_unknown_top_key.json (83)
rulepacks/CG_FY2526/examples/valid/V01_all_zero.json (63)
rulepacks/CG_FY2526/examples/valid/V02_stcg_111a_basic.json (288)
rulepacks/CG_FY2526/examples/valid/V03_ltcg_112a_exact_threshold_125k.json (327)
rulepacks/CG_FY2526/examples/valid/V04_ltcg_112a_threshold_plus_one_paisa.json (327)
rulepacks/CG_FY2526/examples/valid/V05_ltcg_112_indexed_option.json (345)
rulepacks/CG_FY2526/examples/valid/V06_loss_bigger_than_gain_stcl_cf.json (484)
rulepacks/CG_FY2526/examples/valid/V07_ltcl_cannot_offset_stcg.json (488)
rulepacks/CG_FY2526/examples/valid/V08_mixed_signs_two_buckets.json (911)
rulepacks/CG_FY2526/examples/valid/V09_order_dependent_rd_cg_01_112a_vs_112.json (640)
rulepacks/CG_FY2526/examples/valid/V10_order_dependent_rd_cg_02_112a_exemption_timing.json (405)
rulepacks/CG_FY2526/examples/valid/V11_leap_day_2024_02_29_unlisted.json (467)
rulepacks/CG_FY2526/examples/valid/V12_full_five_bucket_portfolio.json (975)
rulepacks/CG_FY2526/make_manifest.py           (2534)
rulepacks/CG_FY2526/pack.json                  (2021)
rulepacks/CG_FY2526/params/FY2025-26.json      (15254)
rulepacks/CG_FY2526/reference_model.py         (44325)
rulepacks/CG_FY2526/scenarios.json             (24801)
rulepacks/CG_FY2526/sources.json               (2857)
rulepacks/CG_FY2526/test_pack.py               (26570)
```

