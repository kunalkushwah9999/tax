# TaxDesk Phase 32 Execution Baseline (`docs/final/EXECUTION_BASELINE.md`)

**Date:** `2026-12-24`  
**Branch:** `feat/blocker-closure-b1-b7` (tag: `phase-32-final-rc-start` at `b2c5706`)  
**Remote `origin/feat/blocker-closure-b1-b7` SHA (read via `gh api`):** `d14f2311...` (Phase 24; open PRs: `[]`)  
**Sealed `taxdesk/` Git Tree SHA-1:** `d7a3622e...` (739 files, intact)

## 1. Verified Host Environment
- **OS:** Linux kali `7.3.7+kali.3-amd64` x86_64
- **CPU / RAM / Disk:** `12` logical CPUs, `19Gi` RAM (`14Gi` available), `449G` root (`225G` available)
- **Runtimes:** Python `3.14.11`, OpenJDK `25.0.5.1`, `g++ 16.2.0`, MariaDB `11.8.9`, Chromium `156.0.8078.149`, Firefox `153.8.0esr`
- **Absent locally:** `docker`, `podman`, `tesseract`, Oracle MySQL `8.4`, WebKit/Safari, native Android SDK

## 2. Live Application Endpoints Verified (`HTTP 200`)
- `http://127.0.0.1:8788/` — Sealed `taxdesk/` Java `5.5.0` (`PORT_8788: 200`)
- `http://127.0.0.1:8790/` — Slice 1 (`integration/platform/` + `web/`, `PORT_8790: 200`)
- `http://127.0.0.1:8795/health` — AutoCA Phase 32 (`PORT_8795: 200`)

## 3. Independently Reproduced Test Counts (Current Session)
| Suite | Exit | Exact Result | Distinction |
|---|---|---|---|
| `autoca/tests` (`unittest`) | `0` | `118/118` OK (`11.387s`) | Automated unit/API/AuthZ (`60/60` routes) |
| `audit_golden_itr_complex_p29.py` | `0` | `30/30` golden (`24/24` 3-way match, `G29`/`G30` escalated), `12/12 + 6` ITR, `600/600` complex | Math match != CA approval (`0/30`, `0/12` `PENDING`) |
| `audit_tax_domains_p24.py` | `0` | `1,650/1,650` PASS (`7.82s`) | Domain audit vs independent oracles |
| `simulate_1950_cases.py` | `0` | `1,950/1,950` PASS (`99.3 RPS`, `peak_mb=17.89`) | Local synthetic HTTP load (`NOT_REPRESENTATIVE`) |
| `run_extreme_15_categories_p32.py` | `0` | `15/15` PASS | All 15 requested complexity categories |
| `integration/platform` | `0` | `46/46` OK (`17.147s`, MariaDB `11.8.9` `6/6`) | MariaDB != Oracle MySQL `8.4` |
| `integration/tests` | `0` | `27/27` (`2` skipped) OK (`integration/MANIFEST.sha256` `66` files) | Manifest/prepush integrity |
| `web/tests` | `0` | `2/2` OK | Slice 1 web checks |
| `ops/tests` | `0` | `3/3` OK | Ops backup/restore checks |
| `docs/ca_review` | `0` | `28/28` OK | Offline CA packet verifier |
| `docs/security/tests/run_all.py` | `0` | `350/350` PASS (`13.2s`) | Defensive security tests |
| `taxdesk/manage.py doctor` | `0` | `739` files verified, `integrity_ok: true`, `production_ready: false` | Sealed baseline |
| `launch_gate_check.py` | `1` | `LAUNCH_BLOCKED` (`15` blockers) | Intentional safety gate |
