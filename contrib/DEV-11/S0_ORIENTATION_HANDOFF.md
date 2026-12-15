# S0 Orientation Handoff (DEV-11 -> S1)

Updated: 2026-12-15 05:22 IST
Branch: `neon/work` (base `origin/main` at `220c374`)

## 1. What S1 Must Do First

Per `ADDENDUM` and Section 7 (`S1`), `DEV-11` builds all five Stage A contracts next:

1. Before starting any sub-step (`R19`), run `git fetch origin` and check `git log --oneline -8 origin/main` so work from `DEV-01`..`DEV-10` is adopted rather than duplicated. If `origin/main` moved, do not rebase or merge yourself; report to the founder and Team Lead.
2. Execute `S1` sub-steps strictly in order, committing and updating `contrib/DEV-11/PROGRESS.md` after each:
   - `S1.0`: Write `contrib/DEV-11/specs/SCHEMA_CONTRACT_RULES.md` and `docs/GLOSSARY.md` (terminology, envelope invariants, money strings, reading levels, status words, claim flags).
   - `S1.1`: Create `rulepacks/_contracts/ICI_0_1_1/` as an additive bump over frozen `rulepacks/_contracts/ICI_0_1/` (never edit `ICI_0_1/`), incorporating `ICI_0_1/OPEN_QUESTIONS.md`, `contrib/DEV-03/ICI_PEER_CHECK` (17 candidate findings, 5 HIGH), and observed `DEDVIA_FY2526` / `SETOFF_FY2526` alignment gaps.
   - `S1.2`: `COMPUTE_RESULT_V1` contract (result envelope, `workings`, `warnings`, `scope_blocked`, citations + reading levels, claim flags all `false`).
   - `S1.3`: `RETURN_INPUT_V1` contract (Stage A FY 2025-26 / AY 2026-27 resident individual inputs: salary, house property, other sources, Chapter VI-A, taxes paid, filing date / belated return context for `R16`).
   - `S1.4`: `ASSEMBLER_IO_V1` contract (`head packs -> SETOFF -> DEDVIA -> LIABILITY`, `F6` adapter signatures `from_return_input` / `to_ici_part`, `ADR-011` `ORDER_DEPENDENT` propagation).
   - `S1.5`: `ENGINE_PROTOCOL_V1` contract and `contrib/DEV-11/adr/ADR-014_engine_protocol.md` (127.0.0.1 loopback transport on default port `8791` for `app/` `EngineAdapter`).
3. Apply the full Quality Lock (Section 6.1) to every contract folder: THINK (`DESIGN.md`, `DECISIONS.md`) -> BUILD -> TEST (`>= 12` hand-derived vectors + oracle where applicable + hostile inputs + fixed-seed property tests + `check_mutations.py` printing `mutants planted: N, killed: K`) -> GAP-CHECK (`GAPS.md` H/M/L) -> REPORT + HANDOFF + `PROGRESS.md` + `MANIFEST.sha256`.

## 2. Exact Commands (`cmd.exe` format, R20)

From `<repo>`:

- Fetch upstream without modifying `main`:
  `git fetch origin`
- Seal and protected-path check (must show `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` and empty status):
  `git rev-parse HEAD:taxdesk`
  `git status --short taxdesk legacy qa .github team incoming-zips`
- Discoverable Python suites:
  `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"`
  `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"`
- Custom / standalone pack checks:
  `python -I -B rulepacks\SETOFF_FY2526\test_pack.py`
  `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate`
- Platform S1 checks (expect 1 fail `T-HYG-03` at repo root and 53 `SKIPPED_NO_JDK` until JDK is installed):
  `python -I app\tests\run_all.py`
- Security checks (expect Windows symlink/CRLF baseline issues in `test_verifier.py` / `test_repo.py`):
  `python -I docs\security\tests\run_all.py`
- QA non-hanging subsets on Windows sandbox:
  `python -I -B -m unittest discover -s qa\tests -p "test_properties.py"`
  `python -I -B -m unittest discover -s qa\tests -p "test_hostile.py"`

## 3. Traps & Environment Facts Discovered in S0

