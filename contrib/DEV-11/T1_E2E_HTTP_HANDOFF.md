# T1 Handoff - End-to-End HTTP Regression (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run

```cmd
python -I -B -m unittest discover -s integration\platform -p "test*.py"
python -I -B integration\platform\check_e2e_mutations.py
integration\prepush.cmd
```

## 2. Notes

- `test_e2e_regression.py` runs inside `integration/run_all_tests.py` automatically against a live `TaxDeskHTTPServer` on loopback + temp-dir SQLite DB.
- Tax outputs in `report["golden"]` / `report["itr"]` are labeled `SNAPSHOT_NOT_EXPECTED_VALUE` (deterministic hash regression checks, not CA signoff).

## 3. Next Task

- **`T2` — Engine Robustness:** Tests and fixes in `integration/engine/` for mid-request worker kill, hung worker timeout, pool exhaustion (`OVERLOADED`/`503` without deadlock), oversized/malformed frames, graceful worker shutdown (zero orphan processes), respawn after crash, and startup manifest tamper rejection + orchestrator/worker mutants.
