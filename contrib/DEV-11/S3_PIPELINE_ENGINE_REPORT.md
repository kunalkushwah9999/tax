# S3 Report - ASSEMBLER_FY2526 & ENGINE_PROTOCOL_V1 Orchestrator (`DEV-11`)

Date: 2026-12-15   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED** (`0/30` golden cases and `0/12` ITR-form cases independently CA reviewed).

## 1. Deliverables Built

1. **`rulepacks/ASSEMBLER_FY2526/` (`35` manifest files + `MANIFEST.sha256`):**
   - Full standard pack layout (`SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `pack.json`, `sources.json`, `rules.json`, `reference_model.py`, `scenarios.json`, `12` valid + `10` invalid fixtures, `test_pack.py`, `check_mutations.py`, `make_manifest.py`).
   - Implements the complete ADR-012 pipeline from `RETURN_INPUT_V1` (plus wrapped `{return_input, chapter_via?, as_of?}` and OpenAPI `{ici}` passthrough):
     `SALEXEMP_FY2526 + HPOS_FY2526 -> SETOFF_FY2526 -> DEDVIA_FY2526 -> LIABILITY_FY2526 -> COMPUTE_RESULT_V1` + `to_openapi_envelope()`.
   - Enforces R16 belated return suppression (`BELATED_REGIME_CHOICE_NEEDS_CA`), `ADR-011` `ORDER_DEPENDENT` propagation into `open_questions` (evaluating alternative `ABILITY` tax impact cleanly alongside `amount_used`), preceding-day age attainment (`G19..G22`), auto `80TTA`/`80TTB` OLD-regime mapping (`G16..G22`), single taxpayer standard deduction across multi-employers (`G23`), HP loss set-off & carry-forward (`SETOFF_FY2526`), `G25..G29` fail-closed scope blocks, and `G30` provisional incomplete-deduction suppression (`INCOMPLETE_DEDUCTION_INVENTORY`).
2. **`integration/engine/` (`7` new files (`__init__.py` + `6` modules/configs) + updated `integration/MANIFEST.sha256` with `16` files at `S3`, later expanded to `31` files at `S7`/`S8`):**
   - `config.json`: Startup contract/pipeline manifest registry & worker policy limits.
   - `orchestrator.py`: Loads and verifies `PACK_MANIFEST_V1` (`verify_repo_bindings`) and file-level `MANIFEST.sha256` digests on startup (supporting 2-column and legacy 3-column/1-space manifest formats, fail-closed on tamper/unlisted files/claim flips).
   - `worker.py`: Standalone `python -I -B` stdin/stdout frame server speaking `ENGINE_PROTOCOL_V1` (`serve_stream`, `PING`, `COMPUTE`, `SHUTDOWN`, `expected_bundle_sha256` check) + `EngineWorkerClient` managing isolated worker subprocesses with worker recycling (`max_calls_per_worker`).
   - `golden_runner.py`: Evaluates all `30` cases in `taxdesk/golden_cases_v0.json` and cross-checks `12` cases in `taxdesk/itr_forms/reviewer_cases_v1.json` (`0/30` and `0/12` approved).
   - `test_engine.py` & `check_mutations.py`: Live subprocess tests, manifest tamper traps, oversize frame rejection, and `22` semantic mutants across `orchestrator.py` and `worker.py`.

## 2. Verification Results

| Check | Command | Result |
|---|---|---|
| `ASSEMBLER_FY2526` manifest | `python -I -B rulepacks/ASSEMBLER_FY2526/make_manifest.py --check` | `manifest OK: 35 file(s)` |
| `ASSEMBLER_FY2526` unit/oracle/golden suite | `python -I -B -m unittest discover -s rulepacks/ASSEMBLER_FY2526 -p "test*.py"` | `9` tests OK (`0.598s`; 30/30 golden, 12/12 ITR, 16/16 vectors, Fraction oracle, hostile JSON) |
| `ASSEMBLER_FY2526` mutations | `python -I -B rulepacks/ASSEMBLER_FY2526/check_mutations.py` | `mutants planted: 26, killed: 26` |
| `integration/` manifest | `python -I -B integration/make_manifest.py integration --check` | `manifest OK: 16 file(s)` |
| `integration/engine` tests | `python -I -B -m unittest discover -s integration/engine -p "test*.py"` | `5` tests OK (`8.018s`; live stdio subprocess, tamper trap, recycle, 30+12 corpus) |
| `integration/engine` mutations | `python -I -B integration/engine/check_mutations.py` | `mutants planted: 22, killed: 22` |
| `integration/tests` | `python -I -B -m unittest discover -s integration/tests -p "test*.py"` | `20` tests OK (`2.793s`) |
| Security & hygiene scan | `python -I -B integration/scan_repo.py rulepacks/ASSEMBLER_FY2526` and `integration` | `scan_repo: CLEAN (0 findings)` on both |
| Seal check | `git rev-parse "HEAD^{tree}:taxdesk"` | `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` intact |

## 3. What I Did NOT Do

- Did not build the S4/S5 HTTP REST server & database layer (`app/`) or S6 web UI (`web/`) in this milestone — those are next (`S4..S8`).
- Did not obtain CA approval for any golden (`0/30`), ITR-form (`0/12`), or `ADR-011` `ORDER_DEPENDENT` legal reading.
- Did not execute the pre-existing Java bench (`EngineBench.java`) — no JDK is installed in this environment (`Q11-001`).
