# LIABILITY_FY2526 M3 - REPORT (DRAFT_UNAPPROVED)

## 1. Verdict Claimed
`DRAFT_UNAPPROVED`, ready for lead review (`approved=false`, `ca_reviewed=false`, `filing_ready=false`, `independent_ca_approved=false`, `measured_scale_claim=false`, `official_utility_verified=false`, `production_ready=false`, `public_release_authorized=false`). Independent CA approvals: `0` of `30` golden cases today.

## 2. What Was Built
- `rulepacks/LIABILITY_FY2526/pack.json` - Updated M3 descriptor (`version: "0.3.0"`, `milestone: "M3"`) with all `8` claim flags set to `false`.
- `rulepacks/LIABILITY_FY2526/SPEC.md` - Updated M3 specification adding special-rate buckets, basic-exemption shortfall, s.87A exclusion, surcharge integration, credits, and Section 8 adapters.
- `rulepacks/LIABILITY_FY2526/DESIGN.md` - M3 architecture notes covering rational surcharge matching `SURCHARGE_FY2526`, strict `run_json`, and dynamic parameter lookups.
- `rulepacks/LIABILITY_FY2526/DECISIONS.md` - Decisions `DEC-LIAB-01..06`.
- `rulepacks/LIABILITY_FY2526/GAPS.md` - Gaps `G-LIAB-01..06` with severities H/M/L (including `ASSEMBLER` M1->M3 wiring note and `ICI 0.1` dividend isolation gap).
- `rulepacks/LIABILITY_FY2526/OPEN_QUESTIONS.md` - Sequential CA questions `1..18` adding `15..18` for M3 shortfall stacking, 87A special-rate eligibility, dividend isolation, and `ASSEMBLER` wiring.
- `rulepacks/LIABILITY_FY2526/CHANGELOG.md` - Release notes for `0.3.0`.
- `rulepacks/LIABILITY_FY2526/sources.json` - Added verified M3 statutory and commentary sources (`OFFICIAL_SUMMARY_READ`, `SECONDARY_SOURCE`).
- `rulepacks/LIABILITY_FY2526/rules.json` - Upgraded `R-LIAB-11` (full surcharge table/proviso parameters) and added `R-LIAB-15..R-LIAB-19`.
- `rulepacks/LIABILITY_FY2526/reference_impl.py` - Upgraded pure-stdlib implementation supporting M3 special rates, basic-exemption shortfall, 87A exclusions + ADR-011 boundaries, full surcharge/MR (or `surcharge_result` JSON injection), 4% cess once, and credit settlement without interest.
- `rulepacks/LIABILITY_FY2526/reference_model.py` - Hardened wrapper (`run`, `run_json`, `compute`, `load_params`, `from_return_input`, `to_ici_part`) rejecting duplicate keys, floats, `NaN`/`Infinity`, oversized bytes/depth, and emitting all-false `claims`.
- `rulepacks/LIABILITY_FY2526/vectors.json` - Upgraded to `114` vectors (`82` baseline/upgraded M1 vectors with `0` unprompted tax changes + `32` new hand-derived M3 vectors `V-LIAB-083..114`).
- `rulepacks/LIABILITY_FY2526/test_pack.py` - Upgraded M3 unit, property, param-deletion, strict JSON, `surcharge_result`, and Section 8 adapter tests.
- `rulepacks/LIABILITY_FY2526/test_surcharge_integration.py` - Standalone read-only sibling `importlib` integration test verifying exact surcharge parity between `SURCHARGE_FY2526` and `LIABILITY_FY2526` across 9 boundary/proviso regimes (cleanly skipped when sibling absent in isolated unpack).
- `rulepacks/LIABILITY_FY2526/check_mutations.py` - `71`-mutant suite covering `rules.json`, `reference_impl.py`, `reference_model.py`, and `ici_check.py`.
- `rulepacks/LIABILITY_FY2526/MANIFEST.sha256` - Both-ways SHA-256 manifest (`41` files).
- `contrib/DEV-04/LIABILITY_FY2526_M3_REPORT.md` and `contrib/DEV-04/LIABILITY_FY2526_M3_HANDOFF.md` - Milestone deliverables.

