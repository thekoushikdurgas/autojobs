#!/usr/bin/env bash
set -euo pipefail

# Daily PostgreSQL backup script for AutoJobs v1 (add to Ubuntu host crontab).
# Example crontab: 0 2 * * * /srv/autojobs/app/scripts/backup_db.sh

BACKUP_DIR="${BACKUP_DIR:-/var/backups/autojobs}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
CONTAINER_NAME="${CONTAINER_NAME:-autojobs_db}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-autojobs}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$BACKUP_DIR/autojobs_${STAMP}.sql.gz"

docker exec "$CONTAINER_NAME" pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$OUT_FILE"
find "$BACKUP_DIR" -name "autojobs_*.sql.gz" -mtime +"$RETENTION_DAYS" -delete

echo "[Backup] Created $OUT_FILE"
