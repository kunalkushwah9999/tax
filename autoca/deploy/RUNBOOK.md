# AutoCA v4 Production Operations Runbook (DRAFT)

Status: **UNTESTED_ON_TARGET_VM** — verify on staging VM (e.g. Oracle Always Free A1 or AWS/DO Linux) before public launch.

## 1. Prerequisites
- Linux VM (`x86_64` or `arm64`), Python `3.10+`, `g++` (C++20), `make`, Nginx + TLS certs.
- Optional: Docker + Compose using `autoca/deploy/Dockerfile` and `docker-compose.yml`.

## 2. Integrity Verification
```bash
python3 -I -B autoca/make_manifest.py --check
```

## 3. Daily Online Backup & Restore Drill (Zero Downtime)
```bash
# Create verified online WAL backup + print SHA-256
python3 -I -B autoca/backend/ops_v4.py backup /var/lib/autoca/autoca.db /backups/autoca_$(date +%F).db

# Verify structural integrity, foreign keys & ALL tenant SHA-256 audit hash chains
python3 -I -B autoca/backend/ops_v4.py verify /backups/autoca_$(date +%F).db

# Atomic restore to new target (verifies SHA-256 before moving into place)
python3 -I -B autoca/backend/ops_v4.py restore /backups/autoca_YYYY-MM-DD.db /var/lib/autoca/autoca.db --sha256 <SHA256>
```

## 4. Health & Prometheus Monitoring
- Liveness: `GET http://127.0.0.1:8795/health` (`200 OK`)
- Readiness (pings BOTH `FY2025-26` & `TY2026-27` C++20 daemons): `GET http://127.0.0.1:8795/ready`
- Metrics (allow-listed to `127.0.0.1` in Nginx — zero PII): `GET http://127.0.0.1:8795/metrics`

## 5. Production Upgrade Checklist (Before Charging Users)
1. Migrate SQLite single-node persistence to managed PostgreSQL/MySQL 8 with KMS-wrapped DEKs (envelope encryption).
2. Complete independent practicing CA sign-off across golden & edge cases before flipping any `claims.*` flag from `false`.
3. Register as an ERI (e-Return Intermediary) and bind certified CBDT ITR JSON schemas + Form 16/CAS PDF OCR parsers.
4. Measure load/latency directly on the production VM (`NOT_REPRESENTATIVE` labels stay until measured there).
