# External Known-Gap Burn-Down Proposals (`DEV-06`, `DEV-07`, `DEV-09`, Tax/CA)

Author: `DEV-11` (`neon/work`)   Date: 2026-12-16   Status: **PROPOSAL ONLY** (outside `DEV-11` write paths)

| ID / Source | Sev | Owner / Path | Concrete Proposal |
|---|---|---|---|
| `docs/security/GAPS.md` `G01` | M | `DEV-07` / `docs/security/` | Normalize CRLF byte-length assertions in `docs/security/tests/` and add developer-mode skip guard for `[WinError 1314]` symlinks; update `verify_source_claims.py` allowlist cleanly so security baseline passes on Windows. |
| `qa/` `test_verify_delivery.py` | M | `DEV-09` / `qa/` | Replace `taskkill /F /T` test fixture cleanup in `qa/vd_run.py` / `test_verify_delivery.py` with `subprocess.Popen.terminate()` + `wait(timeout=...)` and normalize POSIX vs Windows path assertions (`qa/tests/test_units.py`) so `qa/tests` finishes offline without hanging. |
| `app/` Missing JDK (`Q11-001`) | H | `DEV-06` / Infra CI | Install JDK 21 on CI runner so `53` deferred `app/` Java unit tests and `34` Java mutants execute cleanly alongside Stage A Python+SQLite gates (`ADR-014`). |
| `taxdesk/` & `rulepacks/*/OPEN_QUESTIONS` | H | Independent CA / Founder | Complete independent CA signoff on `30` golden cases (`0/30` approved), `12` ITR reviewer cases (`0/12` approved), and statutory ambiguities (`DEDVIA` `RD-01..RD-05`, `SALPERQ` `OQ-PERQ-*`, `SETOFF` `G-03`). |
| `ASSEMBLER_FY2526/GAPS.md` #2 (Scope) | H | `DEV-02`, `DEV-03`, `DEV-04`, `DEV-05` | Land scan-clean M1/M3 rulepacks (`SURCHARGE`, `COMPLIANCE`, `ITRFORM_SELECT`, `CG`, `PRES`, `TRADER`, `WHATIF`, `OSRC`, `RECONCILE`) on `main` / scan-fixed branches for `U00` / `U1` / `N6` wiring. |
