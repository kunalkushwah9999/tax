# Rollback Runbook (`ops/ROLLBACK.md`)

**Status: UNTESTED_ON_TARGET.**

1. Stop `taxdesk-api.service`: `systemctl stop taxdesk-api`.
2. Switch `/opt/taxdesk` symlink or git checkout back to previous pinned commit SHA (verify sealed `taxdesk/` SHA `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8` and pack `MANIFEST.sha256` files with `--check`).
3. If schema migration ran, restore verified snapshot via `ops/backup_restore_drill.sh`.
4. Start `taxdesk-api.service` and confirm `/ready` returns `200` on loopback `127.0.0.1:8790` before reopening Nginx upstream.
