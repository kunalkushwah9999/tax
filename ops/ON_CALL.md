# On-Call Incident Playbook (`ops/ON_CALL.md`, WP C11)

> Status: `UNTESTED_ON_TARGET` — DRAFT. Never paste real taxpayer PAN, email, or tokens into chat or tickets.

| Alert / Symptom | Immediate Check | Mitigation | Escalation |
|---|---|---|---|
| Site down / `/health` fails | `systemctl status taxdesk-api nginx` | Restart `taxdesk-api`; inspect redacted journal logs (`journalctl -u taxdesk-api -n 100`) | Founder (`H-5`) |
| `/ready` fails / DB locked (`SQLITE_BUSY`) | Check disk space (`df -h`), active writers, WAL size | Run `python3 -I -B integration/platform/backup.py checkpoint --db ...`; evaluate ADR-014 Stage B triggers | Stage B ADR-015 (`C16`) |
| Disk full (`> 85%`) | `du -sh /var/lib/taxdesk /var/backups/taxdesk /var/log/taxdesk` | Rotate logs (`logrotate_taxdesk.conf`), prune old verified snapshots after confirming off-box copy | Founder (`H-11`) |
| TLS certificate expiring (`< 14 days`) | `openssl x509 -enddate -noout -in /etc/letsencrypt/live/.../fullchain.pem` | Renew cert + `nginx -t && systemctl reload nginx` | Founder (`H-5`) |
| Audit chain verify FAIL | `python3 -I -B ops/audit_anchor_push.py --db ... --out ./check.jsonl` | **Freeze writes immediately**; compare with off-box `audit_anchors.jsonl`; start breach playbook (`docs/privacy/BREACH_RESPONSE.md`) | Security / Legal (`H-3`, `H-4`) |
| Rollback required | Check `/opt/taxdesk/releases/` | Re-point `/opt/taxdesk/current` to prior verified slot per `ops/ROLLBACK.md` | Founder |
