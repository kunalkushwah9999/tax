# S0 Orientation Report - DEV-11 (Gemini 4 Neon)

Date: 2026-12-15 IST
Mode: A (Windows PC, shell and workspace file access in `<repo>`)
Branch: `neon/work` (from `origin/main` at `220c3743bf0b3d1937ec350e1e54105b527ec964`)

## 1. What was built

Zero product or contract code was built in Step S0 (orientation only). Oriented on `<repo>`, proved the byte-identical `taxdesk/` seal, unpacked the two legacy packs (`DEV-01_HPOS_FY2526_M1_r1.zip`, `DEV-04_LIABILITY_FY2526_M1_r1.zip`) into an out-of-repo scratch directory for reading, ran all baseline test and mutation suites (recording Windows/sandbox findings honestly), and initialized the `DEV-11` state and handoff files (5 files added under `contrib/DEV-11/`).

## 2. Files added

`contrib/DEV-11/` (5 files, UTF-8 with LF line endings):

- `contrib/DEV-11/MASTER_PROMPT.md` — verbatim copy of the `ADDENDUM` + Master Prompt (`69014` bytes, `744` lines, LF-only).
- `contrib/DEV-11/PROGRESS.md` — live checklist (reduced ADDENDUM scope `S0`, `S1.0..S1.5`, `S2`, `S3.5`, `S4`, `S5.1..S5.5`, `S8`), baseline table, top gaps, decisions, and `NEXT ACTION`.
- `contrib/DEV-11/QUESTIONS.md` — founder questions (`Q11-001` missing JDK, `Q11-002` WindowsApps Python Store alias) per Section 9.5.
- `contrib/DEV-11/S0_ORIENTATION_REPORT.md` — this orientation report.
- `contrib/DEV-11/S0_ORIENTATION_HANDOFF.md` — S1 startup instructions, exact commands, and Windows/baseline traps.

## 3. PRE-EXISTING files modified

none

## 4. Tests

All baseline commands were executed from `<repo>` root using Python 3.14.3 (`java` is absent on this machine; bare `python` / `py -3` / `python3` in default PATH resolve to Microsoft Store AppExecutionAlias).

