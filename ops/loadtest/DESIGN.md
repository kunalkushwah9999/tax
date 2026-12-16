# DESIGN - TaxDesk Stdlib Load Test Kit (`ops/loadtest/`)

## 1. Architecture

- Pure Python stdlib (`http.client`, `concurrent.futures.ThreadPoolExecutor`, `random.Random(seed)`, `time.monotonic`, `json`, `os`, `platform`, `re`).
- Ramp execution: each `(concurrency, duration_seconds)` stage launches a synchronized pool of workers that execute scenarios sequentially with deterministic `seed`-derived synthetic credentials and optional `think_ms` sleeps until stage duration expires (or single-shot `iterations_per_worker` when `--ramp-stages` is omitted).
- Rate-limit accounting: HTTP `429` increments `rate_limited_429_count` per scenario and top-level without inflating `error_count`, allowing operators to verify anti-abuse throttling separately from `5xx`/socket errors.
- Standalone portability: bundles `sample_ici_v01.json` locally while preferring live repo `rulepacks/ASSEMBLER_FY2526/examples/valid/V01_on_time_dual_new_lower.json` when available.

## 2. Ten Ways This Unit Can Be Silently Wrong (and Catching Tests)

1. **HTTP 429 conflated with 500 server crashes:** Masks whether rate limiter worked vs server failed. Caught by `test_429_counted_separately_from_errors`.
2. **Capacity overclaim slipping into report notes or prose:** e.g. forbidden `"supports N users"` phrasing. Caught by `test_sentence_guard_blocks_capacity_overclaims`.
3. **Missing NOT_REPRESENTATIVE label on loopback/non-target hardware:** Misleads readers into treating laptop timings as production proof. Caught by `test_not_representative_default_and_target_note_behavior`.
4. **`/proc` lookup crashing on Windows or non-Linux hosts:** Causes runtime `FileNotFoundError`. Caught by `test_proc_metrics_skips_cleanly_without_proc_and_reads_mock_linux_proc`.
5. **Dividing by zero on `0` requests in empty scenario bucket:** Throws `ZeroDivisionError` in `error_rate` or `p99`. Caught by `test_percentile_and_error_rate_oracle_edge_cases`.
6. **Non-deterministic credentials across identical `--seed` runs:** Prevents repeatable test traffic. Caught by `test_fixed_seed_produces_reproducible_synthetic_credentials`.
7. **Target classification treating `127.0.0.1` / `::1` as `"remote"`:** Caught by `test_target_classification_localhost_vs_remote`.
8. **Backward incompatibility breaking `ops/tests/test_ops.py`:** Missing `run_loadtest(..., concurrency=2, iterations_per_worker=1)` signature or missing `anonymous_compute` / `return_compute` counts. Caught by running both `test_loadtest.py` and `ops/tests/test_ops.py`.
9. **Think time or ramp stages silently ignored (`sleep(0)`):** Under-counts elapsed duration. Caught by `test_ramp_stages_and_think_time_execute_reliably`.
10. **Hostile server non-JSON 502/HTML error crashing parser:** `json.loads` unhandled `JSONDecodeError`. Caught by `test_non_json_error_response_counted_cleanly`.
