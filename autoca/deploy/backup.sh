#!/usr/bin/env bash
set -euo pipefail
# Safe online SQLite WAL backup + SHA-256 manifest + quick integrity check.
# Usage: backup.sh <db_path> <backup_dir>

DB_PATH="${1:-/data/autoca.db}"
OUT_DIR="${2:-/data/backups}"

if [[ ! -f "$DB_PATH" ]]; then
  echo "ERROR: database file not found: $DB_PATH" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${OUT_DIR}/autoca_${STAMP}.db"
if [[ "$DEST" == *"'"* || "$DEST" == *$'\n'* ]]; then
  echo "ERROR: unsafe characters in backup destination path" >&2
  exit 1
fi

sqlite3 "$DB_PATH" ".backup '${DEST}'"
INTEGRITY="$(sqlite3 "$DEST" "PRAGMA integrity_check;")"
if [[ "$INTEGRITY" != "ok" ]]; then
  echo "ERROR: backup integrity check failed: $INTEGRITY" >&2
  rm -f "$DEST"
  exit 2
fi

sha256sum "$DEST" > "${DEST}.sha256"
chmod 600 "$DEST" "${DEST}.sha256"
echo "BACKUP_OK file=${DEST} integrity=${INTEGRITY}"
