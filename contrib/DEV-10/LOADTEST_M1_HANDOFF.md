# Load Test Kit Handoff (`LOADTEST_M1`) - DEV-10

Status: **NOT_REPRESENTATIVE / DRAFT_UNAPPROVED** (`ops/loadtest/`).

## 1. How to Run (`cmd.exe`)

1. Built-in 10-second low-load loopback self-test against real HTTP + SQLite + engine:
   `python -I -B ops\loadtest\load_runner.py --self-test`
2. Custom staged run against a running local or remote target:
   `python -I -B ops\loadtest\load_runner.py --url http://127.0.0.1:8790 --ramp-stages 2:5s,4:10s --think-ms 500 --seed 12345`
   *(Pass `--target-hardware-note "<CPU / RAM / OS>"` ONLY when running on actual target Oracle VM hardware; default reports always emit `NOT_REPRESENTATIVE`.)*
3. Verification suite:
   `python -I -B -m unittest discover -s ops\loadtest -p "test*.py"`
   `python -I -B ops\loadtest\check_mutations.py`
   `python -I -B ops\loadtest\make_manifest.py --check`

## 2. How to Extend Safely

- Never store capacity overclaims (`"supports N users"` etc.) anywhere in defaults, disclaimers, or hardware notes (`assert_no_capacity_overclaim` enforces failure).
- Keep `run_loadtest(base_url, concurrency=..., iterations_per_worker=..., think_ms=...)` backward-compatible so `ops/tests/test_ops.py` continues passing.

## 3. Known Traps & Top 3 Review Items

- **Per-IP Register Limit (`10/hr`):** Unproxied `127.0.0.1` traffic exceeding `10` `/auth/register` calls per hour triggers HTTP `429` (`rate_limited_429_count` tracks it cleanly separately without bogus `401` logins).
- **Parent `ops/MANIFEST.sha256` Note:** Per DEV-10 namespace rules, `DEV-10_LOADTEST_M1_r1.zip` writes only `ops/loadtest/**` (`make_manifest.py` + `MANIFEST.sha256` inside `ops/loadtest/`); Team Lead / `DEV-07` refreshes `ops/MANIFEST.sha256` upon merging `ops/loadtest/` into `main`.
- **Top 3 Review Checks:** (1) `429` vs `error_count` isolation (`test_06`), (2) hard-coded sentence guard pre-HTTP & post-probe (`test_01`), and (3) `10s` real-server low-load run & hardware metadata (`test_11`).
