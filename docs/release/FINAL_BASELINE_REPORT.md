# Final Baseline Report (Phase 28)

**Date:** 2026-12-24 | **Branch:** `feat/blocker-closure-b1-b7` | **Tag:** `phase-28-oci-seo-start` (`e8bef01`)  
**Sealed `taxdesk/` SHA-1:** `d7a3622e...` (unchanged across all phases)

## Verified Baseline Suites (Exact Measured Outputs)

| Suite / Check | Exit Code | Counts | Duration |
| --- | ---: | --- | ---: |
| `taxdesk/manage.py doctor` | `0` | `739` files verified, `integrity_ok: true`, `0/30` golden, `0/12` ITR | — |
| `integration/platform` (incl. `MariaDB 11.8.9` `REPEATABLE-READ` `6/6`) | `0` | `46/46` OK | `15.918s` |
| `integration/tests` | `0` | `25` pass, `2` skipped | `1.579s` |
| `web/tests` + `browser_e2e_slice1.py` | `0` | `2/2` OK, `1/1` E2E | `17.064s` |
| `autoca/tests` (`test_*.py`, **51** routes in AuthZ matrix) | `0` | `102/102` OK | `7.987s` |
| `ops/tests` | `0` | `3/3` OK | `1.186s` |
| `docs/ca_review` | `0` | `28/28` OK | `0.411s` |
| `docs/security/tests/run_all.py` | `0` | `350/350` PASS | `13.8s` |
| `audit_tax_domains_p24.py` | `0` | `1,650/1,650` PASS | `4.89s` |
| `simulate_1950_cases.py` | `0` | `1,950/1,950` PASS (`findings: []`) | `12.283s` |
| `certify_release_p26.py` (WAL, `10/10` HW, RBAC, Chrome `156`, Firefox `153.8.0esr`) | `0` | All PASS | `16s` |
| `browser_qa.py --url http://127.0.0.1:8795` | `0` | `32/32` OK | ~`11s` |
| `nginx -t` on `autoca/deploy/nginx.conf.example` (temp self-signed cert) | `0` | `syntax is ok` / `test is successful` | — |
| `autoca/deploy/{backup.sh,restore.sh}` drill + tamper reject | `0` | `BACKUP_OK`, `RESTORE_OK`, `TAMPER_REJECTED_OK` | — |
| `autoca/deploy/healthcheck.sh http://127.0.0.1:8795` | `0` | `HEALTH_OK` | — |
| `launch_gate_check.py` | `1` | `LAUNCH_BLOCKED` (`15` blockers — expected pre-launch) | — |
