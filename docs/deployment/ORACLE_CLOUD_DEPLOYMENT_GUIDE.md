# Oracle Cloud Infrastructure (OCI) Deployment Guide — TaxDesk / AutoCA

> **Deployment Status:** **PREPARED ONLY — NOT DEPLOYED.** Zero cloud resources were created, no OCI account was modified, and no credentials are stored in this repository. All secrets use placeholders.  
> **Public Release Gate:** Keep `LAUNCH_ENABLED=false` and `LIVE_FILING_ENABLED=false` until ALL external blockers (`0/30` golden & `0/12` ITR CA sign-offs, official CBDT schemas/ERI, legal/DPDP counsel sign-off, Grievance Officer email, KMS keys, real Oracle MySQL `8.4` testing) pass.

## 1. Architecture Fit (Preserving Actual Runtime — Zero Spring Boot Rewrite)

- **AutoCA Service (`autoca/`):** Single lean container running compiled C++20 `__int128` paise engine (`tax_engine`) + Python `3.12+` stdlib HTTP server (`127.0.0.1:8795`).
- **Reverse Proxy:** Hardened **Nginx** on the OCI VM terminating TLS `1.2`/`1.3`, redirecting `:80 -> :443`, enforcing `Strict-Transport-Security`, `X-Frame-Options: DENY`, `Permissions-Policy`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `CORP: same-origin`, `client_max_body_size 2m`, and rate limits (`20r/s` API, `5r/m` auth). `/ready` and `/metrics` are restricted to `127.0.0.1`.
- **Database Evolution:**
  - Pilot / Low-load single VM: persistent **OCI Block Volume** mounted at `/data` running SQLite WAL (`autoca/deploy/backup.sh` + `restore.sh`).
  - Public multi-instance scaling: **OCI MySQL HeatWave** (Oracle MySQL `8.4`-compatible managed DB inside a private VCN subnet — **paid service beyond free tier**, run the full `integration/platform/` concurrency suite before cutover!).
- **Secrets & KMS:** Migrate `LocalEnvKekProvider` (`AUTOCA_KEK_HEX`) to **OCI Vault** master encryption keys + Instance Principals IAM (no static secrets on disk).

## 2. Sizing & Cost Transparency

- **Pilot / Staging:** 1× OCI `VM.Standard.A1.Flex` (Ampere ARM64, e.g., 2 OCPUs / 12 GB RAM or 4 OCPUs / 24 GB RAM — check current **OCI Always Free** eligibility in your home region; **do not assume all shapes/regions/storage/egress remain free**).
- **Production Recommended:** Separate compute VM + private OCI MySQL HeatWave DB + OCI Vault + Object Storage encrypted daily backups + OCI Monitoring/Alarms (**paid monthly spend — verify live OCI pricing calculator before provisioning**).
- **VCN Security Lists:**
  - Ingress: TCP `80` (ACME/HTTPS redirect) and `443` (public HTTPS) **only**. Keep `8795` bound to `127.0.0.1` and `3306` private-subnet-only! Restrict SSH (`22`) to admin IP / Bastion service.

## 3. Artifacts Provided & Local Validation Results

| Artifact | Purpose | Local Verification |
| --- | --- | --- |
| `autoca/deploy/Dockerfile` | Multi-stage non-root image (`gcc:14` -> `python:3.12-slim`) | Inspected; **docker build `NOT_RUN`** (`docker`/`podman` absent on host) |
| `.dockerignore` | Blocks `.git`, `*.db`, `*.pem`, `*.key`, `autoca/data`, `taxdesk` from image | Created & reviewed |
| `autoca/deploy/docker-compose.yml` | Hardened `read_only: true`, `no-new-privileges`, `tmpfs /tmp`, `/data` volume | Inspected |
| `autoca/deploy/.env.example` | Placeholder-only env config (zero secrets) | Created & `scan_repo.py` clean |
| `autoca/deploy/nginx.conf.example` | `:80 -> :443`, TLS 1.2/1.3, HSTS, `XFO`, `Permissions-Policy`, rate limits | **REAL `nginx -t` PASSED** (`syntax is ok` / `test is successful` with disposable self-signed cert) |
| `autoca/deploy/backup.sh` | Online `sqlite3 .backup` + `PRAGMA integrity_check` + `sha256sum` | **Executed:** `BACKUP_OK` (`integrity=ok`) |
| `autoca/deploy/restore.sh` | Checksum verify + integrity check + atomic replace (`--force` guard) | **Executed:** `RESTORE_OK` + **tamper rejected (`FAILED`)** |
| `autoca/deploy/healthcheck.sh` | Zero-PII `/ready` + `/api/v2/stats` probe | **Executed live on `8795`:** `HEALTH_OK` |
| `autoca/deploy/autoca.service.example` | systemd unit template | Existing template |

## 4. Target VM Deployment Steps (Manual, After User Authorization)

1. Provision OCI VM + VCN + Block Volume `/data` (encrypted at rest) + DNS `A` record.
2. Copy `autoca/deploy/.env.example` -> `/etc/autoca/autoca.env` (`chmod 600`), populate real domain (`AUTOCA_ALLOWED_HOSTS`) and Vault-fetched `AUTOCA_KEK_HEX`.
3. Install real ACME/certbot TLS cert matching `nginx.conf.example`, run `nginx -t`, reload Nginx.
4. Build container (`docker compose -f autoca/deploy/docker-compose.yml build --no-cache`) **on target OCI host** (native ARM64 build if `VM.Standard.A1.Flex`!).
5. Start container, run `autoca/deploy/healthcheck.sh http://127.0.0.1:8795`, verify `GET /api/v2/audit/verify` and HTTPS headers.
6. Schedule daily cron/timer calling `autoca/deploy/backup.sh /data/autoca.db /data/backups` and ship encrypted copies to OCI Object Storage (quarterly restore drill required).

## 5. Rollback Procedure

1. Revert container image to previous digest tag; keep `read_only` and `/data` volume mounted.
2. Never run destructive down-migrations. If DB corruption occurs, stop container and execute `autoca/deploy/restore.sh <last_good_backup.db> /data/autoca.db --force`.
3. Re-run `healthcheck.sh` and confirm `GET /api/v2/audit/verify` returns `ok: true`.
