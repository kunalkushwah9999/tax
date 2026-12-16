# Load Test Kit Report (`LOADTEST_M1`) - DEV-10

## 1. Verdict Claimed

`NOT_REPRESENTATIVE / DRAFT_UNAPPROVED, ready for lead review` (stdlib synthetic benchmark harness; does NOT substantiate production capacity targets).

## 2. What Was Built

- `ops/loadtest/load_runner.py` - Python stdlib multi-scenario HTTP load runner (`anonymous_compute`, `register`, `login`, `return_compute`, `returns_list` + legacy `register_login` aggregate) supporting `--ramp-stages`, `--think-ms`, fixed `--seed`, separate HTTP `429` counting, Linux `/proc/<pid>` CPU/RSS sampling, hardware probing, `--target-hardware-note`, real-server `--self-test`, and a hard-coded capacity-claim sentence guard.
- `ops/loadtest/sample_ici_v01.json` - Bundled valid `RETURN_INPUT_V1` fixture (`V01`) enabling offline/isolated unzip execution without hardcoding repo paths.
- `ops/loadtest/test_loadtest.py` - `11` stdlib tests covering sentence guard, `250` `Fraction` percentile/error-rate properties, localhost/remote classification, mock Linux `/proc` telemetry, real host hardware probing, separate `429` counting, non-JSON `502` resilience, seeded determinism, `--target-hardware-note`, ramp stages + think time, and live `10s` real-server self-test.
- `ops/loadtest/check_mutations.py` - `24` targeted mutants planted in a temporary copy (`24/24` killed).
- `ops/loadtest/make_manifest.py` & `ops/loadtest/MANIFEST.sha256` - Both-ways sorted SHA-256 manifest (`10` entries).
- `ops/loadtest/{SPEC,DESIGN,DECISIONS,GAPS,README}.md` - Full engineering spec, 10 failure modes, decisions, honest `H/M/L` gaps, and usage guide.
- `contrib/DEV-10/LOADTEST_M1_REPORT.md` & `contrib/DEV-10/LOADTEST_M1_HANDOFF.md` - Final report and handoff.

## 3. Baseline & Final Numbers

- **Baseline (`ops/tests`):** `Ran 3 tests in 1.076s` (`OK`) -- backward compatibility preserved.
- **Z2 Final (`ops/loadtest/`):**
  - `unittest discover`: `11` tests run, `11` passed (`Ran 11 tests in 16.635s`, including live 10s TaxDesk server self-test).
  - `check_mutations.py`: `mutants planted: 24, killed: 24` (`TAXDESK_LOADTEST_SELFTEST_S=0.25` in temp mutant copies).
  - `make_manifest.py --check`: `manifest OK: 10 file(s)`
  - `scan_repo.py ops/loadtest`: `scan_repo: CLEAN (0 findings)`
  - Seeded property & Fraction oracle (`random.Random(12345)`): `250` checks passed (`p50 <= p95 <= p99 <= max`).

## 4. Real 10-Second Self-Test Output (`NOT_REPRESENTATIVE`)

Measured on `2026-12-15T11:33:52Z` against live `integration.platform.server` (`127.0.0.1` loopback, SQLite WAL in temp dir, `pbkdf2_iterations=1000`, warm workers, `concurrency=2`, `think_ms=2200`, `seed=12345`):
- **Hardware:** `12th Gen Intel(R) Core(TM) i5-1235U`, `12` logical cores, `21130235904` bytes RAM (`19.68 GiB`), `Windows-11-10.0.26300-SP0`
- **Status:** `NOT_REPRESENTATIVE` (`target: localhost`, `tool_version: 1.1.0`, `server_process.status: SKIPPED_NO_PROC` on Windows)
- **Measured Requests:** `total_requests=50`, `error_count=0`, `error_rate=0.0`, `rate_limited_429_count=0`
  - `anonymous_compute` (`n=10`): `p50=28 ms`, `p95=92 ms`, `p99=92 ms`, `max=92 ms`
  - `register` (`n=10`): `p50=12 ms`, `p95=32 ms`, `p99=32 ms`, `max=32 ms`
  - `login` (`n=10`): `p50=4 ms`, `p95=14 ms`, `p99=14 ms`, `max=14 ms`
  - `return_compute` (`n=10`): `p50=24 ms`, `p95=33 ms`, `p99=33 ms`, `max=33 ms`
  - `returns_list` (`n=10`): `p50=12 ms`, `p95=30 ms`, `p99=30 ms`, `max=30 ms`