1. **Windows Python Store alias (`Q11-002`):** In this PC's default `PATH`, `python`, `py -3`, and `python3` hit the WindowsApps Store alias instead of the installed Python 3.14.3 runtime. Invoke the real user-local Python binary explicitly during agent runs, while keeping plain `python` in committed founder commands (`R5` / `R20`).
2. **Missing JDK (`Q11-001`):** `java` is not installed (`JAVA_HOME` / `PATH` JDK folders absent). This is non-blocking for `S1`..`S4`, causes `53` `SKIPPED_NO_JDK` tests and `34` surviving Java mutants (`B07`, `B08`, `J01..J32`) in `app/`, and is a hard blocker before the `S5` exit gate.
3. **`app/` hygiene check `T-HYG-03` fails at integrated repo root:** `app/tests/test_s1_hygiene.py` asserts top-level dirs `{"app", "contrib"}` only and rejects `.git` / `taxdesk`. It fails `1/181` in the repo root (while passing inside `app/tools/mutations_s1.py`'s isolated temp tree). Do not edit `app/` in `S1`; compare against this recorded S0 baseline.
4. **`SETOFF_FY2526` and `DEDVIA_FY2526` contract drift vs `ICI_0_1`:** `SETOFF_FY2526` uses a custom runner (`unittest discover` finds `0` tests), and `SETOFF_FY2526/contract_probe.py` exits `3` (`V08` hits `UNKNOWN_FIELD ici.credits`, `I13` returns `INPUT_REJECTED UNKNOWN_FIELD`). `DEDVIA_FY2526` also documents assumed ICI paths (`G-01`). Both contracts/adapters must bridge cleanly via `ICI_0_1_1` (`S1.1`) and `S2` adapters without silently modifying `ICI_0_1/` or accepted packs (`R18` / `5A.5`).
5. **`docs/security` on Windows:** `test_checker.py` passes (`244/244`) and `--docs` mutations pass (`46/46`), but `test_verifier.py` (`5` errors) and `test_repo.py` (`2` errors) raise `[WinError 1314]` on `os.symlink`, and `ManifestTool.test_known_hash_and_size` fails on CRLF byte length (`7` vs `6` bytes in `_mini_tree`). Consequently `docs/security/tests/check_mutations.py` exits `2` on default baseline. `verify_source_claims.py --repo .` also exits `1` (known gap `G01` in `docs/security/GAPS.md`, owned by `DEV-07`).
6. **`qa/` in Windows sandbox:** `qa/vd_run.py:_kill_group` calls `subprocess.run(["taskkill", "/F", "/T", "/PID", ...])` without a timeout, which blocks indefinitely inside the Windows sandbox (`test_verify_delivery.py` stalls at `test_executing_prints_a_no_sandbox_note_and_no_exec_does_not`). `test_units.py` also fails `1/39` (`test_mutation_script_calling_styles` expects POSIX forward-slash `<tmp>/out.json` instead of Windows backslash). Do not run executing `qa` tests inside this sandbox expecting termination; do not edit `qa/` (`R18`).
7. **Line endings & static scanners:** `.gitattributes` specifies `* -text`. Every file under `contrib/DEV-11/` and future folders must be written UTF-8 with `newline="\n"` (LF only). Avoid committing literal dummy PAN strings, non-reserved emails, local user paths (`R5`), `TODO`/`FIXME`, or unnegated overclaim/capacity phrases (`qa/vd_scan.py`).
8. **Out-of-repo temporary files:** Never run `taxdesk/` inside `<repo>`, and keep unpacked `incoming-zips/` legacy packs (`HPOS`, `LIABILITY`) outside `<repo>`. When running mutation scripts that default to overwriting a tracked JSON file (such as `app/tools/mutations_s1.py` or `qa/check_mutations.py`), pass an `--out` / output path inside scratch/temp so tracked files stay untouched.
9. **Push workflow (`ADDENDUM`):** `DEV-11` pushes commits to `origin/neon/work` directly (never `main`, never `--force`) and records the commit SHA in `contrib/DEV-11/PROGRESS.md`.