| suite | command | run | passed | failed | skipped / errors | result |
|---|---|---|---|---|---|---|
| `ICI_0_1` | `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | 51 | 51 | 0 | 0 | PASS (`OK`, `2.148s`); `MANIFEST.sha256` `0` mismatches |
| `DEDVIA_FY2526` | `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | 211 | 211 | 0 | 0 | PASS (`OK`, `7.306s`); `make_manifest.py --check` -> `40` files |
| `SETOFF_FY2526` (discover) | `python -I -B -m unittest discover -s rulepacks\SETOFF_FY2526 -p "test*.py"` | 0 | 0 | 0 | 0 | exit `1` (`NO TESTS RAN` — expected at baseline; non-discoverable runner) |
| `SETOFF_FY2526` (`test_pack.py`) | `python -I -B rulepacks\SETOFF_FY2526\test_pack.py` | 164 | 164 | 0 | 0 | PASS (`TESTS: passed 164/164`; sandbox p95 `4.151 ms` DUAL); `MANIFEST.sha256` `17` entries, `0` mismatches |
| `SETOFF_FY2526` (`contract_probe.py`) | `python -I -B rulepacks\SETOFF_FY2526\contract_probe.py` | - | - | - | - | exit `3` (`PROBE RESULT: 1 problem(s)` — `V08`: `UNKNOWN_FIELD ici.credits`; `I13`: `INPUT_REJECTED UNKNOWN_FIELD`) |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py` | 17 | 17 | 0 | 0 | PASS (`vectors=17`, `reading-fields=75`, `self-tests=12/12`, `lint-files=9`, `manifest=9 files`) |
| `app` (S1) | `python -I app\tests\run_all.py` | 181 | 127 | 1 | 53 skipped | FAIL (`1.6s`, exit `1`): `T-HYG-03` FAIL (expects top-level `{"app","contrib"}` only); `T-BEN-43` + `T-STO-00..51` (53) `SKIPPED_NO_JDK`; `make_manifest.py --check` `manifest OK` |
| `docs/security` | `python -I docs\security\tests\run_all.py` | 350 | 342 | 1 | 7 errors | FAIL (`62.8s`, exit `1`): `test_checker.py` `244/244`; `test_verifier.py` `66/71` + 5 `[WinError 1314]` symlink errors; `test_repo.py` `32/35` + 2 `[WinError 1314]` symlink errors + 1 CRLF failure (`ManifestTool.test_known_hash_and_size`); `make_manifest.py --verify` `RESULT: OK (0 problems)` |
| `docs/security` (`verify_source_claims.py`) | `python -I docs\security\tools\verify_source_claims.py --repo .` | - | - | - | - | exit `1` (`SUMMARY: FORBIDDEN_FOUND=1, NO_REVIEW_HITS=2, PATTERN_FOUND=7, PATTERN_NOT_FOUND=4, REVIEW_NEEDED=4`) |
| `qa` (`test_properties.py`) | `python -I -B -m unittest discover -s qa\tests -p "test_properties.py"` | 11 | 11 | 0 | 0 | PASS (`OK`, `7.997s`) |
| `qa` (`test_hostile.py`) | `python -I -B -m unittest discover -s qa\tests -p "test_hostile.py"` | 27 | 27 | 0 | 0 | PASS (`OK`, `15.602s`) |
| `qa` (`test_units.py`) | `python -I -B -m unittest discover -s qa\tests -p "test_units.py"` | 39 | 38 | 1 | 0 | FAIL (`0.035s`, exit `1`): `test_mutation_script_calling_styles` expects POSIX forward-slash `<tmp>/out.json`, Windows yields backslash `\\out.json` |
| `qa` (`test_verify_delivery.py` / full `discover`) | `python -I -B -m unittest discover -s qa\tests -p "test*.py"` | 80* | 79* | 1* | hung on 81st | HUNG on Windows sandbox at `CommandLine.test_executing_prints_a_no_sandbox_note_and_no_exec_does_not`: `qa/vd_run.py:_kill_group` calls `taskkill /F /T /PID` with no timeout and `taskkill` blocks in sandbox (`subprocess.TimeoutExpired` verified in 5s reproducer) |
| Legacy `HPOS_FY2526` (unpacked outside `<repo>`) | `unittest discover` on unpacked scratch folder | 95 | 95 | 0 | 0 | PASS (`OK`, `0.753s`, scratch reference only) |
| Legacy `LIABILITY_FY2526` (unpacked outside `<repo>`) | `unittest discover` on unpacked scratch folder | 34 | 34 | 0 | 0 | PASS (`OK`, `0.799s`, scratch reference only) |

## 5. Mutation checks

| suite | command | planted | killed | survived / other | result |
|---|---|---|---|---|---|
| `ICI_0_1` | `python -I -B rulepacks\_contracts\ICI_0_1\check_mutations.py` | 28 | 28 | 0 | PASS (`survived [], invalid []`) |
| `DEDVIA_FY2526` | `python -I -B rulepacks\DEDVIA_FY2526\check_mutations.py` | 101 | 101 | 0 | PASS (`patch errors 0`) |
| `SETOFF_FY2526` | `python -I -B rulepacks\SETOFF_FY2526\check_mutations.py` | 54 | 54 | 0 | PASS (`44` in `reference_model.py`, `10` in `pack.json`) |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate` | 15 | 15 | 0 | PASS (`survivors: none`) |
| `app` (S1) | `python -I -B app\tools\mutations_s1.py --out <scratch>` | 127 | 93 | 34 survived | FAIL on Java mutants (`B07, B08, J01..J32` survived because `SKIPPED_NO_JDK`; `T-HYG-03` passes inside isolated temp tree) |
| `docs/security` (default) | `python -I -B docs\security\tests\check_mutations.py` | 123 | - | baseline aborted | FAIL (exit `1` — aborts at baseline because `verify_source_claims.py` and `make_manifest.py` tests fail on Windows `[WinError 1314]` / CRLF) |
| `docs/security` (`--docs`) | `python -I -B docs\security\tests\check_mutations.py --docs` | 46 | 46 | 0 | PASS (`RESULT: ALL CAUGHT`) |
| `docs/security` (`check_threat_model.py`, `--no-baseline`) | `docs\security\tests\check_mutations.py --code --no-baseline --tool check_threat_model.py --slice 1/4..4/4` | 81 | 80 | 0 unexpected (`1` `SURVIVED-EQUIVALENT`: `M072`) | PASS across all 4 slices (`RESULT: ALL CAUGHT` per slice; `test_checker.py` baseline `244/244` ran above) |
| `qa` | `python -I -B qa\check_mutations.py` (`--validate` ran) | 97 | NOT RUN | baseline hangs | `--validate` PASS (`all 97 edits apply exactly once`); full mutation run blocked because baseline `test_verify_delivery.py` hangs on Windows sandbox `taskkill` |
| Legacy `HPOS_FY2526` (unpacked outside `<repo>`) | `check_mutations.py` in scratch | 42 | 42 | 0 | PASS (`survived: none`, scratch reference only) |
| Legacy `LIABILITY_FY2526` (unpacked outside `<repo>`) | `check_mutations.py` in scratch | 63 | 63 | 0 | PASS (`survived [], invalid []`, scratch reference only) |

