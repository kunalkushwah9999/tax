# TaxDesk RELAY HANDOFF (`contrib/RELAY/HANDOFF_LATEST.md`)

- **Master Spec:** `contrib/RELAY/MASTER_PROMPT.md` | **Queue:** `contrib/RELAY/STATE.md`
- **Hard Rules (`H1–H20`):** `taxdesk/` seal `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` untouched. Practicing CA approvals remain honestly **`0/30` golden & `0/12` ITR**; all `8` `claims.*` flags remain `false`; benchmarks **`NOT_REPRESENTATIVE`**; `ALLOWED_WARNING_CODES = frozenset()`. Core (`rulepacks/`, `integration/engine/`, `integration/assurance/`) stays stdlib + `Decimal`. Synthetic data only.

## 1. How to Run
- All suites: `python3 -I -B integration/run_all_tests.py`
- Red-team (84 attacks): `python3 -I -B app/redteam/run_redteam.py`
- DB parity/migrations: `python3 -I -B app/db/test_migrations_and_parity.py` & `app/db/check_mutations.py`
- Release gate check: `python3 -I -B qa/release_gates.py` (honest `GATE_CLOSED` / `DRAFT ONLY`)
- Repo scan: `python3 -I -B integration/scan_repo.py <dirs>`

## 2. Progress (`78/88` `DONE_UNVERIFIED`, `2` `BLOCKED`, `8` `PENDING`)
- **ALL `13/13` [P0] + ALL `26/26` [P1] + ALL `16/16` Lane B rule packs (`pack_intake 7/7`) DONE_UNVERIFIED.**
- **Latest Closure Wave (branch `relay/integrate-r12`):**
  - `A14` (`qa/golden_candidates/`, 25 synthetic candidates across 22 families, `0/30` & `0/12` untouched)
  - `B08` (`contrib/R11/GAP_SWEEP.md`, 7 core packs) & `F05` (`contrib/R11/REVIEW_F05.md`: located `SURCHARGE_FY2526` `L_SPECIAL_FLAT_RATES["DIVIDEND"]="0.30"`)
  - `C01` (`app/redteam/`, 84 attacks: **82 PASS, 2 uniform RBAC 403 notes `RT-25`/`RT-26`**)
  - `C07` (`app/db/`, `0001_initial_sqlite.sql` byte-exact, transactional migrations, MySQL 8 parity diff: 18 vs 16 tables, **6/6 mut**)
  - `C03` (`services/notifications/`, fake sink, EN/HI anti-phishing, single-use backup codes), `C04` (`app/security/key_provider.py`, 0600 keyring, KMS hook), `C05`/`C11` (`ops/` anchor/restore/deploy/rollback, real `systemd-analyze verify` PASS, **5/5 mut**), `C09` (`docs/security/RECONCILIATION_C09.md`), `C10` (`docs/privacy/DPDP_OPERATIONS_C10.md`), `C12` (`services/billing/`), `C14` (`ops/loadtest/evaluate_triggers.py`), `C15` (`integration/platform/chaos/test_chaos.py`), `C16` (`team/ADR-015_stage-b-options.md`)
  - `D05` (`web/tools/check_budgets.py`: `129161/250000` B), `D06` (`web/site/` honest draft), `D16` (`docs/release/PLAY_PATH.md`)
  - `E01` (`qa/namespaces.json` schema 2), `E02` (`qa/check_ci_workflow.py`), `E03` (`qa/coverage_map.py`, 34 packs), `E05` (`VERSION`, `CHANGELOG.md`, `qa/release_gates.py`)
  - `S01` (`services/docextract/`, wraps `doc_parser.py`, **5/5 mut**), `S02` (`services/assist/`, default-off LLM + redaction + injection block, **4/4 mut**)
- **Honest `BLOCKED` (`2`):** `A17` (needs `H-2` official CBDT schemas), `E06` (`dev-09/work` absent on GitHub API).
- **Remaining `PENDING` (`8`):** `C02` (`RT-25/26` uniform `403` vs `404` & quotas), `C06` (ClamAV/upload route wiring), `C08` (structured log PII grep), `C13` (expanded role matrix), `D01`–`D04` (`web/` legacy UI parity).

## 3. External Launch Blockers & Founder Decisions
- `H-1` practicing CA sign-offs (`0/30` golden & `0/12` ITR), `H-2` official CBDT schemas/ERI, `H-3` human pentest, `H-4` DPDP/Terms legal counsel (`SL1-12` Grievance Officer), `H-5` OCI/MySQL 8.4/KMS/TLS/SMTP/payments/GSTN/TRACES, `H-6` target-VM load test, `H-7` Hindi translator, `H-15` brand choice (`LowTax` / `ShuddhKar` / `ReduceTaxPe` — high trademark risk on `-Pe` vs active `reducetax.in`).
- **DO NOT merge to `main`** without explicit founder confirmation.
