# Backend Test Strategy (`docs/testing/BACKEND_TEST_STRATEGY.md`)

**Status:** Active (`DRAFT_UNAPPROVED`, `production_ready: false`, `0/30` golden & `0/12` ITR CA sign-offs).

## Verification Layers
1. **Unit & Contract Tests:** Exact-paise arithmetic, state-machine transition guards, `RuleRegistry`, `LossLedger`, `tds_recon`, `eri_adapter`, `ca_signoff`, `doc_parser`, `kms_envelope`.
2. **Dual-Engine Independent Verification:** Path A (`autoca/cpp_engine/tax_engine`, C++20 `__int128`) vs Path B v1 (`integration/engine/orchestrator.py`, Python `Decimal` rulepacks) and Path B v2 (`autoca/backend/py_verifier_v2.py`, pure-Python exact integer paise).
3. **End-to-End Real-HTTP Simulation (`autoca/tests/simulate_1950_cases.py`):** Deterministic seeded (`20261224`) **1,950-case** suite over real TCP loopback HTTP against an ephemeral isolated server (`127.0.0.1:0`, `:memory:` SQLite).
4. **Mutation & Security Suites:** `docs/ca_review/check_mutations.py` (`30/30`), `autoca/tests/check_mutations_autoca.py` (`20/20`), `docs/security/tests/run_all.py` (`350/350`), `autoca/tests/test_authz_matrix_autoca.py` (`47/47` routes).
5. **Real Browser E2E:** `autoca/tests/browser_qa.py` (`32/32` checks) and `web/tests/browser_e2e_slice1.py` (`1/1`).
6. **Real InnoDB Database Testing:** `integration/platform/test_mariadb_innodb_concurrency.py` (`6/6` on disposable `MariaDB 11.8.9-MariaDB-4`; Oracle MySQL `8.4` remains `BLOCKED`).

## Pass Conditions
- HTTP status matches expected class (`200` for valid, `4xx` for invalid/forbidden/unauthenticated; zero `500`).
- Zero `NaN` / `Infinity` / non-finite leaks in JSON outputs.
- Zero cross-engine discrepancies (`discrepancies == []`) on dual-verified paths.
- `claims.independent_ca_approved`, `claims.approved`, `claims.filing_ready`, and `claims.production_ready` stay strictly `false`.
- Zero real PAN/Aadhaar/bank details stored in code or reports.
