# DEV-03 - SETOFF_FY2526 M3 - REPORT (DRAFT_UNAPPROVED)

## 1. Verdict Claimed
`DRAFT_UNAPPROVED`, ready for Team Lead / CA review (`approved=false`, `filing_ready=false`, `ca_reviewed=false`, `production_ready=false`). Zero CA approvals exist (`0/30` golden cases, `0/12` ITR cases).

## 2. What Was Built / Updated in M3 (`0.3.0`)
- `rulepacks/SETOFF_FY2526/reference_model.py`: Fixed Step 0 confirmed defects `SO-01..04` (`_to_ici_0_1_block` accumulates multi-bucket `CAPITAL_GAINS` sums instead of overwriting; `_extract_ici_0_1_block` raises `DUPLICATE_BUCKET`; `_run_ici_0_1` converts `workings.alternative_document` back to `ICI 0.1` shape; `_run_ici_0_1` runs `_plain` + non-negative `_money` checks across `credits`, `deductions`, `exempt_income_for_rate`, `set_off`). Existing current-year M1 arithmetic unchanged.
- `rulepacks/SETOFF_FY2526/pack.json`: Bumped `pack_version` to `0.3.0` (`claims` all `false`).
- `rulepacks/SETOFF_FY2526/scenarios.json`: Added 10 M3 vectors `S36..S45` (`45` total) covering DUAL house-property restrictions, business loss vs salary refusal, speculative isolation, intra-head speculative-first offset, `ADR-012` capital-loss boundary pass-through without re-netting, exact `2,00,000.00`/`2,00,000.01` HP cap, brought-forward ordering blocks, and multi-bucket `CAPITAL_GAINS` absorption.
- `rulepacks/SETOFF_FY2526/examples/valid/*.input.json` & `examples/invalid/*.input.json`: Added `10` valid `ICI 0.1` inputs + `10` invalid/blocked inputs (each mapped to violated rule), preserving original `V08_like` / `V09_like` / `I13_like` fixtures.
- `rulepacks/SETOFF_FY2526/test_pack.py`: Bound all `180` registered `@test` functions as discrete `unittest.TestCase` methods + `test_real_ici_0_1_examples_contract_probe` (`181` total tests under `unittest discover`), added `C11..C15` regression & `ADR-012` capital-loss refusal tests, and aligned `MANIFEST-matches-files-when-present` to `make_manifest.py`.
- `rulepacks/SETOFF_FY2526/check_mutations.py`: Added `4` new mutants `M55..M58` (`58` planted, `58` killed).
- `rulepacks/SETOFF_FY2526/make_manifest.py` & `MANIFEST.sha256`: Standard 2-column LF manifest covering all `36` files inside the pack folder.
- `rulepacks/SETOFF_FY2526/SPEC.md` & `GAPS.md`: Updated for M3 (`0.3.0`) fixes (`F-7..F-10`).
- `contrib/DEV-03/ASSEMBLER_FINDINGS.md`, `contrib/DEV-03/SETOFF_FY2526_M3_REPORT.md`, `contrib/DEV-03/SETOFF_FY2526_M3_HANDOFF.md`.

## 3. Baseline and Final Numbers
- **Python runtime:** Python 3.14.3 (`python -I -B`, stdlib only)
- **Baseline (M1 `59a3b08`):** `164/164` script checks, ONLY `2` tests exposed under `unittest discover`, `54/54` mutants, `contract_probe` OK, `pack_intake` FAIL (missing `make_manifest.py` / `examples/valid` / `contrib` path escape).
- **Final M3 Numbers:**
  - `unittest discover`: **`Ran 181 tests in 17.146s - OK`** (`0` skipped, `0` failures)
  - `test_pack.py`: **`passed 180/180`** (`p95 3.665 ms per DUAL run`, 300 runs sandbox-only, NOT_REPRESENTATIVE)
  - `contract_probe.py`: `V08 -> V09` reproduced, `I13 -> SET_OFF_AMBIGUOUS`, `PROBE RESULT: OK`
  - `pack_intake.py`: **`PACK INTAKE: SETOFF_FY2526 -> PASS`** (`7/7`, `valid=10, ICI01=10, CR=0, claims=false`)
  - `check_mutations.py`: **`MUTATION: planted 58, killed 58, survivors: none`** (`100%`)
  - `make_manifest.py --check`: `MANIFEST OK (36 files)`

## 4. Exact Commands Run and Real Output
```text
python -I -B -m unittest discover -s rulepacks/SETOFF_FY2526 -p 'test*.py' -q
Ran 181 tests in 17.146s
OK

python -I -B rulepacks/SETOFF_FY2526/contract_probe.py
PROBE RESULT: OK

python -I -B integration/engine/pack_intake.py rulepacks/SETOFF_FY2526
PACK INTAKE: SETOFF_FY2526 -> PASS

python -I -B rulepacks/SETOFF_FY2526/make_manifest.py --check
MANIFEST OK (36 files)

python -I -B rulepacks/SETOFF_FY2526/check_mutations.py
MUTATION: planted 58, killed 58, survivors: none
```

