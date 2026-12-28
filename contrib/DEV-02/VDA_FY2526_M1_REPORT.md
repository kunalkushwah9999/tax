# VDA_FY2526 M1 Report (DEV-02)

## 1. Verdict Claimed
**DRAFT_UNAPPROVED**, ready for lead review. 0 of 30 golden cases and 0 of 12 ITR-form cases approved; all `claims.*` strictly `false`.

## 2. What Was Built
- `rulepacks/VDA_FY2526/SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `CHANGELOG.md`, `pack.json`, `sources.json`
- `rulepacks/VDA_FY2526/params/FY2025-26.json`: `s.115BBH` 30% flat rate, `L_VDA_ALLOW_OTHER_DEDUCTIONS = false`, `L_VDA_ALLOW_LOSS_SETOFF = false`, `L_VDA_ALLOW_LOSS_CARRY_FORWARD = false`, INR-only enforcement, `s.194S` parameters.
- `rulepacks/VDA_FY2526/reference_model.py`: Pure stdlib per-transfer engine + disallowed-expense & ignored-loss audit + pass-through `s.194S` TDS + Section 8 adapters (`from_return_input`, `to_ici_part`).
- `rulepacks/VDA_FY2526/scenarios.json`: 18 hand-derived vectors (`VD-01..VD-18`).
- `rulepacks/VDA_FY2526/examples/{valid,invalid}/*.json`: 12 valid + 12 invalid fixtures.
- `rulepacks/VDA_FY2526/test_pack.py`: `unittest` suite with `Fraction` oracle, 240 randomized property cases, hostile checks, param fail-closed & custom override tests, AST guard, ICI 0.1.0 & RETURN_INPUT_V1 adapters.
- `rulepacks/VDA_FY2526/check_mutations.py`: 25-mutant check on isolated temp copies.
- `rulepacks/VDA_FY2526/make_manifest.py` & `MANIFEST.sha256`.
- `contrib/DEV-02/VDA_FY2526_M1_REPORT.md` & `VDA_FY2526_M1_HANDOFF.md`.

## 3. Baseline & Final Numbers
- **Baseline (`origin/main` `69fb91c`, Python 3.14.3):** ICI_0_1 51 tests; DEDVIA 211; HPOS 96; LIABILITY 35; ASSEMBLER 10; `integration/run_all_tests.py` 16/16 suites (221 tests).
- **Final numbers for `VDA_FY2526`:** `18` hand-derived vectors (`VD-01..VD-18`), `12` valid + `12` invalid examples, `240` randomized `Fraction`-oracle property/non-netting/permutation cases, `9/9` in-repo tests (`0.227s`), `8/8` executed + `1` skipped in fresh zip unpack (`0.382s`, `_contracts` not in single-pack zip), `25/25` mutants killed, `38` manifest files verified, `41` zip entries (`42933` bytes initially, updated with report text).

## 4. Exact Commands Run & Verbatim Summary Output
```text
python.exe -I -B -m unittest discover -s rulepacks/VDA_FY2526 -p 'test*.py' -v
-> Ran 9 tests in 0.227s | OK

python.exe -I -B rulepacks/VDA_FY2526/make_manifest.py
-> wrote MANIFEST.sha256: 38 file(s)

python.exe -I -B rulepacks/VDA_FY2526/check_mutations.py
-> mutants planted: 25, killed: 25

python.exe -I -B build/pack_dev02.py VDA_FY2526
-> SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
-> FRESH_UNITTEST_RC: 0 | Ran 9 tests in 0.382s | OK (skipped=1)
-> FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
-> FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
```

## 5. Hand-Derived Vector Table
| Id | What It Checks | Derivation Ref |
|---|---|---|
| VD-01 | Empty portfolio -> 0.00 | `scenarios.json#VD-01` |
| VD-02 | Profitable BTC trade + 1% TDS | `scenarios.json#VD-02` |
| VD-03 | Inter-coin loss isolation (BTC gain + ETH loss -> gain NOT reduced) | `scenarios.json#VD-03` |
| VD-04 | Same-coin same-day loss isolation (BTC AM gain vs BTC PM loss) | `scenarios.json#VD-04` |
| VD-05..VD-06 | Transfer/mining expenses disallowed u/s `115BBH(2)(a)` on gain & loss rows | `scenarios.json#VD-05..06` |
| VD-07..VD-09 | Zero cost NFT, break-even, `0.01` gain vs `0.01` loss | `scenarios.json#VD-07..09` |
| VD-10..VD-11 | Exchange SWAP rows + unattributed `194S` TDS aggregation | `scenarios.json#VD-10..11` |
| VD-12..VD-15 | FY boundary dates, `ROUND_HALF_UP` tax reference, non-resident, max ceiling | `scenarios.json#VD-12..15` |
| VD-16..VD-18 | Pure loss (empty CF), P2P/SPEND/NFT mix, zero consideration disposal | `scenarios.json#VD-16..18` |

## 6. Parameter Table
| Id | Value | Citation (1961 / 2025) | Reading Level |
|---|---|---|---|
| `L_VDA_BUCKET` | `VDA_115BBH` | s.115BBH(1)(a) / s.194 Table Item 4 | `CONTRACT_POLICY` |
| `L_VDA_RATE_115BBH` | `0.30` | s.115BBH(1)(a) / s.194 Table Item 4 | `OFFICIAL_SUMMARY_READ` |
| `L_VDA_ALLOW_OTHER_DEDUCTIONS` | `false` | s.115BBH(2)(a) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_VDA_ALLOW_LOSS_SETOFF` | `false` | s.115BBH(2)(b) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_VDA_ALLOW_LOSS_CARRY_FORWARD` | `false` | s.115BBH(2)(b) / `UNMAPPED` | `OFFICIAL_SUMMARY_READ` |
| `L_VDA_TDS_194S_RATE` | `0.01` | s.194S(1) / s.393(1) Table | `SECONDARY_SOURCE` |
| `P_REQUIRED_CURRENCY` | `INR` | External Rule 115 FX conversion | `CONTRACT_POLICY` |

## 7. Gap List
- `G-VDA-01` (H): Bare-Act PDFs not opened (`OFFICIAL_SUMMARY_READ` / `SECONDARY_SOURCE`).
- `G-VDA-02` (H): `RETURN_INPUT_V1` v1.0 lacks VDA exchange rows (`VDA_LEDGER_MISSING`).
- `G-VDA-03` (M): Foreign currency conversion excluded (`FOREIGN_CURRENCY_NOT_MODELLED`).
- `G-VDA-04` (M): Non-transfer events (`MINING`, `STAKING`, `AIRDROP`, `GIFT_RECEIPT`, `HARD_FORK`) rejected.
- `G-VDA-05` (M): Buy-side brokerage/GST treatment inside `cost_of_acquisition` requires upstream convention (`OQ-VDA-01`).
- `G-VDA-06` (L): `qa/namespaces.json` on `origin/main` predates `VDA_FY2526`.

## 8. Open Legal Questions for a CA
- `OQ-VDA-01`: Inclusion of buy-side brokerage/GST in `cost_of_acquisition` u/s `115BBH(2)(a)`.
- `OQ-VDA-02`: Cost of acquisition for previously taxed gifted/airdropped/staked VDA upon later sale.
- `OQ-VDA-03`: Upstream wallet-level FIFO vs exchange-specific matching prior to `VDA_FY2526`.

## 9. What I Did NOT Do
- Did NOT model foreign currency conversion, mining/staking/airdrop receipts, or lot matching.
- Did NOT compute surcharge, cess, or final tax credit utilization (`LIABILITY_FY2526`).
- Did NOT obtain CA sign-off (`DRAFT_UNAPPROVED`).

## 10. Section 10 Self-Check Output
```text
Archive: build/DEV-02_VDA_FY2526_M1_r1.zip (41 entries)
SCAN: CLEAN (0 CR, 0 non-ASCII, 0 secrets/PII/bad-paths/fake-approvals)
FRESH_UNITTEST_RC: 0 (Ran 9 tests in 0.382s, OK (skipped=1))
FRESH_MANIFEST_RC: 0 manifest OK: 38 file(s)
FRESH_MUTATIONS_RC: 0 mutants planted: 25, killed: 25
Zip members: 38 rulepacks/VDA_FY2526/* files + 38-file MANIFEST.sha256 + 2 contrib/DEV-02/VDA_FY2526_M1_{REPORT,HANDOFF}.md files (all LF, fixed timestamp 1980-01-01, SHA-256 verified).
```