## 6. How to reproduce

In Windows `cmd.exe` from `<repo>` (if bare `python` opens Microsoft Store alias on PATH, invoke the installed Python 3.10+ interpreter or fix AppExecutionAlias; `R20`):

- Verify seal and working tree:
  - `git rev-parse HEAD:taxdesk`
  - `git status --short taxdesk legacy qa .github team incoming-zips`
- Run pack and peer suites + mutations:
  - `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"`
  - `python -I -B rulepacks\_contracts\ICI_0_1\check_mutations.py`
  - `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"`
  - `python -I -B rulepacks\DEDVIA_FY2526\check_mutations.py`
  - `python -I -B rulepacks\SETOFF_FY2526\test_pack.py`
  - `python -I -B rulepacks\SETOFF_FY2526\check_mutations.py`
  - `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate`
- Run `app` and `docs/security` and `qa` baseline checks (passing an out-of-repo file to `--out` so tracked JSONs stay unmodified):
  - `python -I app\tests\run_all.py`
  - `python -I -B app\tools\mutations_s1.py --out ..\app_mut.json`
  - `python -I docs\security\tests\run_all.py`
  - `python -I -B docs\security\tests\check_mutations.py --docs`
  - `python -I -B -m unittest discover -s qa\tests -p "test_properties.py"`
  - `python -I -B -m unittest discover -s qa\tests -p "test_hostile.py"`
  - `python -I -B qa\check_mutations.py --validate`

## 7. Decisions

- `D11-001`: Adopted reduced `DEV-11` scope strictly per `ADDENDUM` (`S0`, `S1.0..S1.5`, `S2`, `S3.5`, `S4`, `S5.1..S5.5`, `S8`); excluded `DEV-01..05`, `DEV-07`, `DEV-08`, `DEV-10` deliverables while preparing `R19` adoption (`git fetch origin` before every sub-step).
- `D11-002`: Recorded `Q11-001` (missing JDK) and `Q11-002` (Windows Store Python alias) in `contrib/DEV-11/QUESTIONS.md` and proceeded without blocking S0/S1..S4; keep plain `python` in `cmd.exe` docs per `R20`.
- `D11-003`: Preserved all sealed and out-of-scope baseline trees (`taxdesk/`, `legacy/`, `qa/`, `docs/security/`, `app/`) unmodified in S0 despite Windows baseline test failures (`WinError 1314`, CRLF, `taskkill` hang, `T-HYG-03`, `SKIPPED_NO_JDK`).
- `D11-004`: Unpacked `incoming-zips/` archives strictly outside `<repo>` so `git status` stays clean.

## 8. Open questions

- Founder operational questions logged in `contrib/DEV-11/QUESTIONS.md`:
  - `Q11-001`: Missing JDK 17+ (`java` absent). Blocking only at `S5` exit gate (`SKIPPED_NO_JDK` forbidden at S5).
  - `Q11-002`: `python` / `py -3` / `python3` AppExecutionAlias on Windows PATH. Default keeps plain `python` in committed `cmd.exe` commands (`R20`).
