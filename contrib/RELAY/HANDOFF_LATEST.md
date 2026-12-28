# TaxDesk RELAY HANDOFF (`contrib/RELAY/HANDOFF_LATEST.md`)

- **Master Spec:** `contrib/RELAY/MASTER_PROMPT.md` | **Queue:** `contrib/RELAY/STATE.md`
- **Hard Rules (`H1–H20`):** `taxdesk/` seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` untouched. Practicing CA approvals remain honestly **`0/30` golden & `0/12` ITR**; all `8` `claims.*` flags remain `false`; benchmarks **`NOT_REPRESENTATIVE`**; `ALLOWED_WARNING_CODES = frozenset()`. Core stays stdlib + `Decimal`. Synthetic data only.

## 1. Master Queue Status: **`86/88` `DONE_UNVERIFIED`**, **`2` `BLOCKED`**, **`0` `PENDING`**
- **ALL `13/13` [P0] + ALL `26/26` [P1] + ALL `16/16` Lane B rule packs (`pack_intake 7/7`) + ALL local Lane C/D/E/F/S WPs DONE_UNVERIFIED.**
- **Flagship Addition:** `integration/engine/autoca_orchestrator.py` — deterministic multi-stage statutory DAG orchestrator chaining `period_registry`, `complex_packs_hook`, `capital_gains_pipeline`, `business_hooks`, `BUSINESS_BP`, `CLUBBING`, `AMT`, `ARREARS`, `CHECKLIST`, `RECON_AIS`, `NOTICE` + legal tax-savings optimizer (`H8` belated-filer guard) + Virtual Senior Reviewer (`s.44AB`/`s.148`/`F05` dividend fallback) + 4-tier honest router (`100+` scenarios OK, **`8/8` mutants killed**).
- **Strategy Blueprint:** `docs/strategy/TWO_YEAR_100CR_MASTERPLAN.md` (`ILLUSTRATIVE_SCENARIO_MODEL`, NOT a forecast; dual B2C + B2B2C CA-firm leverage).
- **Closed Final 8 WPs:** `C02` (`quota_guard.py`, `test_c02_limits.py`), `C06` (`upload_guard.py`, `test_upload_guard.py`), `C08` (`test_c08_obs_pii_zero.py`), `C13` (`test_c13_role_matrix.py`), `D01`–`D04` (`web/browser_tests/test_sc01_sc09.py` Chromium 156 + `web/RESULT_AND_CA_PARITY.md`).
- **4 `services/*/suite.json` added** (`assist`, `billing`, `docextract`, `notifications`) so `run_all_tests.py` has **0** `SKIPPED_NOT_RUN`.
- **Honest `BLOCKED` (`2`):** `A17` (needs `H-2` official CBDT schemas), `E06` (`dev-09/work` absent on GitHub API).

## 2. External Launch Blockers (Release Gate: `GATE_CLOSED` / `DRAFT ONLY`)
- `H-1` practicing CA sign-offs (`0/30` golden & `0/12` ITR), `H-2` official CBDT schemas/ERI, `H-3` human pentest, `H-4` DPDP/Terms counsel (`SL1-12` Grievance Officer), `H-5` OCI/MySQL 8.4/KMS/TLS/SMTP/payments/GSTN/TRACES, `H-6` target-VM load test, `H-7` Hindi translator, `H-15` brand choice (`LowTax` / `ShuddhKar` / `ReduceTaxPe`).
- **DO NOT merge to `main`** without explicit founder confirmation.
