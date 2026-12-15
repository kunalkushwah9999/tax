# DECISIONS - TaxDesk Stdlib Load Test Kit (`ops/loadtest/`)

- **DEC-LT-01 (Separate HTTP 429 Accounting):** HTTP `429` increments `rate_limited_429_count` separately from `error_count` (`error_rate = unexpected_errors / total_requests`). Rationale: `429` confirms rate-limiting health rather than failure; both counts appear clearly in the report.
- **DEC-LT-02 (Split Register + Login Scenarios + Legacy Aggregate):** Emit distinct `register` and `login` metrics AND keep `register_login` so existing callers (`ops/tests/test_ops.py`, `S8_E2E_BROWSER_REPORT.md`) stay unbroken.
- **DEC-LT-03 (Deterministic Seed via `random.Random(seed)`):** Derive synthetic user emails (`lt_<stage>_<wid>_<seq>_<hex>@example.invalid`), passwords, and `Idempotency-Key`s from per-worker child PRNG streams seeded from `--seed` (default `12345`) instead of non-deterministic `secrets`.
- **DEC-LT-04 (Bundled Sample Fixture + Isolated Self-Test Fallback):** Include `sample_ici_v01.json` in `ops/loadtest/` so standalone zip unpack verification works cleanly even outside `<repo>`, while running against real `integration.platform.server.create_server` whenever present.
- **DEC-LT-05 (Strict Capacity-Claim Regex Guard):** Validate the entire rendered JSON output string against `CAPACITY_CLAIM_GUARD_RE` before returning or printing.
