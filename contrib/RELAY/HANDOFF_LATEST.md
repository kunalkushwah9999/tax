# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, relay/integrate-r12)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (summary; H1-H20 in MASTER_PROMPT.md section 2): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), and `rulepacks/_contracts/ICI_0_1/` code/schema/vectors stay frozen. Money is `Decimal`, never float. No secrets, host paths, Drive refs, CRLF, `__pycache__`, zips or stub-marker comments. Stage explicit paths only, never `main`, never force-push. (Founder explicitly authorized automatic pushes of `relay/*` branches via official `gh api` on 27 Dec 2026.)

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Dev server: `python3 -I -B tools/run_dev.py` (Windows: `tools\run_dev.cmd`; `--check` to verify prereqs)
- Full safety net: `python3 -I -B integration/run_all_tests.py` (`46` runnable suites + `1` `SKIPPED_NOT_RUN` `app/tests`)
- Nightly mutations: `python3 -I -B integration/run_all_mutations.py --list` (`44` scripts)
- Scanner: `python3 -I -B integration/scan_repo.py --all` (`CLEAN`, `0` findings on clean tree!)
- Privacy probe (WP C17): `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>`

## 2. DONE list (recent)
- `C4` (`ec2732e`): relay r9 + AutoCA `ea2872b` merge, M3 prompt (88 WPs), `egress_probe.py`.
- `C5` (`4751dc8`): **`WP A00` = `DONE_UNVERIFIED`** (`45/45` suites, `run_all_mutations.py` `44` scripts, `9/9` mutants).
- `C6` (`9b8bcf6` / GitHub `e70ec8c`): **`WP A18` = `DONE_UNVERIFIED`** (`ADR-016` `PROPOSED`, `PARITY.md`, `RETIREMENT_PLAN.md`, `docs/architecture/README.md`, `tools/run_dev.{py,cmd}` + `6/6` tests).
- `r12`: **`WP A02` = `DONE_UNVERIFIED`** (`contrib/RELAY/reports/A02_R11.md`) - tightened `CONTRACT_POLICY` & `JSON_DUPLICATE_KEY` (`D-INT-08`, `D-INT-09`), added `DEPENDENCY_NOT_ALLOWLISTED` hook & `prepush --all` (`D-INT-10`), pre-authorised `ICI_0_1/sources.json` provenance-only edit (`DEC-TM-05`), cleared all `139` pre-C1 `--all` findings (`CLEAN`, `0` findings!), `39/39` scan mutants, `23/23` prepush mutants (fixed pre-existing vacuous `nonexistent_dir_xyz` probe), all `8` affected suites green.

## 3. NEXT
- **NEXT = `WP C17`** (`SENSITIVE-DATA EGRESS CONTROL AND SESSION HARDENING`, P0), followed by `WP A01` (mutation vacuity audit across all `44` scripts), `WP A03`–`A06` (worked examples, assurance calculator, routing, fuzzing), and `WP D08`–`D11` (simple & private frontend).

## 4. Verified state on `relay/integrate-r12` (27 Dec 2026)
- `integration/scan_repo.py` (default & `--all`, clean tree without gitignored `autoca/cpp_engine/tax_engine`): **`CLEAN (0 findings)`**.
- `integration/tests/check_mutations.py`: `39/39` killed; `check_prepush_mutations.py`: `23/23` killed (baseline verified).
- `integration/tests`: `45` tests OK (`2` Windows skips). Affected suites all OK: `docs/security/tests`, `qa/tests` (`170`), `team` (`8`), `DEDVIA` (`235`), `SALEXEMP` (`10`), `SALPERQ` (`9`), `SETOFF`, `ICI_0_1` (`51`).
- `git rev-parse HEAD:taxdesk`: `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact).

## 5. Known gaps and risks
- CA approvals remain `0/30` golden and `0/12` ITR-form; all `claims.*` flags stay `false`.
- `WP C17` P0 privacy gaps remain open on `autoca/backend/` until fixed (next commit).
- `A18-G2` (`PATCH /api/v2/clients/{cid}` invalid status `422` before tenant `404`), `A18-G3` (status enum wording), `A18-G4` (root `README.md` waits for `E04`), `G-INT-06` (`app/tests` standalone failure).
- Gitignored compiled binary `autoca/cpp_engine/tax_engine` adds `1` `[BINARY_FILE]` hit locally under `--all` when built.

## 6. Sync / Push
`relay/integrate-r11` is on GitHub at commit `e70ec8cd284f0b0615677e697a5aa63ec9fc02d6`. `relay/integrate-r12` builds directly on it.
