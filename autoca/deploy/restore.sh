#!/usr/bin/env bash
set -euo pipefail
# Verified SQLite restore from backup + SHA-256 verification.
# Refuses to overwrite an existing live target unless --force is supplied.
# Usage: restore.sh <backup_file> <target_db_path> [--force]

BACKUP_FILE="${1:-}"
TARGET_DB="${2:-}"
FORCE="${3:-}"

if [[ -z "$BACKUP_FILE" || -z "$TARGET_DB" ]]; then
  echo "Usage: restore.sh <backup_file> <target_db_path> [--force]" >&2
  exit 1
fi
if [[ -L "$BACKUP_FILE" || -L "$TARGET_DB" || -L "${BACKUP_FILE}.sha256" ]]; then
  echo "ERROR: symlink backup/manifest/target refused" >&2
  exit 1
fi
if [[ ! -f "$BACKUP_FILE" || ! -f "${BACKUP_FILE}.sha256" ]]; then
  echo "ERROR: backup file or .sha256 manifest missing" >&2
  exit 1
fi
if [[ -e "$TARGET_DB" && "$FORCE" != "--force" ]]; then
  echo "ERROR: target exists ($TARGET_DB); stop service and pass --force explicitly" >&2
  exit 1
fi

umask 077
(cd "$(dirname "$BACKUP_FILE")" && sha256sum -c "$(basename "${BACKUP_FILE}.sha256")")
INTEGRITY="$(sqlite3 "$BACKUP_FILE" "PRAGMA integrity_check;")"
if [[ "$INTEGRITY" != "ok" ]]; then
  echo "ERROR: backup integrity check failed: $INTEGRITY" >&2
  exit 2
fi

mkdir -p "$(dirname "$TARGET_DB")"
TMP_DEST="$(mktemp "${TARGET_DB}.restoring.XXXXXX")"
trap 'rm -f "$TMP_DEST"' EXIT
cp -- "$BACKUP_FILE" "$TMP_DEST"
chmod 600 "$TMP_DEST"
mv -f -- "$TMP_DEST" "$TARGET_DB"
trap - EXIT
rm -f "${TARGET_DB}-wal" "${TARGET_DB}-shm"
echo "RESTORE_OK target=${TARGET_DB} integrity=${INTEGRITY}"
