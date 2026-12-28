# LOTMATCH_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/LOTMATCH_FY2526/SPEC.md`: Input/output schema, scope blocks, matching/grandfathering/rounding rules, and worked examples.
- `rulepacks/LOTMATCH_FY2526/DESIGN.md`: Architecture, Decimal precision pipeline, and 12 silent-failure modes mapped to catching tests.
- `rulepacks/LOTMATCH_FY2526/DECISIONS.md`: Numbered design decisions (`D-01`..`D-08`) covering rounding, optional sale ID, buy-expense inclusion, `AVERAGE_COST` block, and leap-year months.
- `rulepacks/LOTMATCH_FY2526/GAPS.md`: Open gaps (`G-LM-01`..`G-LM-10`) with H/M/L severities.
- `rulepacks/LOTMATCH_FY2526/OPEN_QUESTIONS.md`: Open CA legal questions (`OQ-LM-01`..`OQ-LM-04`) with both numbers for `RD-LM-01`.
- `rulepacks/LOTMATCH_FY2526/CHANGELOG.md`: Version `0.1.0` M1 changelog.
- `rulepacks/LOTMATCH_FY2526/pack.json`: Machine-readable pack manifest (`DRAFT_UNAPPROVED`, all claims `false`, parameter files, scope blocks).
- `rulepacks/LOTMATCH_FY2526/params/FY2025-26.json`: Parameterized holding periods, matching methods, s.55(2)(ac) grandfathering rules, `RD-LM-01` reading, and `product_policy` limits.
- `rulepacks/LOTMATCH_FY2526/sources.json`: Source catalog with honest reading levels (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`, `NEEDS_VERIFICATION`).
- `rulepacks/LOTMATCH_FY2526/reference_model.py`: Pure Python stdlib implementation (`run`, `run_json`, `compute`, `from_return_input`, `to_ici_part`).
- `rulepacks/LOTMATCH_FY2526/scenarios.json`: 25 hand-derived test scenarios (`LM-01`..`LM-25`) written before running code.
- `rulepacks/LOTMATCH_FY2526/examples/valid/*.json`: 12 valid input fixtures (`V01`..`V12`).
- `rulepacks/LOTMATCH_FY2526/examples/invalid/*.json`: 12 invalid/blocked input fixtures (`I01`..`I12`).
- `rulepacks/LOTMATCH_FY2526/test_pack.py`: `unittest` suite (hand-derived vectors, exact `fractions.Fraction` oracle, hostile inputs, >= 200 per property seeded tests, 1,000-row scale test, ICI/RETURN_INPUT_V1 contract tests, AST scan, missing-param fail-closed tests).
- `rulepacks/LOTMATCH_FY2526/check_mutations.py`: 25-mutant self-check running on isolated temporary copies.
- `rulepacks/LOTMATCH_FY2526/make_manifest.py` & `MANIFEST.sha256`: Deterministic two-space pack-relative SHA-256 manifest (38 files).
- `contrib/DEV-02/LOTMATCH_FY2526_M1_REPORT.md` & `LOTMATCH_FY2526_M1_HANDOFF.md`: Delivery report and handoff note.

## 3. Baseline & Final Numbers
- **Baseline (measured on `origin/main` `69fb91c`, Python 3.14.3):**
  - `rulepacks/_contracts/ICI_0_1`: 51 tests OK (0.270s)
  - `rulepacks/DEDVIA_FY2526`: 211 tests OK (2.454s)
  - `rulepacks/HPOS_FY2526`: 96 tests OK (0.191s)
  - `rulepacks/LIABILITY_FY2526`: 35 tests OK (0.215s)
  - `rulepacks/ASSEMBLER_FY2526`: 10 tests OK (0.546s)
  - `integration/run_all_tests.py`: 16/16 suites PASSED, 221 tests (`failed=[]`)
- **Final numbers for `LOTMATCH_FY2526`:**
  - `unittest` suite: **13 test methods OK** (in-repo and fresh-unzip; includes 25 hand-derived scenarios, 12 valid + 12 invalid examples, 250 randomized oracle/conservation/idempotence/order-independence cases, 220 randomized grandfathering monotonicity cases, 1,000-lot/1,000-sale scale case, hostile inputs, missing-parameter checks, and ICI/RETURN_INPUT_V1 contract adapter tests)
  - Hand-derived vectors: **25** (`LM-01`..`LM-25`)
  - Mutants planted / killed: **25 / 25** (`mutants planted: 25, killed: 25`)
  - Manifest entries: **38** files

## 4. Exact Commands Run & Verbatim Summary Output
```text
python -I -B -m unittest discover -s rulepacks/LOTMATCH_FY2526 -p "test*.py" -v
Ran 13 tests in 2.396s
OK

python -I -B rulepacks/LOTMATCH_FY2526/make_manifest.py --check
manifest OK: 38 file(s)

python -I -B rulepacks/LOTMATCH_FY2526/check_mutations.py
mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| LM-01 | Empty lots & empty sales -> zero totals | `scenarios.json#LM-01` |
| LM-02 | Partial FIFO lot sale with proportional buy & sell expenses | `scenarios.json#LM-02` |
| LM-03 | Many lots one sale + one lot many sales | `scenarios.json#LM-03` |
| LM-04 | Exact 12-month boundary (`2024-05-10` -> `2025-05-10`) -> `SHORT` | `scenarios.json#LM-04` |
| LM-05 | 12m + 1 day (`2024-05-10` -> `2025-05-11`) -> `LONG` | `scenarios.json#LM-05` |
| LM-06 | Unlisted shares 24-month `LONG` vs `SHORT` | `scenarios.json#LM-06` |
| LM-07 | Leap-day `2024-02-29` unlisted 24m clamp (`2026-02-28` SHORT vs `2026-03-01` LONG) | `scenarios.json#LM-07` |
| LM-08 | Leap-year 366d ADR-011 `RD-LM-01` (`2024-02-15` -> `2025-02-15`) | `scenarios.json#LM-08` |
| LM-09 | Zero mid-way rounding (`3 * 33.333333 -> 100.00` vs `99.99`) | `scenarios.json#LM-09` |
| LM-10 | Same-day buy & sell (`holding_days=0`, `SAME_DAY_BUY_SELL_CHECK`) | `scenarios.json#LM-10` |
| LM-11 | Same-day buy/sell with earlier lot -> FIFO consumes older lot first | `scenarios.json#LM-11` |
| LM-12 | 3-decimal fractional MF units (`10.125`, `1.875`) + `ROUND_HALF_UP` | `scenarios.json#LM-12` |
| LM-13 | `SPECIFIC_ID` explicit lot selection + `SPECIFIC_ID_DEMAT_CHECK` | `scenarios.json#LM-13` |
| LM-14 | Chronological `SELL_EXCEEDS_HOLDING` (later purchase ignored) | `scenarios.json#LM-14` |
| LM-15 | `CORPORATE_ACTION_NOT_MODELLED` scope block | `scenarios.json#LM-15` |
| LM-16..LM-21 | All 6 strict orderings of `(A, F, S)` under s.55(2)(ac) (`2018-01-31` inclusive) | `scenarios.json#LM-16..21` |
| LM-22 | Pre-2018 nil-cost bonus & tie case under s.55(2)(ac) | `scenarios.json#LM-22` |
| LM-23 | `AVERAGE_COST_NOT_PERMITTED` scope block | `scenarios.json#LM-23` |
| LM-24 | Unsorted inputs, omitted sale IDs, 1-paisa and 12-digit edge proceeds | `scenarios.json#LM-24` |
| LM-25 | `RD-LM-01` override to `EXACT_DAYS_365_730` (`ORDER_DEPENDENT` preserved) | `scenarios.json#LM-25` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_HOLDING_MONTHS_LISTED_EQUITY` | `12` | s.2(42A) first proviso / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_EQUITY_MF_UNITS` | `12` | s.2(42A) first proviso / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_LISTED_UNITS` | `12` | s.2(42A) first proviso / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_LISTED_OTHER_SECURITY` | `12` | s.2(42A) first proviso / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_UNLISTED_SHARES` | `24` | s.2(42A) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_MONTHS_OTHER_UNITS_24M` | `24` | s.2(42A) / `UNMAPPED` | `NEEDS_VERIFICATION` |
| `L_DEFAULT_MATCHING_METHOD` | `FIFO` | s.45(2A), Circular 704 & 768 / `UNMAPPED` | `SECONDARY_SOURCE` |
| `L_ALLOWED_MATCHING_METHODS` | `["FIFO", "SPECIFIC_ID"]` | s.45(2A), Circular 704 & 768 / `UNMAPPED` | `SECONDARY_SOURCE` |
| `L_AVERAGE_COST_ALLOWED_CLASSES` | `[]` | s.45(2A), Circular 768 / `UNMAPPED` | `SECONDARY_SOURCE` |
| `L_GRANDFATHERING_CUTOFF_ACQ_DATE` | `2018-01-31` | s.55(2)(ac) / s.90 (`NEEDS_VERIFICATION`) | `OFFICIAL_SUMMARY_READ` |
| `L_GRANDFATHERING_SALE_MIN_DATE` | `2018-04-01` | s.112A(1), s.55(2)(ac) / s.90, s.198 | `OFFICIAL_SUMMARY_READ` |
| `L_GRANDFATHERING_ELIGIBLE_CLASSES` | `["LISTED_EQUITY", "EQUITY_MF_UNITS", "LISTED_UNITS"]` | s.55(2)(ac), s.112A / s.90, s.198 | `OFFICIAL_SUMMARY_READ` |
| `L_GRANDFATHERING_RULE` | `HIGHER_OF_ACTUAL_AND_LOWER_OF_FMV_AND_SALE` | s.55(2)(ac) / s.90 | `OFFICIAL_SUMMARY_READ` |
| `L_GRANDFATHERING_REQUIRES_LONG_TERM` | `true` | s.55(2)(ac) / s.90 | `OFFICIAL_SUMMARY_READ` |
| `L_HOLDING_DAYS_THRESHOLD_ALT` | `{"12": "365", "24": "730"}` | s.2(42A) alt reading / `UNMAPPED` | `NEEDS_VERIFICATION` |
| `RD-LM-01` | default `CALENDAR_MONTHS` | s.2(42A) / `UNMAPPED` | `NEEDS_VERIFICATION` |

## 7. Gap List
- `G-LM-01` (H): No bare-Act `PRIMARY_TEXT_READ` opened; `citation_2025` for s.2(42A)/s.45(2A) is `UNMAPPED`; `RD-LM-01` awaits CA answer.
- `G-LM-02` (H): `RETURN_INPUT_V1` v1.0 lacks lot/sale arrays (`from_return_input` emits `CAPITAL_GAINS_LOT_INPUT_MISSING` when `screening.capital_gains == true` without `capital_gains_lotmatch`).
- `G-LM-03` (H): `to_ici_part` cannot emit non-zero ICI 0.1.0 buckets directly without `CG_FY2526` classification & set-off (`CG_CLASSIFICATION_REQUIRED`).
- `G-LM-04` (M): Corporate actions (bonus/splits/demergers) are `SCOPE_BLOCKED CORPORATE_ACTION_NOT_MODELLED`.
- `G-LM-05` (M): Per-pair `ROUND_HALF_UP` rounding of proportional expenses can produce a 1-paisa residual across uneven fractional splits.
- `G-LM-06` (M): Multi-demat-account isolation is caller-scoped via single-account invocations.
- `G-LM-07` (M): Same-day buy/sell assumes delivery unless screened out as s.43(5) intraday speculative (`SAME_DAY_BUY_SELL_CHECK`).
- `G-LM-08` (M): `s.50AA` specified mutual funds are `SCOPE_BLOCKED ASSET_CLASS_UNSUPPORTED` in LOTMATCH.
- `G-LM-09` (L): Repo `qa/namespaces.json` on `origin/main` predates 15-Dec-2026 prompt Section 3 (`LOTMATCH_FY2526` not yet added there).
- `G-LM-10` (L): Sandbox performance only; NOT_REPRESENTATIVE of target deployment hardware.

## 8. Open Legal Questions for a CA
- `OQ-LM-01` (`RD-LM-01`): Leap-year holding boundary (`2024-02-15` -> `2025-02-15`, 366 days / 12 calendar months): `CALENDAR_MONTHS` (`SHORT` = Rs 20,000.00 proceeds) vs `EXACT_DAYS_365_730` (`LONG` = Rs 20,000.00 proceeds).
- `OQ-LM-02`: Whether buy-side brokerage (`lot.expenses`) sits inside `actual_cost` before s.55(2)(ac) `max(..., min(...))` comparison or is added after.
- `OQ-LM-03`: Same-day multiple purchase lots ordering when timestamps are absent.
- `OQ-LM-04`: Whether residual 1 paisa on uneven proportional expense splits should roll onto the final pair or round per pair.

## 9. What I Did NOT Do
- Did NOT classify gains into `STCG_111A` / `LTCG_112A` / `LTCG_112_NO_INDEX` or apply s.70/s.74 loss set-off (belongs to `CG_FY2526` and `BFCL_FY2526`).
- Did NOT compute corporate action adjustments (bonus, split, rights, demerger) automatically (`CORPORATE_ACTION_NOT_MODELLED`).
- Did NOT implement `AVERAGE_COST` (`AVERAGE_COST_NOT_PERMITTED` per s.45(2A)/Circular 768).
- Did NOT modify `taxdesk/`, `qa/`, `rulepacks/_contracts/`, `integration/`, or any pack outside `rulepacks/LOTMATCH_FY2526/`.
- Did NOT verify legal parameters against bare-Act `PRIMARY_TEXT_READ` PDFs or obtain CA sign-off.

## 10. Section 10 Self-Check Output
```text
ZIP_BUILT: build/DEV-02_LOTMATCH_FY2526_M1_r1.zip entries=41 bytes=65516
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 13 tests in 0.919s, OK; 1 repo-contract test skipped in isolated temp dir, 13/13 passed in-repo)
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25

python -m zipfile -l build/DEV-02_LOTMATCH_FY2526_M1_r1.zip (41 entries, fixed 1980-01-01):
contrib/DEV-02/LOTMATCH_FY2526_M1_HANDOFF.md   (2622)
contrib/DEV-02/LOTMATCH_FY2526_M1_REPORT.md    (finalized)
rulepacks/LOTMATCH_FY2526/CHANGELOG.md         (717)
rulepacks/LOTMATCH_FY2526/DECISIONS.md         (3387)
rulepacks/LOTMATCH_FY2526/DESIGN.md            (4082)
rulepacks/LOTMATCH_FY2526/GAPS.md              (4330)
rulepacks/LOTMATCH_FY2526/MANIFEST.sha256      (3919)
rulepacks/LOTMATCH_FY2526/OPEN_QUESTIONS.md    (3563)
rulepacks/LOTMATCH_FY2526/SPEC.md              (6981)
rulepacks/LOTMATCH_FY2526/check_mutations.py   (6382)
rulepacks/LOTMATCH_FY2526/examples/invalid/I01_sell_exceeds_holding_chronological.json (524)
rulepacks/LOTMATCH_FY2526/examples/invalid/I02_corporate_action_not_modelled.json (507)
rulepacks/LOTMATCH_FY2526/examples/invalid/I03_average_cost_not_permitted.json (423)
rulepacks/LOTMATCH_FY2526/examples/invalid/I04_specified_mf_50aa_unsupported.json (116)
rulepacks/LOTMATCH_FY2526/examples/invalid/I05_fmv_2018_post_cutoff_date.json (285)
rulepacks/LOTMATCH_FY2526/examples/invalid/I06_fmv_2018_unlisted_shares.json (287)
rulepacks/LOTMATCH_FY2526/examples/invalid/I07_float_money_unit_cost.json (248)
rulepacks/LOTMATCH_FY2526/examples/invalid/I08_negative_zero_expenses.json (252)
rulepacks/LOTMATCH_FY2526/examples/invalid/I09_leading_zero_quantity.json (252)
rulepacks/LOTMATCH_FY2526/examples/invalid/I10_duplicate_lot_id.json (388)
rulepacks/LOTMATCH_FY2526/examples/invalid/I11_specific_id_allocation_mismatch.json (530)
rulepacks/LOTMATCH_FY2526/examples/invalid/I12_unknown_top_level_field.json (138)
rulepacks/LOTMATCH_FY2526/examples/valid/V01_empty_schedule.json (112)
rulepacks/LOTMATCH_FY2526/examples/valid/V02_partial_fifo_expenses.json (389)
rulepacks/LOTMATCH_FY2526/examples/valid/V03_many_lots_one_sale_one_lot_many_sales.json (659)
rulepacks/LOTMATCH_FY2526/examples/valid/V04_exact_12m_short.json (386)
rulepacks/LOTMATCH_FY2526/examples/valid/V05_12m_plus_1d_long.json (386)
rulepacks/LOTMATCH_FY2526/examples/valid/V06_unlisted_24m_mixed.json (658)
rulepacks/LOTMATCH_FY2526/examples/valid/V07_leap_day_unlisted_24m.json (521)
rulepacks/LOTMATCH_FY2526/examples/valid/V08_leap_year_366d_order_dependent.json (388)
rulepacks/LOTMATCH_FY2526/examples/valid/V09_no_midway_rounding_unit_cost.json (386)
rulepacks/LOTMATCH_FY2526/examples/valid/V10_same_day_buy_sell_with_prior_lot.json (523)
rulepacks/LOTMATCH_FY2526/examples/valid/V11_fractional_3dp_mf_units.json (542)
rulepacks/LOTMATCH_FY2526/examples/valid/V12_specific_id_grandfathered_pre2018.json (702)
rulepacks/LOTMATCH_FY2526/make_manifest.py     (2540)
rulepacks/LOTMATCH_FY2526/pack.json            (2269)
rulepacks/LOTMATCH_FY2526/params/FY2025-26.json (11055)
rulepacks/LOTMATCH_FY2526/reference_model.py   (50245)
rulepacks/LOTMATCH_FY2526/scenarios.json       (26555)
rulepacks/LOTMATCH_FY2526/sources.json         (2876)
rulepacks/LOTMATCH_FY2526/test_pack.py         (34473)
```

