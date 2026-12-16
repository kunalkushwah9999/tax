# T2 Handoff - Engine Robustness & Crash Recovery (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run

```cmd
python -I -B integration\engine\test_robustness.py -v
python -I -B integration\engine\check_mutations.py
integration\prepush.cmd
```

## 2. Notes

- `EngineWorkerClient` supports `request_timeout_ms` and cleanly respawns killed/crashed workers with zero pipe leaks.
- `EngineWorkerPool.close()` terminates all pooled and active workers on server shutdown (`0` orphans).

## 3. Next Task

- **`T3` — Platform Hardening (`integration/platform/`):** Attack suite + fixes for header/body limits, slow client, duplicate `Content-Length`, cookie security flags (`__Host-` / `HttpOnly` / `Secure` / `SameSite`), CSRF header, session fixation, IDOR across tenants, role escalation, per-IP/account rate limits, clean error bodies (no paths/traces), PII-free logs, and investigation of the open `204` logout `net::ERR_ABORTED` browser note + platform mutants (`>= 20`).