## 3. Baseline and Final Numbers
- **Python runtime:** Python 3.14.3 (`python3` -> invoked via `python -I -B`)
- **Preflight M1 baseline (on `origin/main` `59a3b08`):** `35` tests passing (`0.235s`), `63/63` mutants killed, `82` vectors (`V-LIAB-001..082`).
- **Final M3 counts (`LIABILITY_FY2526 v0.3.0`):**
  - `40` unit tests passing in repo (`0.671s`, `0` skipped, `0` failures) including `9` live cross-pack `SURCHARGE_FY2526` parity & override cases; `39` passing + `1` skipped (`test_surcharge_integration.py` visibly skipped when unpacked in isolation without sibling packs) in fresh unzip self-check.
  - `114` total vectors (`82` original M1 preserved/M3-enabled + `32` new hand-derived M3 vectors `V-LIAB-083..114`), `0` regressions on M1 non-blocked tax amounts across `V-LIAB-001..069` & `G01..G24`.
  - `200` randomized seed-12345 credit/special-rate checks + all `29` runtime parameter deletion fail-closed checks + strict `run_json` hostile checks + Section 8 adapters (`from_return_input`, `to_ici_part`).
  - `integration/engine/pack_intake.py`: `PACK INTAKE: LIABILITY_FY2526 -> PASS` (`7/7` checks).
  - `integration/contract_tests`: `OK` across all `17` valid & `22` invalid `ICI 0.1` documents (`G01..G24`, `G26..G30` intact; unmodified `ASSEMBLER`/`engine` M1 assertions on `G25`/`V12` fail only because `G25` now computes `1123210.00` instead of returning M1 `SURCHARGE_RANGE_NOT_IN_M1`).
- **Mutation result:** `mutants planted: 71, killed: 70` (`1` documented equivalent mutant: `C20` changing `if ti_rounded <= free_limit:` to `<` is equivalent because the `0%` surcharge band `0 < TI <= 5000000.00` in `_rates_for_income` already returns `0.00` at `5000000.00`). Non-equivalent kill rate: `70/70` (`100%`).

## 4. Commands Run and Real Output
```text
python -I -B -m unittest discover -s rulepacks/LIABILITY_FY2526 -p 'test*.py'
Ran 40 tests in 1.821s
OK

python -I -B -m unittest discover -s integration/contract_tests -p 'test*.py' -v
test_all_17_valid_and_22_invalid_ici01_across_consumers ... ok
Ran 1 test in 0.325s
OK

python -I -B integration/engine/pack_intake.py rulepacks/LIABILITY_FY2526
PACK INTAKE: LIABILITY_FY2526 -> PASS

python -I -B rulepacks/LIABILITY_FY2526/check_mutations.py
EQUIVALENT MUTANTS (documented in REPORT): ['C20']
baseline: 39 tests, 0 failures | mutants planted: 71, killed: 70
```

