# Security Audit Report — TaxDesk → ReduceTaxPe

> **Date:** 2026-12-29 | **Branch:** `feat/brand-reducetaxpe` (PR #9) | **Seal:** `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`  
> **Scope:** Automated & code-level defensive audit across `autoca/`, `services/`, `integration/`, `app/`, `ops/`, and `web/`. **Does NOT substitute for an independent external human penetration test (`H-3`).**

## Fixed Findings (Verified by Regression Tests)

| ID | Severity | Location | Finding | Fix & Verification |
| --- | --- | --- | --- | --- |
| `SEC-W1-01` | High | `services/gateway_go/main.go` | `POST /api/v3/batch` did not enforce `Content-Type: application/json`. | Added `415` check; verified by `TestBatchValidationAndWorkerCrashRecovery` (`go test -race`). |
| `SEC-W3-01` | High | `services/gateway_go/pool.go` | `ctx.Done()` aborted `w.cmd.Process.Kill()` without synchronization (data race with `killLocked()`/`startLocked()`). | Switched to `atomic.Pointer[os.Process]`; verified by `TestMetricsMalformedJSONAndTimeoutRaceFree` (`go test -race` 4/4 PASS). |
| `SEC-W4-01` | Medium | `services/gateway_go/pool.go` | Unbounded `--workers` CLI flag allowed process exhaustion. | Clamped pool size to `1..64` (`maxPoolSize`); added CR/LF NDJSON injection tests. |
| `SEC-W2-01` | Medium | `services/docextract/service.py` | Leading-whitespace/tab/CR CSV formulas and duplicate JSON keys were not flagged/rejected. | Added `_no_dup_pairs` (`DUPLICATE_JSON_KEY`) and whitespace-stripped formula guard; **6/6 mutants killed**. |
| `SEC-W2-02` | Medium | `services/assist/service.py` | Lowercase PAN and hyphenated Aadhaar missed PII redaction prior to optional LLM hook. | Updated `RE_PAN` (case-insensitive) and `RE_AADHAAR` (`[\s-]?`); **4/4 mutants killed**. |
| `SEC-W2-03` | Medium | `services/billing/billing.py` | Webhook handler lacked strict dict/string/JSON validation and GST-rate bounds. | Added strict `Decimal` `[0,1]` GST rate, numeric SAC, safe JSON/type checks, `ALREADY_PAID` idempotency; **6/6 mutants killed**. |
| `SEC-W2-04` | Low | `services/notifications/mailer.py` | Unbounded `generate_backup_codes(count)` and unguarded non-string `code`. | Added `1..20` bound and non-string guard; **5/5 mutants killed**. |
| `SEC-W3-02` | Medium | `autoca/backend/server.py` | `/api/v2/gst/dukaan-monthly` allowed `Decimal(InvalidOperation)` 500 and negative monetary inputs. | Wrapped conversion + rejected negative `sales_taxable`/`itc_books_total`/`itc_in_2b`; `test_dukaan_gst.py` 2/2 OK. |
| `SEC-W4-02` | Medium | `integration/engine/autoca_orchestrator.py` | `NaN`/`Infinity`, `bool`/`>120` `age_years`, and non-dict `deductions_claimed` could crash or misroute. | Added finite `Decimal`, int `[0,120]`, and dict guards; **8/8 mutants killed**. |
| `SEC-W5-01` | Medium | `autoca/backend/gst_engine.py` | GSTR-9 `fy` accepted arbitrary strings and negative GSTR-3B values could mask Table 9 mismatches. | Added `^(?:FY\|TY)20[1-3][0-9]-[0-9]{2}$` regex & non-negative GSTR-3B checks; `test_p29_complex_fixes.py` OK. |
| `SEC-W5-02` | Low | `autoca/backend/eri_adapter.py` | Unused silent-zero `_d()` helper remained in module. | Removed dead `_d()`. |
| `SEC-W8-01` | Medium | `autoca/backend/planners.py` | `_d()` silently converted malformed strings to `0.00` and let `NaN` pass. | Strict finite `Decimal` + `bool` rejection (`test_p40_optimizer_planners.py`). |
| `SEC-W9-01` | Medium | `autoca/backend/dag_orchestrator.py`, `intelligence.py` | Final 2 silent-zero catches (plus missing `InvalidOperation` import in `dag_orchestrator.py`). | Strict finite `Decimal` + `bool` rejection; `157/157` `autoca/tests` OK. |
| `SEC-W10-01` | Low | `autoca/deploy/docker-compose.yml` | Container lacked `cap_drop: [ALL]`, `pids_limit`, `mem_limit`, and log rotation. | Hardened Compose + added fail-closed `autoca/deploy/env_check.py`. |

## Repo-Wide Static Checks (Clean)
- `0` `shell=True` subprocess calls across `autoca/backend/`, `integration/`, `app/`, `ops/`, `services/`.
- `0` unbounded `zlib.decompress` calls (`doc_parser.py` enforces `4 MiB`/stream & `16 MiB` total caps).
- `0` production `eval`/`exec`/`pickle.loads`/`yaml.load` calls (only in-memory mutant loaders & negative tests).
- `0` unscoped SQL tenant queries in `autoca/backend/store_v3.py`.
- `0` network imports in `eri_adapter.py`, `ca_signoff.py`, `gst_engine.py`, `importers.py`.
- `0` XSS sinks, `0` duplicate HTML IDs, `0` browser-storage PII keys, `HttpOnly` + `SameSite=Strict` cookies verified via Chromium Selenium E2E.
- `sw.js` strictly bypasses `/api/`, `/health`, `/ready`, `/metrics`, and all non-GET requests.

## Open Security Blockers
- **`H-3`:** Independent external human penetration test pending prior to public launch.
- **`H-5`:** Production Cloud KMS envelope keys, domain TLS/HSTS termination, and managed DB/backup encryption pending OCI VM provisioning.
