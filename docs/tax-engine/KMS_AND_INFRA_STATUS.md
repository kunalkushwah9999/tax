# Cloud KMS & Production Infrastructure Status (Blocker 4)

**Status:** `PARTIAL` (local envelope encryption, key-separation AAD checks, SQLite backup/verify drill, and hardened Nginx templates verified; **cloud KMS, live TLS termination, managed DB backups/PITR, and production-hardware benchmarks remain `BLOCKED`**).
**`cloud_kms_configured`:** `false`
**`benchmarks`:** `NOT_REPRESENTATIVE` (localhost sandbox only).

## 1. Verified Local Security & Recovery Controls

- **Envelope Encryption (`autoca/backend/kms_envelope.py`):**
  - `LocalEnvKekProvider` performs versioned 256-bit HMAC-SHA256 Encrypt-then-MAC (`KMS1:<ver>:<b64>`) wrapping with tenant-bound AAD (`tenant:{tenant_id}:v{ver}`).
  - Cross-tenant unwrap fails closed (`KmsError`). Key ring rotation keeps older KEK versions readable while new wraps use active version.
  - Strict ASCII version digits and `validate=True` base64 decoding enforced.
  - `AwsKmsAdapterStub` honestly reports `cloud_kms_configured: false` and `status: "NOT_CONFIGURED"` and refuses to wrap/unwrap without real cloud credentials.
- **Sealed `taxdesk/` Local Vault Encryption (read-only audit):**
  - Uses standard JDK `AES-256-GCM` with fresh 12-byte nonces and purpose-derived HMAC lookup keys (`taxdesk/mysql_persistence_v1_1.md`); external key file stays outside SQL.
- **Local Backup & Integrity Drill (`integration/platform/backup.py`):**
  - Verified `backup` + `verify --expected-sha256` against synthetic SQLite store (`integrity_check: ok`, `fk_errors: 0`, audit chain verified).
- **Reverse-Proxy Hardening (`ops/nginx_taxdesk.conf.template`, `autoca/deploy/nginx.conf.example`):**
  - Tightened `autoca/deploy/nginx.conf.example` with `server_tokens off`, `ssl_prefer_server_ciphers on`, `Cross-Origin-Resource-Policy: same-origin`, and loopback-only `/ready` (matching `ops/nginx_taxdesk.conf.template`).
  - All templates remain `UNTESTED_ON_TARGET` (never executed against live Nginx or public TLS certs).

## 2. Concrete External Prerequisites Before Production

1. **Cloud KMS (AWS KMS or GCP Cloud KMS):** Provision regional India KMS CMK (`ap-south-1` / `asia-south1`), least-privilege IAM role (`kms:Encrypt`, `kms:Decrypt`, `kms:GenerateDataKey` only), automatic annual rotation, CloudTrail/Audit Log alerting, and replace `AwsKmsAdapterStub` with real SDK client + integration tests.
2. **TLS & Reverse Proxy:** Real domain, ACME/managed TLS 1.2/1.3 certificates, `nginx -t` validation on target host, confirm `/ready` and `/metrics` are blocked externally, and verify HSTS/CSP/cookie `Secure` flags through real HTTPS.
3. **Managed Database, Backup & DR:** Managed MySQL `8.4` (or Postgres `15+` with RLS for `autoca/`) with encrypted storage, automated daily snapshots + PITR binlog/WAL archiving, off-region immutable audit-head anchor (`ops/audit_anchor_push.sh`), and a timed restore drill meeting documented RPO/RTO.
4. **Cryptography Note:** `autoca` currently uses stdlib HMAC-SHA256 CTR + HMAC EtM (`ETM1`/`KMS1`). Consider migrating payload cipher to vetted `cryptography` AES-256-GCM / FIPS-validated library if compliance audits mandate standard AEAD primitives (requires user approval before adding non-stdlib dependency).
5. **Production-Hardware Benchmarks:** Run `ops/loadtest/` on target VM sizing (dedicated CPU/RAM/SSD, realistic dataset & concurrency) before making any latency, throughput, or capacity claim. Note: `autoca/deploy/Dockerfile` binds `127.0.0.1:8795` safely by default; container networking behind a reverse proxy requires deliberate proxy configuration.

## 3. Zero Cloud Spend Policy

No AWS/GCP/OCI account, KMS key, domain, TLS certificate, or paid VM was provisioned or billed.