## 5. Verification Vector / Case Table

| Test ID | Checks Verified | Reference |
|---|---|---|
| `test_01` | Capacity-claim sentence guard rejects user-count phrasing pre-HTTP and inside hardware strings | `SPEC.md` Section 4 |
| `test_02` | `250` seeded `Fraction` percentile/error-rate invariants & boundary `0`/`1`/`100`-element cases | `DESIGN.md` #5 |
| `test_03` | Host classification (`127.0.0.1`, `localhost`, `::1` vs `remote`) | `SPEC.md` Section 3 |
| `test_04`..`test_05` | Mock Linux `/proc` CPU/RSS parsing, `SKIPPED_NO_PROC` fallback, Windows CPU/RAM probe | `DESIGN.md` #4 |
| `test_06`..`test_07` | Separate HTTP `429` bucket (0 errors) and non-JSON `502` counting without crash | `DEC-LT-01`, `DESIGN.md` #1, #10 |
| `test_08`..`test_10` | Seeded account reproducibility, all `5` scenarios, `--target-hardware-note`, ramp stages + think time | `DEC-LT-02`, `DEC-LT-03` |
| `test_11` | Real 10s loopback server run (repo mode) / local HTTP loop (isolated unzip check) | `SPEC.md` Section 2 |

## 6. Parameter Table

| Parameter | Default Value | Source / Citation | Reading Level |
|---|---|---|---|
| `TOOL_VERSION` | `"1.1.0"` | Engineering metadata (`ops/loadtest/`) | `PRODUCT_POLICY` (non-tax) |
| `seed` | `12345` | Fixed deterministic PRNG seed (`DEC-LT-03`) | `PRODUCT_POLICY` (non-tax) |
| `HTTP timeout` | `10` s | Socket guard (`load_runner.py`) | `PRODUCT_POLICY` (non-tax) |
| `run_self_test` defaults | `duration_s=10.0`, `concurrency=2`, `think_ms=2200` | Low-load self-test (`DEC-LT-01` under `10/hr` IP reg cap) | `PRODUCT_POLICY` (non-tax) |

(Uses `sample_ici_v01.json` as input payload; introduces zero statutory tax numbers.)

## 7. Gap List (`GAPS.md`)

- `G-LT-01` (**H**): Loopback laptop results (`NOT_REPRESENTATIVE`) do NOT validate Oracle VM / Nginx / MySQL capacity targets.
- `G-LT-02` (**M**): Live Linux `/proc/<pid>` sampling tested via mock `/proc` tree on Windows (`SKIPPED_NO_PROC` live on Windows).
- `G-LT-03` (**M**): Closed-loop workers experience coordinated omission if server stalls.
- `G-LT-04` (**L**): Whole-millisecond timing saturates sub-1 ms requests to `0 ms`.

## 8. Open Legal Questions for a CA

None introduced by `ops/loadtest/` (tax rules are outside load-testing scope).

## 9. What I Did NOT Do

- Did NOT run against a remote Oracle Always Free VM (`2 OCPU`, `12 GB`), Nginx TLS, or MySQL 8.
- Did NOT measure real Linux kernel `/proc/<pid>/stat` ticks on a live Linux server (`SKIPPED_NO_PROC` on Windows host).
- Did NOT edit `ops/MANIFEST.sha256` outside DEV-10's namespace (`ops/loadtest/**` carries its own `MANIFEST.sha256`).
- Did NOT make any capacity claim regarding production users or concurrent scale targets.

## 10. Section 10 Fresh-Directory Self-Check

Verified on reproducible `DEV-10_LOADTEST_M1_r1.zip` unpacked cleanly into an isolated empty `fresh/` directory:
- Namespace check: ONLY `ops/loadtest/**` and `contrib/DEV-10/LOADTEST_M1_{REPORT,HANDOFF}.md` (`13` entries; zero root files, zero nested zips).
- Byte hygiene scan: zero `\r` bytes, zero non-ASCII bytes, zero absolute paths, zero Drive links, zero capacity-claim phrases.
- Standalone `unittest discover -s ops/loadtest`, `make_manifest.py --check` (`10` files OK), and `check_mutations.py` (`24/24` killed) pass cleanly in `fresh/`.
