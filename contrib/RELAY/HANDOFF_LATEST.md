# TAXDESK RELAY HANDOFF - LATEST (R11, 27 Dec 2026, checkpoint C6)

Read this first, then read `contrib/RELAY/MASTER_PROMPT.md` (version M3) completely.
Hard rules (summary; full text H1-H20 in MASTER_PROMPT.md section 2): NEVER claim CA-approved, verified or filing-ready; independent CA counts stay `0/30` (golden) and `0/12` (ITR-form) and all 8 `claims.*` flags stay `false`. Synthetic data only (4 placeholder PANs, `example.invalid` emails). Sealed `taxdesk/` tree seal hash stays byte-identical (`d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`), and `rulepacks/_contracts/ICI_0_1/` stays frozen. Money is `Decimal`, never float. No secrets, host paths, Drive refs, CRLF, `__pycache__`, zips or stub-marker comments in commits. Workers never push to GitHub (H10: founder pushes), never commit to `main`, never force-push, and stage explicit paths only. Code/docs/commits in English ASCII; final message to founder in simple Hinglish (<= 12 lines). Next relay worker is `R12` (unless continuing as `R11`).

## 1. How to run (offline; Windows: `python` instead of `python3`)
- Unified dev launcher (`autoca/backend/` + `autoca/web/` on one loopback port, builds C++ engine when `g++` exists):
  `python3 -I -B tools/run_dev.py`   (Windows: `tools\run_dev.cmd`; check only: `--check`)
  Open `http://127.0.0.1:8795/` (synthetic data only, `DRAFT_UNAPPROVED`).
- Full safety net (all discovered suites incl. `tools/tests`, ~109s):
  `python3 -I -B integration/run_all_tests.py`
- Nightly mutation runner (`44` tracked `check*mutations*.py` scripts):
  `python3 -I -B integration/run_all_mutations.py --list`
- Hygiene scanner:
  `python3 -I -B integration/scan_repo.py` (default) / `--all` (whole tree)
- Privacy probe (start of WP C17):
  `python3 -I -B contrib/RELAY/starter/egress_probe.py <base url>`
- Manifests (after editing any owned folder): run `<folder>/make_manifest.py` (`--check` to verify)
- Checkpoint zip + bundle (after commit): `sh contrib/RELAY/mkzip.sh <outdir> C<n>`

## 2. DONE list (recent checkpoints)
- `C4` (`ec2732e`, R10, 27 Dec 2026): merged relay line (`r9`) + AutoCA line (`ea2872b`), M3 master prompt (88 WPs), `egress_probe.py`.
- `C5` (`4751dc8`, R11, 27 Dec 2026): **`WP A00` = `DONE_UNVERIFIED`** (`contrib/RELAY/reports/A00_R11.md`) - dynamic `run_all_tests.py` (`45/45` runnable suites + `1` `SKIPPED_NOT_RUN` `app/tests`), `run_all_mutations.py` (`44` scripts), `check_safety_net_mutations.py` (`9/9` killed).
- `C6` (R11, 27 Dec 2026, `relay/integrate-r11`): **`WP A18` = `DONE_UNVERIFIED`** (`contrib/RELAY/reports/A18_R11.md`):
  - Ran 10-task live comparison of `autoca/` vs `integration/platform/` on temp ports with synthetic seeds (`NOT_REPRESENTATIVE`).
  - Wrote `team/ADR-016_one-product-architecture.md` (`PROPOSED`: `autoca/backend/` primary API, `autoca/cpp_engine/` primary engine, `rulepacks/` independent second engine and legal reference, SQLite WAL Stage A, `autoca/web/` default shell pending `WP D08`).
  - Wrote `docs/architecture/PARITY.md` (30-row matrix), `docs/architecture/RETIREMENT_PLAN.md` (zero deletions), and `docs/architecture/README.md` (unified newcomer guide).
  - Added `tools/run_dev.py`, `tools/run_dev.cmd`, and `tools/tests/test_run_dev.py` (`6/6` tests OK; live smoke `health=200`, `ui=200`, `72849` bytes).
  - Updated `autoca/README.md` pointer; regenerated `team/MANIFEST.sha256` (`10` files) and `autoca/MANIFEST.sha256` (`88` files).

