# DEV-11 S1.5 Report: `ENGINE_PROTOCOL_V1` Contract (Stage A / S1 Complete)

- **Date:** 2026-12-15
- **Owner:** `DEV-11` (`neon/work`)
- **Contract Directory:** `rulepacks/_contracts/ENGINE_PROTOCOL_V1/`
- **Status:** `DRAFT_UNAPPROVED` (0 of 30 golden cases and 0 of 12 ITR-form cases independently CA approved; all 8 claim flags strictly `false`)
- **Seal Check:** `git rev-parse HEAD:taxdesk` = `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`

## 1. Deliverables Built (`ENGINE_PROTOCOL_V1`: 43 files + MANIFEST.sha256)

- Documentation & Metadata: `SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, `pack.json`, `sources.json`
- Schema & FramingCodec: `engine_protocol.schema.json` (with `x-parameters`), `reference_model.py` (`encode_frame`, `decode_frame`, `read_exact`, `read_frame`, `write_frame`, `validate_request`, `validate_response`, `correlate_exchange`, `should_recycle_worker`, `serve_stream`, `validate`, `validate_json`, `run`, `run_json`), `make_manifest.py`
- Vectors & Tests: `scenarios.json` (12 hand-derived scenarios), `examples/valid/V01..V12` (12 valid fixtures), `examples/invalid/I01..I18` (18 invalid fixtures), `test_pack.py` (7 test methods including chunked partial pipe reads, pre-allocation oversize-header OOM trap, 0-length/truncated frame rejection, request-response ID/op correlation, `serve_stream()` end-to-end byte stream handling, hostile JSON/Python attacks, and 30 seeded byte-stream trials), `check_mutations.py` (26 single-change mutants)

## 2. Exact Commands Run & Results

| Check | Command (`python -I -B ...` from `<repo>`) | Observed Result |
|---|---|---|
| `ENGINE_PROTOCOL_V1` unit/framing/stream tests | `-m unittest discover -s rulepacks\_contracts\ENGINE_PROTOCOL_V1 -p "test*.py"` | `Ran 7 tests in 0.021s`, `OK` |
| `ENGINE_PROTOCOL_V1` mutation harness | `rulepacks\_contracts\ENGINE_PROTOCOL_V1\check_mutations.py` | `mutants planted: 26, killed: 26` |
| Manifest generate & verify (local & central) | `make_manifest.py --check` & `integration\make_manifest.py --dir ... --check` | `manifest OK: 43 file(s)` (both tools) |
| Repo hygiene scanner | `integration\scan_repo.py` | `scan_repo: CLEAN (0 findings)` |
| `integration` tests | `-m unittest discover -s integration\tests -p "test*.py"` | `Ran 20 tests in 1.389s`, `OK` |
| `RETURN_INPUT_V1` tests | `-m unittest discover -s rulepacks\_contracts\RETURN_INPUT_V1 -p "test*.py"` | `Ran 6 tests in 0.039s`, `OK` |
| `COMPUTE_RESULT_V1` tests | `-m unittest discover -s rulepacks\_contracts\COMPUTE_RESULT_V1 -p "test*.py"` | `Ran 7 tests in 0.123s`, `OK` |
| `ICI_0_1_1` tests | `-m unittest discover -s rulepacks\_contracts\ICI_0_1_1 -p "test*.py"` | `Ran 8 tests in 0.056s`, `OK` |
| `PACK_MANIFEST_V1` tests | `-m unittest discover -s rulepacks\_contracts\PACK_MANIFEST_V1 -p "test*.py"` | `Ran 7 tests in 0.133s`, `OK` |
| `ICI_0_1` tests (frozen) | `-m unittest discover -s rulepacks\_contracts\ICI_0_1 -p "test*.py"` | `Ran 51 tests in 0.283s`, `OK` |
| `DEDVIA_FY2526` tests | `-m unittest discover -s rulepacks\DEDVIA_FY2526 -p "test*.py"` | `Ran 211 tests in 2.296s`, `OK` |
| `SETOFF_FY2526` tests | `rulepacks\SETOFF_FY2526\test_pack.py` | `TESTS: passed 164/164` (`p95 0.691 ms` single-thread compute only; NOT VM claim) |

## 3. Gaps & What I Did NOT Do

- See `rulepacks/_contracts/ENGINE_PROTOCOL_V1/GAPS.md` (`G-EP-01`..`G-EP-03`).
- **What I did NOT do:**
  - Did NOT launch Linux `RLIMIT_AS` / `PR_SET_PDEATHSIG` process isolation in Windows sandbox (`S4`/`S5` supervisor scope).
  - Did NOT wire the live engine pipeline (`S3`) or Java `EngineAdapter` (`S4`/`S5`) yet.
  - Did NOT modify `taxdesk/`, `app/`, `qa/`, or frozen `rulepacks/_contracts/ICI_0_1/`.
