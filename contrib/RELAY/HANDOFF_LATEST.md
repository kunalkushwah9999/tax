# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, checkpoint C5)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (summary; full text H1-H20 in MASTER_PROMPT.md section 2): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), and `rulepacks/_contracts/ICI_0_1/` stays frozen. Money is `Decimal`, never float. No secrets, host paths, Drive refs, CRLF, `__pycache__`, zips or stub-marker comments in commits. Workers never push to `main`, never force-push, and stage explicit paths only. Code/docs/commits in English ASCII; final message to founder in simple Hinglish (<= 12 lines). Next relay worker is `R12` (unless continuing as `R11`).

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Full safety net (all discovered suites, ~109s):
  `python3 -I -B integration/run_all_tests.py`
  Options: `--list`, `--only <text>`, `--root <path>`.
- Nightly mutation runner (all `check*mutations*.py` scripts, not part of default run):
  `python3 -I -B integration/run_all_mutations.py --list`
  `python3 -I -B integration/run_all_mutations.py --only <text> --jobs N`
- Hygiene scanner:
  `python3 -I -B integration/scan_repo.py` (default git diff vs `origin/main`)
  `python3 -I -B integration/scan_repo.py --all` (whole tree; see section 5)
- AutoCA engine / server:
  `make -C autoca/cpp_engine` (gitignored binary; `run_all_tests.py` builds automatically when `g++` exists)
  `python3 -I -B autoca/run.py --port 8795 --db :memory:`
- Privacy probe (start of WP C17):
  `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>`
- Manifests (after editing any owned folder): run `<folder>/make_manifest.py` (`--check` to verify)
- Checkpoint zip + bundle (after commit): `sh contrib/RELAY/mkzip.sh <outdir> C<n>`

## 2. DONE list (recent checkpoints)
- `C4` (`ec2732e`, R10, 27 Dec 2026): merged relay line (`r9`) + AutoCA line (`ea2872b`), added M3 master prompt (88 WPs) and `egress_probe.py`.
- `C5` (R11, 27 Dec 2026, `relay/integrate-r11`): **`WP A00` = `DONE_UNVERIFIED`** (`contrib/RELAY/reports/A00_R11.md`):
  - Rebuilt `integration/run_all_tests.py` with dynamic discovery (`45/45` runnable suites PASSED, `1` explicit `SKIPPED_NOT_RUN` for `app/tests` `G-INT-06`, `-I -B`, `shell=False`, `services/*/suite.json`, `web/node_tests`, `web/check_mutations`, `autoca/cpp_build`, `autoca/tests`, `autoca/manifest`).
  - Added `integration/run_all_mutations.py` (`44` tracked `check*mutations*.py` scripts after this commit; `--list`, `--only`, `--jobs`, `--timeout`, `--json`; parses standard H14, JSON, ASSEMBLER/LIABILITY/SURCHARGE/COMPLIANCE equivalents, PRES/TRADER/WHATIF, SETOFF, and `docs/security/tests`).
  - Added `integration/tests/test_run_all_tests.py`, `integration/tests/test_run_all_mutations.py`, and `integration/tests/check_safety_net_mutations.py` (`9/9` killed, no-op survived, named assertions).
  - Updated `integration/{SPEC,DECISIONS,GAPS}.md` (`D-INT-06`, `D-INT-07`, `G-INT-06`), `autoca/README.md` (`16/16` -> `45/45`), and regenerated `integration/MANIFEST.sha256` (`70` files) and `autoca/MANIFEST.sha256` (`88` files).

## 3. NEXT
- **NEXT = `WP A18`** (`ONE PRODUCT: ARCHITECTURE DECISION (ADR-016), PARITY MAP AND RETIREMENT PLAN`, P0, no dependency).
- First action: claim `A18` in `contrib/RELAY/STATE.md`, start both `autoca/` and `integration/platform/` on temporary ports with synthetic seeds, and run the 10-task comparison before writing `team/ADR-016_one-product-architecture.md`, `docs/architecture/PARITY.md`, and `tools/run_dev.{py,cmd}`.
- Parallel lanes (if started separately): B -> `B00`, C -> `C17`, D -> `D08`, E -> `E04`, F -> `F01`, S -> `S01`.

## 4. Verified state at C5 (R11, 27 Dec 2026, Linux sandbox)
- `integration/run_all_tests.py`: `45/45` suites PASSED; `skipped_not_run=1` (`app/tests`); `failed=[]`; `elapsed=109.4s` (`NOT_REPRESENTATIVE`).
  Includes `41` unittest suites (`1625` tests, `2` Windows `cmd.exe` skips in `integration/tests`), `web/node_tests` (`15/15`), `web/check_mutations` (`44/44`), `autoca/cpp_build`, and `autoca/manifest` (`88` files).
- `integration/tests/check_safety_net_mutations.py`: `NOOP: survived`, `mutants planted: 9, killed: 9`.
- `integration/run_all_mutations.py --only ASSEMBLER`: `PASS | planted=42 killed=41 doc_eq=1 survivors=0 elapsed=2.3s`.
- Red-test proof: temporary failing test in `rulepacks/SURCHARGE_FY2526` exited `1`, removed immediately.
- `integration/engine/coverage_matrix.py --check`: golden `26/30` calc (`0/30` approved), ITR-form `3/12` calc (`0/12` approved).
- `integration/scan_repo.py` (default): `CLEAN (0 findings)`.
- `integration/scan_repo.py --all`: `140` (`139` clean-clone pre-C1 baseline + `1` gitignored built `autoca/cpp_engine/tax_engine` binary; zero findings added).
- `git rev-parse HEAD:taxdesk`: `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact).

## 5. Known gaps and risks
- Independent CA approvals remain `0/30` golden and `0/12` ITR-form; all `claims.*` flags stay `false`.
- `G-INT-06`: `app/tests` (`181` tests) has `1` failure (`test_s1_hygiene.py:60` expects root `== {'app', 'contrib'}`); `app/tools/mutations_s1.py` writes inside `app/` and exits `0` despite survivors. Both stay outside `A00` paths.
- `scan_repo.py --all` still reports `139` pre-C1 findings (fixed in `WP A02` / `E04`) plus `1` `[BINARY_FILE]` when `autoca/cpp_engine/tax_engine` is built locally.
- Full 44-script `run_all_mutations.py` run is `NOT_RUN` (nightly CI scope; `WP A01` audits all scripts for H14 compliance).
- AutoCA privacy findings (`egress_probe.py`) and UX defects remain open for `WP C17` and `WP D08-D15`.
- Two backends, two web UIs, and two doc sets remain until `WP A18` and `WP D08`.
- Historical dated `contrib/DEV-*/*.md` reports keep their original `16/16` snapshots (H12).

## 6. Push (founder; Windows `cmd.exe`, one command per line)
Note: `relay/integrate-r11` builds on `relay/integrate-r10` (`ec2732e`, C4); pushing `relay/integrate-r11` includes both.
```
cd /d <your clone folder>
git fetch <downloads folder>\TAXDESK_RELAY_C5.bundle HEAD:refs/heads/relay/integrate-r11
git push origin relay/integrate-r11
```