## 3. NEXT
- **NEXT = `WP A02`** (`SCANNER RELAXATION DECISION`, P0, after `A00`).
- First action: claim `A02` in `contrib/RELAY/STATE.md`, inspect `git log -p -- integration/scan_repo.py`, decide `CONTRACT_POLICY` and `JSON_DUPLICATE_KEY` relaxations with positive/near-miss tests + mutants, and drive `scan_repo.py --all` to `CLEAN`.
- Parallel ready lanes: B -> `B00`, C -> `C17` (P0 egress/cookie/PAN-mask fixes!), D -> `D08` (UI shell decision), E -> `E04` (retire/apply `DOC_HYGIENE.patch` + root `README.md`), F -> `F01`, S -> `S01`.

## 4. Verified state at C6 (R11, 27 Dec 2026, Linux sandbox)
- `tools/run_dev.py` live smoke: `health=200 ui=200 ui_bytes=72849`.
- `integration/run_all_tests.py`: `45/46` passed (`108.6s`, `NOT_REPRESENTATIVE`, `skipped_not_run=1` `app/tests`); only `team` failed due to 1 en-dash in `ADR-016`. Fixed to ASCII `-`, re-ran `--only team` (`1/1` passed, `8` tests OK). `tools/tests` `6/6` OK, `autoca/tests` `133/133` OK, `web/node_tests` `15/15`, `web/check_mutations` `44/44`.
- 10-task compare (`NOT_REPRESENTATIVE`, `i5-1235U`, `12` threads, `19 GiB` RAM, Python `3.14.11`): AutoCA compute `1.3 ms` (`50`-way `p95=21.18 ms`) vs Platform `13.8 ms` (`50`-way `p95=243.03 ms`); AutoCA `pan_masked='AB***1234F'` vs Platform `'*****0000*'`.
- Manifests OK: `team` (`10`), `autoca` (`88`), `integration` (`70`).
- `integration/scan_repo.py` (default): `CLEAN (0 findings)`.
- `git rev-parse HEAD:taxdesk`: `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (intact).

## 5. Known gaps and risks
- Independent CA approvals stay `0/30` golden and `0/12` ITR-form; all `claims.*` flags stay `false`.
- `A18-G1` (P0, `WP C17`): `autoca/backend/` exposes 7/10 PAN chars, full email/`tenant_id` in `/auth/me`, bearer token in JSON bodies, cookie missing `Secure`/`__Host-`.
- `A18-G2` (P0, `WP C02`): `PATCH /api/v2/clients/{cid}` returns `422` for an invalid status before tenant check (`404` on valid status).
- `A18-G3` (P1, `WP E08`): AutoCA client status enum has a final-filing-sounding label; needs cleanup alongside `8` `claims.*` flags.
- `A18-G4` (P2, `WP E04`): root `README.md` stays at 2026-12-08 until `team/DOC_HYGIENE.patch` is applied/retired (`team/test_team_docs.py:test_05`).
- `G-INT-06`: `app/tests` (`181` tests) has `1` standalone drop-zip failure (`SKIPPED_NOT_RUN`).
- Docker build/run is `NOT_RUN` (`DOCKER_DAEMON_DOWN` here); Windows `cmd.exe` live runs are `NOT_RUN` on Linux.
- Founder decisions pending: `ADR-016` (`PROPOSED`), `WP D08`, and product name (`H-15`: `TaxDesk` vs `LowTax`).

## 6. Push (founder; Windows `cmd.exe`, one command per line)
Note: `relay/integrate-r11` includes `C4` (`ec2732e`), `C5` (`4751dc8`), and `C6`.
```
cd /d <your clone folder>
git fetch <downloads folder>\TAXDESK_RELAY_C6.bundle HEAD:refs/heads/relay/integrate-r11
git push origin relay/integrate-r11
```
