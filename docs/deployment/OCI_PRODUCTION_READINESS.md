# Oracle Cloud (OCI) Production Readiness (`docs/deployment/OCI_PRODUCTION_READINESS.md`)

**Status:** `PARTIALLY_COMPLETE` (local scripts, Nginx validation, and OCI Vault KMS interface blueprint complete; live cloud resources, TLS cert, and KMS credentials `BLOCKED_EXTERNAL`).

## 1. Pluggable OCI Vault / KMS Adapter
- Added `OciVaultKmsAdapterStub` in `autoca/backend/kms_envelope.py` alongside `LocalEnvKekProvider` and `AwsKmsAdapterStub`.
- Accepts `AUTOCA_OCI_KMS_KEY_OCID` and `AUTOCA_OCI_KMS_CRYPTO_ENDPOINT`; fails closed (`KmsError`) on `wrap_dek`/`unwrap_dek` when unconfigured.
- Explicitly keeps **`cloud_kms_configured: false`** until real OCI Instance Principal / `oci` SDK integration is tested.

## 2. Verified Local Deployment Artifacts (`autoca/deploy/`)
- `backup.sh`, `restore.sh`, `healthcheck.sh` — `bash -n` verified; backup/restore/tamper-reject drill verified (`BACKUP_OK`, `RESTORE_OK`, `TAMPER_REJECTED_OK`); live `healthcheck.sh` `HEALTH_OK`.
- `nginx.conf.example` — `:80 -> :443`, `http2 on;`, HSTS/CSP/`X-Frame-Options`/`Permissions-Policy`, verified via real `/usr/sbin/nginx -t`.
- `.env.example` — placeholder-only config; zero secrets committed.
- Full runbook: `docs/deployment/ORACLE_CLOUD_DEPLOYMENT_GUIDE.md`.

## 3. External Prerequisites Before OCI Cutover
1. Real OCI Compute VM (Ampere A1 / E4 Flex), VCN Security List (`:80/:443` only, `:8795` bound `127.0.0.1`), and reserved public IP/DNS.
2. Let's Encrypt / OCI Certificates TLS + HSTS activation.
3. OCI Vault Master Key (HSM/software) + Instance Principal IAM policy + live round-trip test.
4. Managed MySQL HeatWave `8.4` with TLS & automated encrypted backups + restore drill.
5. Production-hardware benchmarks (current benchmarks are `NOT_REPRESENTATIVE`).
