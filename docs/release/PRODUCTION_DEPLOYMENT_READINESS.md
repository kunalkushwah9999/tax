# Production Deployment Readiness & Runbook (Phase 26)

**Status:** **`NOT_READY_FOR_PUBLIC_RELEASE` (`LAUNCH_BLOCKED`)**  
**Note:** No production infrastructure was created, modified, or deployed during this audit.

## Readiness Checklist

| Control | Current Repo State | Production Prerequisite | Status |
| --- | --- | --- | --- |
| Development/prod config separation | Env-based allowlists (`AUTOCA_ALLOWED_HOSTS`, `LocalEnvKekProvider`) | Dedicated staging/prod secrets vault + zero default dev passwords | `PARTIAL` |
| HTTP security headers (`8788`/`8790`/`8795`) | `CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Permissions-Policy`, `Referrer-Policy: no-referrer`, `CORP: same-origin`, `Cache-Control: no-store` | Add `Strict-Transport-Security` (HSTS) at TLS reverse proxy | `PASS` (local HTTP) / `BLOCKED` (TLS) |
| Reverse proxy & TLS template | `autoca/deploy/nginx.conf.example` hardened (`server_tokens off`, loopback `/ready`) | Real TLS certificates (ACME/managed LB), HSTS preload evaluation | `BLOCKED` |
| Envelope encryption / KMS | `LocalEnvKekProvider` `v1->v2` verified; `AwsKmsAdapterStub` disabled (`cloud_kms_configured: false`) | Provision real AWS/GCP KMS CMKs, IAM least-privilege policies, automated rotation | `BLOCKED` |
| Managed Database | SQLite WAL verified on `autoca/`; `MariaDB 11.8.9` verified on `integration/platform/` | Provision managed Oracle MySQL `8.4` (multi-AZ, TLS, non-root DML-only app user) and run full suite | `BLOCKED` |
| Backups & Disaster Recovery | `integration/platform/backup.py` backup/verify/tamper drill (`tamper_rc=2`) | Automated daily encrypted snapshots, cross-region copy, quarterly restore drill (`RPO`/`RTO`) | `PARTIAL` |
| CI/CD Pipeline | **No `.github/workflows/` present** | Add automated PR CI running unit, security, `scan_repo.py`, manifest, and headless browser checks | `NOT_IMPLEMENTED` |
| Monitoring, Logging & Alerting | Zero-PII live telemetry (`GET /api/v2/verifier/metrics`, `GET /api/v2/stats`), `X-Request-Id` on `8790` | Central structured log sink, p95/error-rate/5xx alerts, uptime probes, incident paging | `PARTIAL` |
| Legal / DPDP / CA Gates | `launch_gate_check.py` returns `rc=1` (`15` blockers) | Resolve all 15 blockers before switching `LAUNCH_ENABLED` | `BLOCKED` |

## Separated Environment Model (Mandatory)

1. **Internal Engineering** (laptop/CI, `:memory:` or temp SQLite WAL, synthetic data only).
2. **Synthetic Demonstration** (`8788`/`8790`/`8795` loopback, `DRAFT_UNAPPROVED` banners visible).
3. **CA Review** (read-only 30 golden + 12 ITR review packets, zero self-approval, ICAI COP + UDIN intake).
4. **Controlled Beta** (gated behind genuine legal review, named Grievance Officer, real DB/KMS/TLS, synthetic-or-consented pilot users).
5. **Production** (only after ALL Gates A–H pass).

## Rollback Runbook (Draft)

1. Drain load-balancer traffic from candidate release tag; revert to prior immutable container/artifact digest.
2. Never run destructive down-migrations on taxpayer records; keep DB migrations strictly expand-and-contract.
3. Verify `/api/v2/stats`, `/api/v2/verifier/metrics`, and hash-chained audit verification (`GET /api/v2/audit/verify`) post-rollback.
