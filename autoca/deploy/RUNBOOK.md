# ReduceTaxPe Production Deployment Runbook (Oracle Cloud OCI / Linux VM)

Status: **UNTESTED_ON_TARGET_VM** — keep `LAUNCH_ENABLED=false` & `LIVE_*_ENABLED=false` until real credentials, CA sign-off (`H-1`), Legal/DPDP (`H-4`), Pentest (`H-3`), Brand IP clearance (`H-15`), and vendor approvals (`H-2`, `CMP-23`) are complete.

## 1. One-Time VM Setup
- Install Docker + Compose plugin, Nginx + Certbot (TLS), `sqlite3`, Python `3.10+`, optional `tesseract-ocr` + `poppler-utils` (`CMP-22`).
- Configure Nginx using `autoca/deploy/nginx.conf.example` (TLS terminates at Nginx; backend stays loopback `127.0.0.1:8795`).

## 2. Fill Real Credentials (Zero Manual YAML Edits Needed)
```bash
sudo mkdir -p /etc/autoca
sudo cp autoca/deploy/.env.example /etc/autoca/autoca.env
sudo chmod 600 /etc/autoca/autoca.env
# Generate 256-bit envelope key if not using external Cloud KMS yet:
python3 -c "import secrets; print(secrets.token_hex(32))"
# Edit /etc/autoca/autoca.env with real AUTOCA_ALLOWED_HOSTS, AUTOCA_KEK_HEX, and vendor keys as approved.
# NEVER commit /etc/autoca/autoca.env to Git!
```

## 3. Preflight Check (Zero Secrets Printed)
```bash
python3 -I -B autoca/make_manifest.py --check
python3 -I -B autoca/deploy/external_launch_readiness.py /etc/autoca/autoca.env
```

## 4. One-Command Build, Boot & Post-Deploy Smoke Test
```bash
./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env
# Uses docker-compose.yml + docker-compose.prod.yml (env_file wired via AUTOCA_ENV_FILE)
# Automatically validates chmod 0600, no symlink, env schema, PWA icons, /ready & post_deploy_smoke.py!

# After enabling Nginx HTTPS, run smoke check against public TLS domain (also verifies HSTS):
python3 -I -B autoca/deploy/post_deploy_smoke.py https://your-approved-domain.example
```

## 5. Daily Online Backup, Tamper-Proof Restore & Rollback
```bash
# Online WAL backup + SHA-256 + integrity check (verify volume name via `docker volume ls --filter name=autoca_data` if COMPOSE_PROJECT_NAME is customized)
./autoca/deploy/backup.sh /var/lib/docker/volumes/deploy_autoca_data/_data/autoca.db /var/backups/reducetaxpe

# Verified restore (refuses symlinks & existing target unless --force; enforces 0600)
./autoca/deploy/restore.sh /var/backups/reducetaxpe/autoca_YYYYMMDDTHHMMSSZ.db /path/to/target.db --force
```
- Graceful shutdown: container honors `STOPSIGNAL SIGTERM` (drains HTTP, checkpoints SQLite WAL, closes C++20 workers, exits `0`).
- Metrics & readiness (`GET /ready`, `GET /metrics`) remain loopback-only in `nginx.conf.example`.

## 6. Razorpay Payment Activation (After KYC Approval — CMP-23)
1. Fill `PG_PROVIDER=razorpay`, `PG_KEY_ID`, `PG_KEY_SECRET`, `PG_WEBHOOK_SECRET`, and flip `LIVE_PAYMENTS_ENABLED=true` in `/etc/autoca/autoca.env`.
2. In Razorpay Dashboard → Webhooks, register `https://<your-domain>/api/v2/saas/webhook` with the exact `PG_WEBHOOK_SECRET` and events: `payment.captured`, `payment.failed`, `refund.processed`.
3. Endpoints wired fail-closed (zero card data stored, server-computed plan pricing, HMAC-SHA256 verification, durable SQLite replay protection): `GET/POST /api/v2/saas/orders`, `POST /api/v2/saas/verify-payment`, `POST /api/v2/saas/webhook`.
4. **Conditional Checkout CSP:** Backend keeps `script-src 'self'` strictly locked when payments are OFF. Only when `LIVE_PAYMENTS_ENABLED=true`, `PG_PROVIDER=razorpay`, valid `PG_KEY_ID` (`rzp_test_*` or `rzp_live_*`), `PG_KEY_SECRET`, and `PG_WEBHOOK_SECRET` are set does it emit the Razorpay Checkout CSP (`https://checkout.razorpay.com`, `https://api.razorpay.com`, `https://lumberjack.razorpay.com`) in both HTTP headers and `index.html` `<meta>`. Do not override CSP globally in nginx.

## 7. Physical / External Launch Packets (Complete Before Flipping Live Flags)
- `docs/launch_packets/CA_REVIEW_HANDOFF.md` (`H-1`: 30 golden + 12 ITR + COP/UDIN)
- `docs/launch_packets/LEGAL_DPDP_COUNSEL_BRIEF.md` (`H-4` / `H-7` / `H-15`)
- `docs/launch_packets/PENTEST_SCOPE_BRIEF.md` (`H-3`: independent human pentest on staging)
- `docs/launch_packets/GOVT_VENDOR_ONBOARDING_CHECKLIST.md` (`H-2` / `CMP-22` / `CMP-23`)
- Target-VM load test (`H-6`): run `ops/loadtest/load_runner.py` directly on OCI VM (`NOT_REPRESENTATIVE` labels remain until measured there).