- Existing domain `OPEN_QUESTIONS` across upstream packs remain open for independent CA verification (`0` of `30` golden cases and `0` of `12` ITR reviewer cases approved):
  - `DEDVIA_FY2526/GAPS.md` (`G-04`): ADR-011 defaults in `RD-03` (`Rs 1,10,000` vs `Rs 70,000`) and `RD-04` (`Rs 40,000` vs `Rs 35,000`).
  - `SETOFF_FY2526/GAPS.md` (`G-03`): default vs alternative absorption order (`OPEN_QUESTIONS E2`: alternative differs by `Rs 5,000`).
  - `ICI_0_1/OPEN_QUESTIONS.md` and `DEV-03/ICI_PEER_CHECK`: 17 candidate findings (5 HIGH) for `S1.1` (`ICI_0_1_1`).

## 9. Gaps

| Severity | Area | Finding | Next step |
|---|---|---|---|
| H | Environment / S5 | No JDK (`java`) installed on this machine; `53` Java tests skipped (`SKIPPED_NO_JDK`) and `34` Java mutants survive in `app/` | Install JDK 17+ before starting S5 (`Q11-001`) |
| H | Contracts / Integration | `SETOFF_FY2526` uses non-discoverable runner (`0` via `unittest discover`) and `contract_probe.py` exits `3` (`V08` `ici.credits` mismatch); `DEDVIA_FY2526` also documents assumed ICI paths (`G-01`) | Resolve contract extensions in `S1.1` (`ICI_0_1_1`) and bridge via `S2` adapters without silently altering `ICI_0_1` |
| M | `app/` S1 | `T-HYG-03` fails at integrated repo root (expects top-level `{"app", "contrib"}` only) | Track against S0 baseline; coordinate `DEV-06` / Team Lead before S5/S8 integration |
| M | `qa/` on Windows | `qa/vd_run.py:_kill_group` runs `taskkill` with no timeout and blocks in Windows sandbox; `test_units.py` fails `1/39` on Windows path separator (`\\tmp\\out.json`); `qa/namespaces.json` is stale (`3.WHAT EXISTS TODAY`) | Keep `qa/` untouched (`R18`); avoid executing sandbox-blocked `vd_run` tests directly inside sandbox and flag Windows behavior for `DEV-09`/Lead |
| M | `docs/security` on Windows | `test_verifier.py` (`5`) and `test_repo.py` (`2`) fail with `[WinError 1314]` on `os.symlink`; `ManifestTool.test_known_hash_and_size` fails on CRLF byte length; `verify_source_claims.py --repo .` exits `1` (pre-existing gap `G01` owned by `DEV-07`) | Out of `DEV-11` scope (`ADDENDUM`); compare future runs against S0 baseline |
| L | Environment PATH | Default `PATH` `python`/`py -3`/`python3` hit Store alias (`Q11-002`) | Add short troubleshooting note in `RUNBOOK_FOUNDER.md` (S8) |

## 10. Claims check

No rule packs, contracts, or claim-bearing results were created in S0; existing repository claim flags remain `false`.
Baseline static check observed (`qa`):

```
python -I -B qa\verify_delivery.py . --static-only --json <scratch>\vd_static.json
VERDICT: REJECT - ...
Blocker S1: 29 | Major S2: 4 | Minor S3: 5 | Waived: 1
```
(Triggered by pre-existing repository issues: stale `qa/namespaces.json`, unmasked placeholder PAN literals and unquoted prohibited words in pre-existing files/prompts.)

## 11. Seal check

- `git rev-parse HEAD:taxdesk` -> `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (matches `origin/main:taxdesk`)
- `git status --short taxdesk legacy qa .github team incoming-zips` -> empty (no output)
- `git status --short` -> only `contrib/DEV-11/`

## 12. What I did NOT do

- Did not start `S1` or write any contract/product/ops/UI code.
- Did not modify any file in `taxdesk/`, `legacy/`, `qa/`, `.github/`, `team/`, `incoming-zips/`, root files, `rulepacks/_contracts/ICI_0_1/`, `DEDVIA_FY2526/`, `SETOFF_FY2526/`, `app/`, or `docs/security/`.
- Did not install JDK or Python packages, download anything from the internet, or execute `taxdesk/` or `legacy/` code inside `<repo>`.
- Did not complete full `qa/check_mutations.py` execution or `verify_source_claims.py`/`make_manifest.py` code-mutation runs because their baseline tests fail/hang on this Windows sandbox (`[WinError 1314]`, CRLF, `taskkill`).
