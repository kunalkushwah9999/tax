# Official Worked Examples - FY 2025-26 / AY 2026-27 (`WP A03`)

Status: `DRAFT_UNAPPROVED` (`OFFICIAL_SUMMARY_READ` / `HAND_DERIVED` — bare Gazette/Act PDF text was not downloaded directly; `0/30` golden and `0/12` ITR CA sign-offs).

## Sources Consulted (2026-12-27)

- `incometaxindia.gov.in` (sections 288A, 288B, 57(iia), 24(b), 71(3A), 80CCD(2), 10(13A), 16(ia), 16(iii) summaries)
- `incometax.gov.in` (old regime slabs, s.87A rebate, s.115BAC house property loss disallowance summaries)
- `indiabudget.gov.in` (Finance Act 2025 First Schedule Part III Paragraph A, 25% s.115BAC surcharge cap)
- `tdscpc.gov.in` (FY 2025-26 new tax regime slabs)
- `pib.gov.in` (Finance Bill 2025 Rs 12 lakh rebate / Rs 12.75 lakh salaried summary)

Note: PIB release `PRID=2098406` table images were NOT guessed or OCR-scraped; every figure in `official_examples.json` cites text summaries read directly or is explicitly labelled `HAND_DERIVED`.

## Summary of 16 Cases

| ID | Regime | Topic | Reading Level | Key Expected Figures (INR) |
|---|---|---|---|---|
| `OE-01` | NEW | Standard deduction Rs 75k + 87A zero tax at 12.75L | `OFFICIAL_SUMMARY_READ` | RTI `1200000.00`, tax `0.00` |
| `OE-02` | NEW | 4L Nil slab boundary | `OFFICIAL_SUMMARY_READ` | RTI `400000.00`, slab `0.00` |
| `OE-03` | NEW | 8L 5% slab boundary | `OFFICIAL_SUMMARY_READ` | RTI `800000.00`, slab `20000.00`, rebate `20000.00` |
| `OE-04` | NEW | 87A marginal relief at 12.10L taxable | `OFFICIAL_SUMMARY_READ` | slab `61500.00`, MR `51500.00`, cess `400.00`, total `10400.00` |
| `OE-05` | NEW | Full slab ladder at 24L | `HAND_DERIVED` | slab `300000.00`, cess `12000.00`, total `312000.00` |
| `OE-06` | NEW | Private employer NPS s.80CCD(2) 14% | `OFFICIAL_SUMMARY_READ` | NPS `140000.00`, RTI `1185000.00`, total `0.00` |
| `OE-07` | NEW | Family pension s.57(iia) Rs 25k cap | `OFFICIAL_SUMMARY_READ` | ded `25000.00`, net `65000.00` |
| `OE-08` | OLD | Family pension s.57(iia) Rs 15k cap | `OFFICIAL_SUMMARY_READ` | ded `15000.00`, net `75000.00` |
| `OE-09` | OLD | Standard deduction Rs 50k + 87A Rs 12.5k | `OFFICIAL_SUMMARY_READ` | RTI `500000.00`, slab `12500.00`, total `0.00` |
| `OE-10` | OLD | Senior (60-79) 3L exemption | `HAND_DERIVED` | RTI `600000.00`, slab `30000.00`, total `31200.00` |
| `OE-11` | OLD | Super senior (80+) 5L exemption | `HAND_DERIVED` | RTI `1000000.00`, slab `100000.00`, total `104000.00` |
| `OE-12` | OLD | Private employer NPS s.80CCD(2) 10% cap | `OFFICIAL_SUMMARY_READ` | NPS `100000.00` |
| `OE-13` | OLD | Self-occupied s.24(b) Rs 2L vs new Nil | `OFFICIAL_SUMMARY_READ` | HP old `-200000.00`, HP new `0.00` |
| `OE-14` | NEW | 10% surcharge marginal relief at 51L | `HAND_DERIVED` | slab `1110000.00`, SC `70000.00`, MR `41000.00`, total `1227200.00` |
| `OE-15` | NEW | 25% surcharge cap at 6 Cr | `OFFICIAL_SUMMARY_READ` | slab `17580000.00`, SC `4395000.00`, total `22854000.00` |
| `OE-16` | NEW | s.288A/288B rounding nearest Rs 10 | `OFFICIAL_SUMMARY_READ` | `1300004.00` -> `1300000.00`, total `78000.00` |

## Cross-Check Against Independent Calculator & Real Engine (`Orchestrator`)

- `OE-01`..`OE-16`: `16/16` exact match in `integration/assurance/tests/test_assurance_calc.py` (`HAND_DERIVED` records carry `"label": "HAND_DERIVED"` and `"reading_level": "MEMORY_ONLY"`).
- `taxdesk/golden_cases_v0.json` (`G01`..`G30`): `25/25` exact rupee/paisa match on `G01`..`G25` (`20` `AUTO_CLEARED`, `5` boundary warning-note holds `G05`, `G08`, `G09`, `G19`, `G21` -> `EXPERT_REVIEW`; `G26`..`G30` -> `EXPERT_REVIEW`).
- Differential fuzz (`integration/assurance/fuzz/fuzzer.py --long --seed 20261227`): `20,000` cases, `match: 20000`, `mismatch: 0`, `not_modelled: 0`, `elapsed_s: 55.363` (`NOT_REPRESENTATIVE`, Linux x86_64 12-CPU `i5-1235U`, Python 3.14.11). Boundary hits: `near_12l=715`, `near_50l=740`, `senior_edge=6701`, `super_senior_edge=6646`.
