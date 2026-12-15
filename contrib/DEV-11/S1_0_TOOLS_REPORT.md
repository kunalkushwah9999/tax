# S1.0 Tools Report - Repo Self-Scan & Manifest (`integration/`)

Date: 2026-12-15 IST
Mode: A (`<repo>`, branch `neon/work`, base `origin/main` `220c374`)

## 1. What was built

Built the S1.0 integration guardrail tools (`10` files under `integration/`, plus `S1_0` report and handoff under `contrib/DEV-11/`): `integration/scan_repo.py` implementing all Master Prompt Section `8.3` self-scan checks offline (Python 3.10+ stdlib only, zero unannotated floats) across git-changed or targeted files, and `integration/make_manifest.py` writing and verifying raw-byte SHA-256 `MANIFEST.sha256` files (`<sha256>  <rel_path>`, two spaces, LF). Full Quality Lock applied (`SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `20` unit/hostile/property tests, `30/30` killed mutants).

## 2. Files added

- `integration/`:
  - `integration/SPEC.md`
  - `integration/DESIGN.md`
  - `integration/DECISIONS.md`
  - `integration/GAPS.md`
  - `integration/scan_repo.py`
  - `integration/make_manifest.py`
  - `integration/MANIFEST.sha256`
  - `integration/tests/test_scan_repo.py`
  - `integration/tests/test_make_manifest.py`
  - `integration/tests/check_mutations.py`
- `contrib/DEV-11/`:
  - `contrib/DEV-11/S1_0_TOOLS_REPORT.md`
  - `contrib/DEV-11/S1_0_TOOLS_HANDOFF.md`

## 3. PRE-EXISTING files modified

- `contrib/DEV-11/PROGRESS.md` — recorded expanded `D11-005` scope, real `S1.0..S1.5` breakdown from `MASTER_PROMPT.md`, and `S1.0` completion status.
- `contrib/DEV-11/QUESTIONS.md` — added `Q11-003` (protected `R18` paths for `DEV-09`/`DEV-10`) and `Q11-004` (local offline zips under `R19`).
- `contrib/DEV-11/S0_ORIENTATION_REPORT.md` — rephrased the `qa/tests/test_units.py` failure note (`<tmp>/out.json`) so strict `ABS_PATH` checking keeps flagging bare sandbox temp paths without false positives.
- `contrib/DEV-11/S0_ORIENTATION_HANDOFF.md` — matching `<tmp>/out.json` rephrase in Trap 6.

Zero files modified outside `contrib/DEV-11/` and `integration/`.

## 4. Tests

| suite | command | run | passed | failed | skipped / errors | vs S0 baseline / result |
|---|---|---|---|---|---|---|
| `integration/tests` (NEW) | `python -I -B -m unittest discover -s integration\tests -p "test*.py"` | 20 | 20 | 0 | 0 | PASS (`OK`, `2.359s`) |
| `integration` manifest | `python -I -B integration\make_manifest.py --dir integration --check` | 9 files | 9 | 0 | 0 | PASS (`manifest OK: 9 file(s)`) |
| `ICI_0_1` | `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | 51 | 51 | 0 | 0 | Matches S0 PASS (`OK`, `0.429s`) |
| `DEDVIA_FY2526` | `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | 211 | 211 | 0 | 0 | Matches S0 PASS (`OK`, `3.268s`) |
| `SETOFF_FY2526` | `python -I -B rulepacks\SETOFF_FY2526\test_pack.py` | 164 | 164 | 0 | 0 | Matches S0 PASS (`TESTS: passed 164/164`; `2.914 ms` DUAL sandbox) |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate` | 17 | 17 | 0 | 0 | Matches S0 PASS (`17` vectors, `12/12` self-tests) |
| `app` (S1) | `python -I app\tests\run_all.py` | 181 | 127 | 1 | 53 skipped | Matches S0 (`1` fail `T-HYG-03`, `53` `SKIPPED_NO_JDK`, `1.4s`) |
| `docs/security` | `python -I docs\security\tests\run_all.py` | 350 | 342 | 1 | 7 errors | Matches S0 (`28.3s`: `test_checker` `244/244`, `7` `[WinError 1314]`, `1` CRLF) |
| `qa` non-hanging subsets | `test_properties.py` / `test_hostile.py` / `test_units.py` | 77 | 76 | 1 | 0 | Matches S0 (`11/11` + `27/27` + `38/39`; `test_verify_delivery` NOT RE-RUN in sandbox per S0 `taskkill` hang) |

## 5. Mutation checks

| target | command | planted | killed | survived | result |
|---|---|---|---|---|---|
| `integration/` (NEW) | `python -I -B integration\tests\check_mutations.py` | 30 | 30 | 0 | PASS (`mutants planted: 30, killed: 30`) |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate` | 15 | 15 | 0 | PASS (`MUTATION: killed 15/15, survivors: none`) |

## 6. How to reproduce

From `<repo>` in `cmd.exe`:
- `python -I -B -m unittest discover -s integration\tests -p "test*.py"`
- `python -I -B integration\tests\check_mutations.py`
- `python -I -B integration\make_manifest.py --dir integration --check`
- `python -I -B integration\scan_repo.py`
- `python -I -B integration\scan_repo.py integration`

## 7. Decisions

- `D-INT-01`..`D-INT-05` in `integration/DECISIONS.md` (standalone stdlib tools, two-space raw-byte manifests, git-diff + untracked artifact default scan mode, fragment-built sensitive patterns for clean self-scan, strict `: float` / `TO`+`DO` checks).
- `D11-005` in `contrib/DEV-11/PROGRESS.md` (expanded DEV-11 roadmap preserving `R18` protected trees via `PROPOSALS/`).

## 8. Open questions

- `Q11-001` (missing JDK for S5), `Q11-002` (Windows Store `python` alias), `Q11-003` (`DEV-09`/`DEV-10` protected paths `qa/`, `.github/`, `team/`, root docs via `PROPOSALS/`), `Q11-004` (local offline `DEV-02`/`03`/`05`/`08` zips if available) — all logged in `contrib/DEV-11/QUESTIONS.md` (`0` rupees legal ambiguity in S1.0 tooling).

## 9. Gaps

See `integration/GAPS.md` (`G-INT-01`..`G-INT-05`):
- `M` (`G-INT-01`): Windows unprivileged environment prevents live `os.symlink` creation (`[WinError 1314]`), so live symlink refusal is tested via mocked `_is_symlink_path` on unprivileged Windows hosts.
- `M` (`G-INT-02`): Heuristic secret/hex/base64 detection skips strings `< 40`/`44` chars unless assignment-labelled, and allows hex strings on lines naming hash/commit contexts.
- `L` (`G-INT-03`..`G-INT-05`): Multilingual overclaims (`S6`), tarball without `.git` guidance (`RUNBOOK_FOUNDER.md` `S8`), and additional CLI-option mutants deferred cleanly.

## 10. Claims check

All deliverables carry `DRAFT_UNAPPROVED` / claim-free tooling status (`0` true claim flags).
Self-scan output on both git-changed files and folders:

```
python -I -B integration\scan_repo.py integration
scan_repo: CLEAN (0 findings)

python -I -B integration\scan_repo.py contrib\DEV-11
scan_repo: CLEAN (0 findings)
```

## 11. Seal check

- `git rev-parse HEAD:taxdesk` -> `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`
- `git status --short taxdesk legacy qa .github team incoming-zips` -> empty (zero changes)

## 12. What I did NOT do

- Did not start `S1.1` (`RETURN_INPUT_V1`) or create any contract/rulepack/server/UI files yet.
- Did not touch `taxdesk/`, `legacy/`, `qa/`, `.github/`, `team/`, root files, `rulepacks/_contracts/ICI_0_1/`, `DEDVIA_FY2526/`, `SETOFF_FY2526/`, `app/`, or `docs/security/`.
- Did not install JDK or execute `test_verify_delivery.py` in sandbox (`taskkill` hang recorded in S0).