## 5. New Hand-Derived Vectors Added in M3 (`S36 .. S45`, alongside `S01 .. S35`)
| ID | Scenario Checks | Derivation / Expected |
|---|---|---|
| `S36` | `DUAL` HP loss restrictions (`HP=-250000`, `SAL=500000`) | `OLD: 200000` vs `SAL`, `CF=50000`; `NEW: 0` inter-head, `CF=250000` (`ORDER_DEPENDENT` CF reading) |
| `S37` | Business loss vs salary (`BUS=-400000`, `SAL=1500000`, `OSN=60000`) | Absorbs only `60000` `OSN`, **`SAL=1500000` untouched**, `CF=340000` `BUSINESS_LOSS` |
| `S38` | Speculative isolation (`SPEC=-120000`, positive `BUS=500000`, `SAL=800000`) | Absorbs `0.00`, `CF=120000` `SPECULATIVE_LOSS` (`4` yrs) |
| `S39` | Non-spec loss vs positive speculative (`BUS=-200000`, `SPEC=80000`, `SAL=500000`) | Intra-head absorbs `80000` `SPEC`, `SAL=500000` untouched, `CF=120000` `BUSINESS_LOSS` |
| `S40` | `ADR-012` CG pass-through boundary (`STCG=100000`, `LTCG_112A=200000`, `cg_loss=75k/25k`) | Positive CG untouched (`gti=800000`), `CF STCL=75000, LTCL=25000` verbatim |
| `S41` | `OLD` HP exact cap `200000.00` (`SAL=600000`) | Absorbs `200000.00`, `CF={}`, no `HP_LOSS_CAP_APPLIED` warning |
| `S42` | `OLD` HP `200000.01` (+1 paisa above cap) | Absorbs `200000.00`, `CF HP_LOSS=0.01`, `HP_LOSS_CAP_APPLIED` fires |
| `S43` | Brought-forward order 1 (`[HP=0.00, BUS=50000.00]`) | `SCOPE_BLOCKED BROUGHT_FORWARD_UNSUPPORTED` |
| `S44` | Brought-forward multi-kind reversed (`[SPEC, BUS, HP]`) | `SCOPE_BLOCKED BROUGHT_FORWARD_UNSUPPORTED` (`entries_with_amount=3`) |
| `S45` | Multi-bucket CG absorption (`BUS=-150000`, `S111A=100000`, `112A=200000`) | `S111A=0.00`, `L112A=150000.00`; total applied `150000.00` |

## 6. Parameter Table (`pack.json`)
All M1 parameters preserved verbatim (`HP_INTER_HEAD_ALLOWED`, `HP_INTER_HEAD_CAP`, `HP_LOSS_CF_ALLOWED`, `NON_SPEC_LOSS_AGAINST_SPEC_PROFIT`, `LOSS_TARGETS`, `NO_SETOFF_POOLS`, `RATE_CLASS_POOLS`, `CF_MAX_YEARS`, `CF_REQUIRES_TIMELY_RETURN`, `ABSORPTION_ORDER`, `MONEY_*`, `CF_KIND_ORDER`) with honest `MEMORY_ONLY` / `NEEDS_VERIFICATION` reading levels and both-act citations.

## 7. Gap List (`GAPS.md`)
M1 gaps `G-01..G-13` remain honestly documented alongside M3 fixes `F-7..F-10`. Key open items: `G-02` (**H**, statutory readings unverified), `G-05` (**M**, `35AD`/race-horse markers require `ICI 0.1.1`), `G-06` (**M**, non-zero brought-forward losses remain `SCOPE_BLOCKED`).

## 8. Open Legal Questions (`OPEN_QUESTIONS.md`)
`Q1` (`ABSORPTION_ORDER` `NORMAL_RATE_FIRST` vs `SPECIAL_RATE_FIRST`), `Q2` (`HP_LOSS_CF_ALLOWED` under NEW regime), `Q3` (mandatory current-year set-off), `Q4` (`s.73` speculative isolation), `Q5` (`s.80` timely-return requirement for `139(4)` belated filings).

## 9. What I Did NOT Do
- Did NOT alter M1 current-year tax arithmetic or implement multi-year BFLA computation (`BROUGHT_FORWARD_UNSUPPORTED` stays fail-closed).
- Did NOT re-do capital-loss intra-head netting (`ADR-012`: `CG_FY2526` owns capital losses).
- Did NOT edit `ASSEMBLER_FY2526` (`AF-01..09` reported read-only in `contrib/DEV-03/ASSEMBLER_FINDINGS.md`).
- Did NOT obtain independent CA sign-off (`0/30` golden, `0/12` ITR approved).

## 10. Self-Check Output
Archive `build/DEV-03_SETOFF_FY2526_M3_r1.zip` built and verified cleanly inside an empty temporary directory (`unittest discover` 181/181, `make_manifest.py --check`, `check_mutations.py` 58/58, ASCII/LF/leak scan clean).
