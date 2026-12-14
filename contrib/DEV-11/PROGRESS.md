# PROGRESS - DEV-11 (Gemini 4 Neon)

Updated: 2026-12-15 05:30 IST   Mode: A   Branch: neon/work   Base: origin/main 220c374

## Seal

`git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` (OK — matches `origin/main:taxdesk`)

## Baseline

| suite | command | tests | result |
|---|---|---|---|
| `ICI_0_1` | `python -I -B -m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | 51 | PASS (`OK`, `2.148s`); `check_mutations.py`: `28/28` killed; `MANIFEST.sha256` `0` mismatches |
| `DEDVIA_FY2526` | `python -I -B -m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | 211 | PASS (`OK`, `7.306s`); `check_mutations.py`: `101/101` killed; `make_manifest.py --check` `40` files |
| `SETOFF_FY2526` (discover) | `python -I -B -m unittest discover -s rulepacks\SETOFF_FY2526 -p "test*.py"` | 0 | exit `1` (`NO TESTS RAN` — expected baseline; custom runner) |
| `SETOFF_FY2526` (direct) | `python -I -B rulepacks\SETOFF_FY2526\test_pack.py` | 164 | PASS (`164/164`; sandbox p95 `4.151 ms` DUAL); `check_mutations.py`: `54/54` killed; `contract_probe.py`: exit `3` (`V08` `ici.credits`); `MANIFEST.sha256` `0` mismatches |
| `DEV-03/ICI_PEER_CHECK` | `python -I -B contrib\DEV-03\ICI_PEER_CHECK\check_peer_vectors.py --mutate` | 17 (+12 self-tests) | PASS (`17/17` vectors, `75` reading fields, `12/12` self-tests, `15/15` killed, `9` manifest files verified) |
| `app` (S1) | `python -I app\tests\run_all.py` | 181 | FAIL (`127` passed, `1` failed `T-HYG-03`, `53` skipped `SKIPPED_NO_JDK`); `mutations_s1.py`: `93/127` killed (`34` Java-only survived); `make_manifest.py --check` `manifest OK` |
| `docs/security` | `python -I docs\security\tests\run_all.py` | 350 | FAIL (`342` passed, `1` failed CRLF byte length, `7` `[WinError 1314]` symlink errors); `test_checker.py` `244/244`; `--docs` mutations `46/46`; `check_threat_model.py` `--no-baseline` `80/81` killed (`1` equiv `M072`); default `check_mutations.py` exit `2` on baseline; `verify_source_claims.py --repo .` exit `1`; `make_manifest.py --verify` `RESULT: OK` |
| `qa` | `python -I -B -m unittest discover -s qa\tests -p "test*.py"` | 80* (+hang) | `test_properties.py` `11/11` PASS; `test_hostile.py` `27/27` PASS; `test_units.py` `38/39` (`1` fail Windows path sep); `test_verify_delivery.py` `3` PASS then hung on `vd_run.py` `taskkill` in sandbox; `check_mutations.py --validate` `97` edits OK (full execution NOT RUN due to baseline hang); `verify_delivery.py . --static-only` `REJECT` (`S1:29 S2:4 S3:5 W:1`) |

## Steps

Scope follows `ADDENDUM` (in scope: `S0`, `S1.0..S1.5`, `S2`, `S3.5`, `S4`, `S5.1..S5.5`, `S8`; out of scope: `DEV-01..05`, `DEV-07`, `DEV-08`, `DEV-10`).

