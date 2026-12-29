# ReduceTaxPe — Day-1 Oracle Cloud (OCI) Deploy Commands Cheat Sheet

Copy-pasteable commands verified against `main` (`autoca/deploy/`).
Keep `LAUNCH_ENABLED=false` & `LIVE_*_ENABLED=false` until practicing CA sign-off (`0/30` golden, `0/12` ITR), legal/DPDP counsel review, independent human VAPT, trademark clearance, and vendor KYC approvals are complete.

> Never commit `/etc/autoca/autoca.env`, API keys, private keys, or real taxpayer data to Git.

---

## 1. One-Time OCI Ubuntu VM Setup
```bash
sudo apt-get update && sudo apt-get install -y \
  git python3 sqlite3 nginx certbot python3-certbot-nginx \
  docker.io docker-compose-v2

# Optional only if you want local scanned-PDF Tesseract OCR:
# sudo apt-get install -y tesseract-ocr poppler-utils

sudo systemctl enable --now docker nginx
sudo usermod -aG docker "$USER"
```
*(Log out and back in once so the `docker` group applies.)*

## 2. Clone Repository on the OCI VM
```bash
sudo mkdir -p /opt/reducetaxpe && sudo chown "$USER:$USER" /opt/reducetaxpe
git clone https://github.com/kunalkushwah9999/tax.git /opt/reducetaxpe
cd /opt/reducetaxpe
```

## 3. Create & Harden `/etc/autoca/autoca.env`
```bash
sudo mkdir -p /etc/autoca
sudo cp autoca/deploy/.env.example /etc/autoca/autoca.env
sudo chmod 600 /etc/autoca/autoca.env

# Generate a strong 256-bit envelope KEK (store a backup in OCI Vault / password manager):
python3 -c "import secrets; print(secrets.token_hex(32))"

# Edit values (replace AUTOCA_ALLOWED_HOSTS, AUTOCA_KEK_HEX, and approved vendor keys):
sudo nano /etc/autoca/autoca.env
```
Recommended production guards inside `/etc/autoca/autoca.env`:
- `AUTOCA_HOST=127.0.0.1` (keep loopback behind Nginx TLS)
- `AUTOCA_ALLOWED_HOSTS=your-domain.com`
- `AUTOCA_TRUST_PROXY_IP=true` (only behind local Nginx setting `X-Real-IP`)
- `AUTOCA_REQUIRE_KEK=true` (enforces fail-closed startup without raw local DEK fallback)
- Keep `LIVE_*_ENABLED=false` until each vendor KYC/license is approved.

## 4. Preflight Check (Prints Zero Secrets)
```bash
cd /opt/reducetaxpe
python3 -I -B autoca/make_manifest.py --check
python3 -I -B autoca/deploy/env_check.py /etc/autoca/autoca.env
python3 -I -B autoca/deploy/external_launch_readiness.py /etc/autoca/autoca.env
```

## 5. Build, Boot & Auto Smoke-Test (One Command)
```bash
cd /opt/reducetaxpe
./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env
```
*(Runs `env_check.py`, `external_launch_readiness.py`, generates PWA icons, executes `docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml up -d --build`, waits for `/ready`, and runs `post_deploy_smoke.py` on `127.0.0.1:8795`.)*

Check container health manually anytime:
```bash
docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml ps
docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml logs --tail=50
./autoca/deploy/healthcheck.sh http://127.0.0.1:8795
```

## 6. Configure Nginx TLS + Public HTTPS Smoke Test
```bash
sudo cp /opt/reducetaxpe/autoca/deploy/nginx.conf.example /etc/nginx/sites-available/reducetaxpe
# Replace BOTH occurrences of tax.example.com with your real domain:
sudo nano /etc/nginx/sites-available/reducetaxpe
sudo ln -sf /etc/nginx/sites-available/reducetaxpe /etc/nginx/sites-enabled/reducetaxpe
sudo nginx -t && sudo systemctl reload nginx

# Issue Let's Encrypt TLS cert:
sudo certbot --nginx -d your-domain.com

# Verify HTTPS + HSTS + security headers (zero PII):
python3 -I -B /opt/reducetaxpe/autoca/deploy/post_deploy_smoke.py https://your-domain.com
```
*(Do not override CSP globally in Nginx — the backend conditionally enables Razorpay Checkout CSP only when `LIVE_PAYMENTS_ENABLED=true` and valid Razorpay keys are configured.)*

## 7. Daily Encrypted-Safe SQLite Backup & Restore
```bash
# Find exact Docker volume path (replace prefix if COMPOSE_PROJECT_NAME differs):
docker volume ls --filter name=autoca_data

# Run online backup + SHA-256 + integrity check:
sudo /opt/reducetaxpe/autoca/deploy/backup.sh \
  /var/lib/docker/volumes/deploy_autoca_data/_data/autoca.db \
  /var/backups/reducetaxpe

# Add daily 02:30 UTC cron (run `sudo crontab -e`):
# 30 2 * * * /opt/reducetaxpe/autoca/deploy/backup.sh /var/lib/docker/volumes/deploy_autoca_data/_data/autoca.db /var/backups/reducetaxpe >> /var/log/autoca-backup.log 2>&1

# Restore from a verified backup (stop container first):
# docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml stop autoca
# sudo /opt/reducetaxpe/autoca/deploy/restore.sh /var/backups/reducetaxpe/autoca_YYYYMMDDTHHMMSSZ.db /var/lib/docker/volumes/deploy_autoca_data/_data/autoca.db --force
# docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml start autoca
```

## 8. Redeploy After Updates (e.g., After Annual Budget PR Merge)
```bash
cd /opt/reducetaxpe
git pull origin main
python3 -I -B autoca/make_manifest.py --check
AUTOCA_ENV_FILE=/etc/autoca/autoca.env \
  docker compose -f autoca/deploy/docker-compose.yml -f autoca/deploy/docker-compose.prod.yml up -d --build
python3 -I -B autoca/deploy/post_deploy_smoke.py https://your-domain.com
```

## 9. Razorpay Live Activation (Only After KYC Approval)
1. Set `PG_PROVIDER=razorpay`, `PG_KEY_ID`, `PG_KEY_SECRET`, `PG_WEBHOOK_SECRET`, and `LIVE_PAYMENTS_ENABLED=true` in `/etc/autoca/autoca.env`.
2. In Razorpay Dashboard -> Webhooks, register `https://your-domain.com/api/v2/saas/webhook` with the exact `PG_WEBHOOK_SECRET` and events: `payment.captured`, `payment.failed`, `refund.processed`.
3. Restart via step 5 (`./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env`).

## 10. Pre-Launch Approval Packets & Target-VM Load Test
- `docs/launch_packets/CA_REVIEW_HANDOFF.md` (`0/30` golden, `0/12` ITR, COP/ICAI UDIN)
- `docs/launch_packets/LEGAL_DPDP_COUNSEL_BRIEF.md` (Terms, Grievance Officer, Privacy, Hindi, Brand IP)
- `docs/launch_packets/PENTEST_SCOPE_BRIEF.md` (independent human VAPT on staging)
- `docs/launch_packets/GOVT_VENDOR_ONBOARDING_CHECKLIST.md` (CBDT ERI, GSTN/GSP, TRACES/FVU, Razorpay, SMTP, KMS)
- `autoca/deploy/RUNBOOK.md` (full operational runbook)
- Run `ops/loadtest/load_runner.py` directly on your OCI VM before public launch.
