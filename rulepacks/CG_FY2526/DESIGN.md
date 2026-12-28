# DESIGN - CG_FY2526

## 1. Architecture
- `params/FY2025-26.json`: Parameterized holding thresholds, s.111A/s.112A eligibility lists, s.112A exemption limit (`125000.00`), rate metadata, s.70 target lists, 4 ADR-011 reading knobs (`RD-CG-01..04`), and `product_policy`.
- `reference_model.py`: Pure stdlib (`Decimal` precision 60, `calendar`, `datetime`, `json`, `re`). Strict input parsing, bucket classification, intra-head set-off engine, ADR-011 alternative evaluator, and Section 8 adapters (`from_lotmatch_result`, `from_return_input`, `to_ici_part`).

## 2. Ten+ Silent Failure Modes & Catching Tests
| # | Silent Failure Mode | How Caught in `test_pack.py` |
|---|---|---|
| 1 | Letting `LTCL` set off against `STCG_111A` or `STCG_NORMAL` | Scenario `CG-12` + property check (`net_stcg >= gross_stcg - total_stcl`) |
| 2 | `STCL` consuming `LTCG` before `STCG`, leaving `LTCL` stranded against `STCG` | Scenario `CG-14` + mutant `M04` |
| 3 | Setting off `LTCL` against `LTCG_112A` before `LTCG_112_NO_INDEX`, wasting Rs 1.25L exemption | Scenario `CG-15` + `RD-CG-01` test |
| 4 | Off-by-one on s.112A exemption threshold (`125000.00` vs `125000.01` vs `124999.99`) | Scenarios `CG-04`, `CG-05`, `CG-06` + mutant `M08` |
| 5 | Allowing `indexed_cost` on equity or short-term or ineligible post-2024 assets | Scenario `CG-32` + short-term indexation test + mutant `M02` |
| 6 | Treating `SPECIFIED_MF_50AA` held >24m as `LONG` instead of deemed `SHORT` | Scenario `CG-09` + mutant `M03` |
| 7 | Silently ignoring `brought_forward_losses` instead of `BROUGHT_FORWARD_UNSUPPORTED` | Scenario `CG-31` + mutant `M01` |
| 8 | Treating missing `stt_paid_on_acquisition` on `LISTED_EQUITY` silently without ADR-011 warning | Scenario `CG-20` + `RD-CG-03` test |
| 9 | Off-by-one on 12m/24m boundary or leap-year 366d/731d boundary (`2023-05-10 -> 2025-05-10`) | Scenarios `CG-24`, `CG-25`, `CG-26` + `RD-CG-04` test |
| 10 | Hostile floats, `-0.00`, `NaN`, duplicate JSON keys, Unicode digits, missing params | Hostile input suite + missing-param deletion test |
| 11 | `LTCG_112A` double-counting losses across buckets or conserving wrong total (`gross != net - cf` check) | Conservation property test over 250 random portfolios + exact `Fraction` oracle |