- [x] `S0` — Orientation, baseline, state files (2026-12-15, commit `d1dc9ba` pushed to `origin/neon/work`, 5 files added in `contrib/DEV-11/`, baseline suites + `check_threat_model.py` mutations recorded)
- [ ] `S1.0` — Schema & contract rules + glossary (`contrib/DEV-11/specs/SCHEMA_CONTRACT_RULES.md`, `docs/GLOSSARY.md`)
- [ ] `S1.1` — `ICI_0_1_1` contract (`rulepacks/_contracts/ICI_0_1_1/`) incorporating `ICI_0_1/OPEN_QUESTIONS.md` & `DEV-03/ICI_PEER_CHECK`
- [ ] `S1.2` — `COMPUTE_RESULT_V1` contract (`rulepacks/_contracts/COMPUTE_RESULT_V1/`)
- [ ] `S1.3` — `RETURN_INPUT_V1` contract (`rulepacks/_contracts/RETURN_INPUT_V1/`)
- [ ] `S1.4` — `ASSEMBLER_IO_V1` contract (`rulepacks/_contracts/ASSEMBLER_IO_V1/`)
- [ ] `S1.5` — `ENGINE_PROTOCOL_V1` contract + `ADR-014` (`rulepacks/_contracts/ENGINE_PROTOCOL_V1/`, `contrib/DEV-11/adr/ADR-014_engine_protocol.md`)
- [ ] `S2` — Engine host (`127.0.0.1:8791`) + assembler (adopt `DEV-03` `ASSEMBLER_FY2526` if landed) + pack adapters + `integration/run_engine_smoke.py`
- [ ] `S3.5` — Golden runner (`integration/run_golden.py`) across `G01..G30`
- [ ] `S4` — CA review kit (`integration/ca_review_kit/`: `build_packet.py`, `compare_ca_results.py`, Hinglish `README.md`)
- [ ] `S5.1` — Platform server skeleton (`app/` on `127.0.0.1:8790`, reuse `DEV-06` strict JSON/HTTP hardening if landed; requires real JDK 17+)
- [ ] `S5.2` — Platform identity (register, login, logout, `__Host-` sessions, single-slot PBKDF2, CSRF, trusted-proxy IP)
- [ ] `S5.3` — Platform tenancy & roles (`app/api/permissions.json`, composite keys, 404 not 403, escalation code)
- [ ] `S5.4` — Platform returns & compute (`POST /api/v1/compute`, `/returns/{id}/compute`, `EngineAdapter`, immutable runs)
- [ ] `S5.5` — Platform plumbing (`Idempotency-Key`, `ETag`/`If-Match`, cursor pagination, hash-chained audit log, retention, erasure)
- [ ] `S8` — Unified `integration/run_all_tests.py` + e2e smoke + Stage A Definition of Done

## READY_FOR_REVIEW

S0 after commit `d1dc9ba` (pushed to `origin/neon/work`)

## Decisions

- `D11-001` — Reduced `DEV-11` scope followed strictly per `ADDENDUM` — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`
- `D11-002` — Recorded `Q11-001` (missing JDK) & `Q11-002` (Windows Store Python alias); keep plain `python` in `cmd.exe` docs (`R20`) — `contrib/DEV-11/QUESTIONS.md`
- `D11-003` — Preserved all sealed and out-of-scope baseline trees untouched despite Windows baseline findings — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`
- `D11-004` — Unpacked `incoming-zips/` legacy packs only into external scratch directory outside `<repo>` — `contrib/DEV-11/S0_ORIENTATION_REPORT.md`

## Open questions

(see `contrib/DEV-11/QUESTIONS.md` for `Q11-001` and `Q11-002`)

## Top gaps

1. **H — Missing JDK (`Q11-001`):** No `java` binary exists on this machine; `53` `app/` Java tests skip (`SKIPPED_NO_JDK`) and `34` Java mutants survive (`B07`, `B08`, `J01..J32`). Blocks `S5` exit gate (`app/GAPS.md` G-17).
2. **H — Upstream ICI Contract & Pack Drift:** `SETOFF_FY2526` uses a custom runner and `contract_probe.py` exits `3` (`V08` `ici.credits`); `DEDVIA_FY2526` relies on assumed ICI paths (`G-01`); `ICI_0_1` has peer findings (`DEV-03/ICI_PEER_CHECK`).
3. **H — Zero Independent Approvals:** `0` of `30` golden cases and `0` of `12` ITR reviewer cases have CA approval; `DEDVIA` `G-04` and `SETOFF` `G-03` carry unresolved `ADR-011` rupees differences (`Rs 1,10,000 vs 70,000`, `Rs 40,000 vs 35,000`, `Rs 5,000`).
4. **M — Platform S1 Repository & Security Gaps (`app/GAPS.md`):** Strict JSON/HTTP hardening (`G-18`), audit verification (`G-07`), and escalation enforcement (`G-10`) do not exist yet; `T-HYG-03` fails at integrated repo root.
5. **M — Windows Sandbox Test Friction (`docs/security`, `qa/`):** `[WinError 1314]` symlinks + CRLF break `docs/security` baseline (`8/350`) and `qa/vd_run.py` `taskkill` hangs `test_verify_delivery.py` in this sandbox; `docs/security/GAPS.md` `G01` (`verify_source_claims.py` exit `1`) remains open.

## NEXT ACTION

Start `S1.0` after `git fetch origin`: verify upstream commits against `ADDENDUM`/`R19`, read `rulepacks/README.md`, `rulepacks/_contracts/ICI_0_1/SPEC.md`, and `app/docs/API_CONVENTIONS.md` contracts context, and author `contrib/DEV-11/specs/SCHEMA_CONTRACT_RULES.md` and `docs/GLOSSARY.md` following Quality Lock Stage 1 (`THINK`).