## 5. Hand-Derived Vector Table (`V-LIAB-083 .. V-LIAB-114` new M3 additions)
| Vector ID | What It Checks | Derivation / Expected |
|---|---|---|
| `V-LIAB-083` | `NEW` `15L` normal + `2L` `STCG_111A` | `105000 + 40000 = 145000 + 4% = 150800.00` |
| `V-LIAB-084` | `NEW` `0` normal + `6L` `LTCG_112A` shortfall | `4L` shortfall leaves `2L @ 12.5% = 25000 + 4% = 26000.00` |
| `V-LIAB-085` | `OLD` `1.5L` normal + `2L` `111A` shortfall + `87A` | `1L` left `111A = 20000 - 12500 = 7500 + 4% = 7800.00` (`OD`) |
| `V-LIAB-086` | `OLD SUPER_SENIOR` `1L` + `5L` `LTCG_112_NO_INDEX` | `4L` shortfall -> `1L @ 12.5% = 12500 + 4% = 13000.00` |
| `V-LIAB-087` | `NEW` `0` + `VDA 2L + WINNINGS 1L` | Shortfall barred -> `30% of 3L = 90000 + 4% = 93600.00` (`OD`) |
| `V-LIAB-088` | Shortfall stacking `20%` vs `12.5%` (`ADR-011`) | `3L` shortfall clears `112_INDEXED` -> `4L 112A = 52000.00` (`alt 75400.00`) |
| `V-LIAB-089` | `Chapter VI-A` applies before shortfall | `3L - 1.5L ded = 1.5L` normal -> `2.5L` shortfall -> `32500.00` |
| `V-LIAB-090` | Deductions > normal cannot reduce `112A` | Normal `0`, `DEDUCTIONS_EXCEED_NORMAL_INCOME`, `13000.00` |
| `V-LIAB-091` | Exact `50L` `NEW` boundary | Zero surcharge -> `1123200.00` |
| `V-LIAB-092` | `50L + 1,000` `NEW` surcharge MR | Surcharge capped at `700.00` -> `1124240.00` |
| `V-LIAB-093` | `60L` `NEW` full `10%` surcharge | `1380000 + 138000 = 1518000 + 4% = 1578720.00` |
| `V-LIAB-094` | `1Cr + 1,000` `OLD` `15%` MR | Surcharge `281950.00` -> `3218540.00` |
| `V-LIAB-095` | `2Cr + 1,000` `NEW` `25%` MR | Surcharge `837700.00` -> `6674720.00` |
| `V-LIAB-096` | `5Cr + 1,000` `OLD` `37%` MR | Surcharge `3703825.00` -> `19257290.00` |
| `V-LIAB-097` | `5Cr + 1,000` `NEW` `25%` regime cap | Surcharge `25% = 3645075.00` -> `18954390.00` |
| `V-LIAB-098` | `NEW` `3Cr` pure `112A` (`4L` shortfall + `15%` cap) | `2.96Cr * 12.5% = 3700000`, `15% sur = 555000`, `4425200.00` |
| `V-LIAB-099` | `OLD` `1.5Cr` normal + `1.5Cr` `111A` exclusion proviso | `TI_excl=1.5Cr <= 2Cr` -> `15%` on both -> `8745750.00` |
| `V-LIAB-100` | `OLD` `3Cr` normal + `3Cr` `112A` tiered proviso | Normal `25%` + `112A 15%` -> `15941250.00` |
| `V-LIAB-101` | `OLD` `4Cr` normal + `2Cr` `VDA` uncapped | `37%` surcharge on both -> `25379250.00` |
| `V-LIAB-102` | `NEW` `2Cr + 1,000` normal + `50L` `112A` proviso MR | Proviso MR at `TI_excl=2Cr` -> `7422220.00` |
| `V-LIAB-103` | `15L` salary with excess credits (`tds/tcs/adv/sa`) | `109200 - 153000 = -43800.00` (`refund_due = 43800.00`) |
| `V-LIAB-104` | `15L` salary with partial credits | `109200 - 59200 = 50000.00` net payable |
| `V-LIAB-105` | `15L` salary exact matching credits | `net_payable_or_refund = "0.00"` (no `"-0.00"`) |
| `V-LIAB-106` | `DUAL` `15L` settled with `115k` TDS | `NEW -5800.00` refund vs `OLD 103400.00` payable |
| `V-LIAB-107` | `LF-06`: `1200200` `NEW` post-cess 87A MR | `210.00` (`ORDER_DEPENDENT` alt `200.00`) |
| `V-LIAB-108` | `LF-07`: `500004` `OLD` pre- vs post-288A cliff | `0.00` (`ORDER_DEPENDENT` alt `13000.00`) |
| `V-LIAB-109` | `LF-13` / Q#5: `1966-04-01` `OLD` `10L` birthday edge | `114400.00` (`AGE_ATTAINMENT_BOUNDARY_NOTE` alt `117000.00`) |
| `V-LIAB-110` | `OLD SENIOR` `2L + 2.5L` `112A` (shortfall + `112A(6)`) | `1.5L * 12.5% = 18750`, barred from 87A -> `19500.00` |
| `V-LIAB-111` | `NEW` `10L + 2L STCG_111A` (`TI=12L`) | Normal rebated, `111A` taxed -> `41600.00` (`alt 20800.00`) |
| `V-LIAB-112` | `NEW` `11L + 2L 112A` (`TI=13L > 12L`) | Disqualifies `87A` -> `78000.00` |
| `V-LIAB-113` | `OLD` `20L + 500003.00 WINNINGS` | `288A` delta absorbed by normal -> exact `585000.00` |
| `V-LIAB-114` | Huge `9999999999999.99` GTI `NEW` | `3899999454000.00` without overflow |

