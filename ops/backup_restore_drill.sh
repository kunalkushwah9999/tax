#!/usr/bin/env sh
# Status: UNTESTED_ON_TARGET
# Verified local/VM backup and restore drill template matching app/db/schema_mysql8.sql.
set -eu

BACKUP_DIR="${BACKUP_DIR:-/var/backups/taxdesk}"
DB_NAME="${DB_NAME:-taxdesk}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/${DB_NAME}_${STAMP}.sql.gz"

echo "DRY/UNTESTED_ON_TARGET: would dump ${DB_NAME} cleanly with --single-transaction -> ${OUT_FILE}"
echo "1. mysqldump --single-transaction --routines --triggers ${DB_NAME} | gzip > ${OUT_FILE}"
echo "2. sha256sum ${OUT_FILE} > ${OUT_FILE}.sha256"
echo "3. Restore verification in scratch schema + execute app/db/verify_schema.sql (expect 0 failure rows)."
