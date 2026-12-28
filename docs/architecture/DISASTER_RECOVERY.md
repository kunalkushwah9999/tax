# Disaster Recovery, Backup & Rollback Runbook — ReduceTaxPe

> **Status:** Procedures verified via local SQLite drills (`ops/backup_restore_drill.py`, `ops/check_c05_c11_mutations.py` `5/5` killed). Production RTO/RPO targets below are **`TARGET_NOT_MEASURED_ON_PROD`** until tested on the real OCI VM (`H-5`).

## 1. Objectives (Targets to Measure on OCI)
- **RPO target:** ≤ 24h (daily automated encrypted snapshot; upgrade to ≤ 15 min PITR with managed MySQL 8.4/HeatWave backups).
- **RTO target:** ≤ 60 min (rebuild non-root container from pinned image + restore DB + verify audit chain + `/ready`).

## 2. Existing Tested Tooling
- `autoca/deploy/backup.sh` & `autoca/deploy/restore.sh` — consistent backup & restore scripts.
- `ops/backup_restore_drill.py` — automated foreign-key & audit-chain verification after restore (negative-tested with `fk_errors=1`).
- `ops/audit_anchor_push.py` — off-box audit chain head anchoring (detects tail truncation).
- `ops/ROLLBACK.md` & `ops/deploy.py` — seal-checked deploy + automatic rollback on failed health probe.

## 3. Key Rotation & Crypto-Shredding Strategy
- Envelope encryption (`ETM1` HMAC-SHA256 CTR + Encrypt-then-MAC) wraps per-tenant DEKs inside `tenant_keys`.
- Production KEK MUST move out of local env into OCI Vault / AWS KMS (`H-5`) with versioned rotation (`AUTOCA_KEK_ID=v1 → v2`).
- DPDP erasure marks tenant DEK `SHREDDED` and runs `PRAGMA wal_checkpoint(TRUNCATE)` so backed-up blobs become unrecoverable once rotated off-box copies expire.

## 4. Incident Checklist
1. Detect via `/health`, `/ready`, `/metrics` alerts (zero PII in logs/metrics).
2. Contain by pausing ingress in Nginx or flipping `LAUNCH_ENABLED=false` (keeps DB intact).
3. Restore latest verified backup into a fresh volume; run `verify_all_audit_chains` + `env_check.py`.
4. Document timeline, root cause, affected tenants (count only — never PII), and DPDP breach-notification obligation assessment with counsel (`H-4`).
