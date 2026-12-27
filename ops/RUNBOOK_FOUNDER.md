# Founder Operations Runbook (`ops/RUNBOOK_FOUNDER.md`, WP C11)

> Status: `UNTESTED_ON_TARGET` — DRAFT operational guide. Do NOT deploy for public real-data taxpayers while practicing CA approvals are `0/30` golden & `0/12` ITR and all `8` `claims.*` flags remain `false`.

## 1. Prerequisites on Target VM (Ubuntu Linux, Oracle Cloud Always Free / PayG)
- Check Python version (`>= 3.10` required): `python3 --version`
- Check SQLite WAL support: `python3 -I -B -c "import sqlite3; print(sqlite3.sqlite_version)"`
- Verify Oracle idle-reclaim rule against official Oracle Cloud Always Free docs on deployment day (`NOT_RUN` — check OCI Compute Idle Instance Policy before leaving critical workloads on Always Free).
- Enable unattended security upgrades: `sudo apt-get update && sudo apt-get install -y unattended-upgrades`
- Firewall: allow only TCP `22` (restricted IP / SSH key-only), `80` (ACME/HTTPS redirect), and `443` (TLS). Never expose `8790` or `8795` directly.

## 2. Release Switch (Dry-Run First)
```bash
python3 -I -B ops/deploy.py --target /opt/taxdesk --release-id rYYYYMMDD
python3 -I -B ops/deploy.py --target /opt/taxdesk --release-id rYYYYMMDD --apply
```
`deploy.py` verifies `python >= 3.10`, checks `git rev-parse HEAD:taxdesk == d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`, switches `/opt/taxdesk/current` atomically, and rolls back automatically if smoke checks fail.

## 3. Daily Backup, Restore Drill & Audit Anchor
```bash
python3 -I -B ops/backup_restore_drill.py --db /var/lib/taxdesk/taxdesk.sqlite --backup-dir /var/backups/taxdesk --report /var/backups/taxdesk/drill_latest.json
python3 -I -B ops/audit_anchor_push.py --db /var/lib/taxdesk/taxdesk.sqlite --out /var/backups/taxdesk/audit_anchors.jsonl
```
- **Targets (NOT SLA claims):** RPO target `15 min`, RTO target `30 min` (`NOT_REPRESENTATIVE` until timed on target VM).
- Store encryption keys **separately** from database backups (`H-11`).
- Forward `audit_anchors.jsonl` to an append-only off-box bucket owned by the founder.

## 4. Simple Hinglish Summary
- Pehle hamesha `--dry-run` (default) chalao; `/ready` public internet par block rakho (Nginx config me already `deny all;` hai).
- Real taxpayer data tabhi onboard karo jab CA sign-off, lawyer review (DPDP/Terms), MySQL 8.4/KMS/TLS, aur penetration test (`H-1..H-4`) complete ho jayein.
