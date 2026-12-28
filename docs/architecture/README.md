# TaxDesk / AutoCA - Newcomer Start Guide (`docs/architecture/README.md`)

Status: DRAFT_UNAPPROVED (synthetic data only; `0` of `30` golden and `0` of `12` ITR-form independent CA sign-offs; not for real electronic filing or public launch).

> **Note:** Root `README.md` stays temporarily unchanged until `WP E04` applies or retires `team/DOC_HYGIENE.patch` (verified by `team/test_team_docs.py`). This guide is the current single entry point for running and testing the unified codebase (`team/ADR-016_one-product-architecture.md`, `PROPOSED`).

## 1. Quick Start (One Command, Offline)

Use synthetic data only (`AAAAA0000A`, `ZZZZZ9999Z`, `ABCDE1234F`, `ZZZZZ0000Z`, `example.invalid` emails).

**Linux / macOS:**

```sh
python3 -I -B tools/run_dev.py
```

**Windows (`cmd.exe`):**

```cmd
tools\run_dev.cmd
```

What `tools/run_dev.py` does:
1. Builds `autoca/cpp_engine/tax_engine` automatically when `g++` (C++20) is available (uses `make` when present, otherwise invokes `g++` directly).
2. Starts the primary backend (`autoca/backend/server.py`) serving the default UI (`autoca/web/`) on `http://127.0.0.1:8795/` with a throw-away `:memory:` DB (or pass `--db <path>` and `--port <port>`).
3. If `g++` is NOT installed on the machine, it exits cleanly with instructions to run via Docker (`autoca/deploy/Dockerfile`) or place a verified prebuilt binary (future `WP E05` release asset). Container execution on this sandbox was `NOT_RUN` because the Docker daemon is stopped.

Useful options:
- `python3 -I -B tools/run_dev.py --check` (check toolchain/paths without starting a server)
- `python3 -I -B tools/run_dev.py --port 8899 --db :memory:` (custom loopback port and DB)
- `python3 -I -B tools/run_dev.py --no-build` (skip compile when binary is already built)

## 2. Run All Tests & Safety Checks

```sh
python3 -I -B integration/run_all_tests.py
python3 -I -B integration/run_all_mutations.py --list
python3 -I -B integration/scan_repo.py
git rev-parse HEAD:taxdesk
```

What they verify:
- `integration/run_all_tests.py`: dynamically discovers and runs every Python `test*.py` suite across `rulepacks/`, `integration/`, `docs/`, `ops/`, `qa/`, `team/`, `web/`, `autoca/`, and `tools/` (one `-I -B` subprocess per suite, plus `web/node_tests`, `web/check_mutations`, `autoca/cpp_build`, `autoca/manifest`, and `services/*/suite.json`). `app/tests` is reported separately as `SKIPPED_NOT_RUN` (`G-INT-06`).
- `integration/run_all_mutations.py`: nightly runner for all `check*mutations*.py` scripts outside `taxdesk/` and `legacy/`. Use `--only <substr>` and `--jobs N`.
- `integration/scan_repo.py`: hygiene scanner (default git diff vs `origin/main`; `--all` scans the whole tree).
- `git rev-parse HEAD:taxdesk`: must always equal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (sealed Java 5.5.0 baseline).

## 3. Repository Map

| Path | Role |
|---|---|
| `autoca/` | Primary API (`autoca/backend/`), C++20 primary engine (`autoca/cpp_engine/`), default 9-tab UI (`autoca/web/`), deployment templates (`autoca/deploy/`) |
| `rulepacks/` | Independent Python second engine & statutory parameter reference (`ASSEMBLER_FY2526`, 19 other FY25-26 packs, `_contracts/`) |
| `integration/` | Unified test/mutation runners, hygiene scanner, manifest tool, rule-pack orchestrator, and legacy Stage A `platform/` API |
| `web/` | Earlier guided-wizard UI (frozen pending `WP D08` port into `autoca/web/`) |
| `tools/` | Unified dev launcher (`run_dev.py`, `run_dev.cmd`) and tests |
| `team/` | Architecture decision records (`ADR-011`, `ADR-012`, `ADR-014`, `ADR-016`) |
| `docs/architecture/` | This guide, `PARITY.md`, and `RETIREMENT_PLAN.md` |
| `contrib/RELAY/` | Relay master prompt (`MASTER_PROMPT.md`), `STATE.md`, `HANDOFF_LATEST.md`, and unit reports |
| `taxdesk/`, `legacy/` | Sealed / frozen historical baselines (never modify) |

## 4. Key Documents

- `team/ADR-016_one-product-architecture.md` - architecture decision and 10-task comparison (`PROPOSED`)
- `docs/architecture/PARITY.md` - capability-by-capability matrix and closing WPs
- `docs/architecture/RETIREMENT_PLAN.md` - freeze rules and parity gates before any deletion
- `contrib/RELAY/HANDOFF_LATEST.md` - current checkpoint, next WP, and honest limits