## 6. Parameter Table (`rules.json` M3 key additions)
| Parameter | Value | Source Reading Level |
|---|---|---|
| `surcharge_bands_by_regime` | `OLD` `0/10/15/25/37%`; `NEW` `0/10/15/25%` | `OFFICIAL_SUMMARY_READ` |
| `surcharge_new_max_rate` / `capped_15_max_rate` | `0.25` / `0.15` | `OFFICIAL_SUMMARY_READ` |
| `special_rate_percentages` | `111A:20, 112A:12.5, 112_NI:12.5, 112_IDX:20, VDA/115BB:30` | `OFFICIAL_SUMMARY_READ` |
| `shortfall_eligible_buckets` / `order` | `111A/112_IDX/112_NI/112A` / `HIGHEST_TAX_RATE_FIRST` | `OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE` |
| `rebate_excluded_buckets_new` / `_old` | All 6 (`NEW`) / `LTCG_112A` (`OLD`) | `SECONDARY_SOURCE` / `OFFICIAL_SUMMARY_READ` |
| `credit_heads_summed` | `tds, tcs, advance_tax, self_assessment_tax` | `PRIMARY_TEXT_READ` (contract) |

## 7. Gap List (`GAPS.md`)
- `G-LIAB-01` (**H**): Only `R-LIAB-04` is `VERIFIED_FROM_PRIMARY`; all tax rates/bands/caps remain `NEEDS_VERIFICATION` until CA review.
- `G-LIAB-02` (**H**): Unmodified M1 `ASSEMBLER_FY2526` (`origin/main`) still expects `SURCHARGE_RANGE_NOT_IN_M1` on `G25` and does not forward `LIABILITY` `alternative_total` on `G08`/`G09`.
- `G-LIAB-03` (**M**): Agricultural partial integration, `RNOR`/`NON_RESIDENT`, and unsettled `SET_OFF_REQUIRED` stay `SCOPE_BLOCKED`.
- `G-LIAB-04` (**M**): `ICI 0.1` does not split dividends from `other_sources.normal_rate` for the `15%` surcharge cap (`OPEN_QUESTIONS #17`).
- `G-LIAB-05` (**L**): Belated filer `R16` UI comparison suppression remains upstream.
- `G-LIAB-06` (**L**): `Q#5` birthday attainment stays aligned with frozen `ICI_0_1` `R-ICI-07` (`LF-14`).

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
Questions `1..18` recorded in `OPEN_QUESTIONS.md`, extending M1 (`1..14`) with `15` (shortfall CG ordering `52000.00` vs `75400.00`), `16` (87A non-112A special-rate eligibility `41600.00` vs `20800.00`), `17` (ICI dividend surcharge cap), and `18` (`ASSEMBLER` M3 wiring).

## 9. What I Did NOT Do
- Did NOT compute interest u/s `234A`/`234B`/`234C`/`244A` or late fee u/s `234F` (`COMPLIANCE_FY2526`).
- Did NOT modify `ASSEMBLER_FY2526`, `taxdesk/`, or `ICI_0_1` contracts.
- Did NOT model agricultural rate integration above Rs 5,000 or non-`ROR` residencies.
- Did NOT obtain independent CA sign-off (`0/30` golden cases approved).

## 10. Self-Check Output (Section 10)
```text
ZIP_BUILT: build/DEV-04_LIABILITY_FY2526_M3_r1.zip entries=45
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 40 tests in 2.220s - OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 42 file(s)
FRESH_MUTATIONS_RC: 0 baseline: 39 tests, 0 failures | mutants planted: 71, killed: 70 (C20 documented equivalent)
```
Archive structure verified via `python -m zipfile -l build/DEV-04_LIABILITY_FY2526_M3_r1.zip` (`45` entries strictly inside `rulepacks/LIABILITY_FY2526/` and `contrib/DEV-04/`, fixed `1980-01-01 00:00:00` timestamps).
