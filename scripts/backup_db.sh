#!/usr/bin/env bash
set -euo pipefail

# Daily PostgreSQL backup script for AutoJobs v1 (add to Ubuntu host crontab).
# Example crontab: 0 2 * * * /srv/autojobs/app/scripts/backup_db.sh

BACKUP_DIR="${BACKUP_DIR:-/var/backups/autojobs}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
S3_BUCKET="${S3_BUCKET:-autojobss}"
S3_PREFIX="${S3_PREFIX:-backups/db}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-$RETENTION_DAYS}"
CONTAINER_NAME="${CONTAINER_NAME:-autojobs_db}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-autojobs}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$BACKUP_DIR/autojobs_${STAMP}.sql.gz"

docker exec "$CONTAINER_NAME" pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$OUT_FILE"

if [ -n "$S3_BUCKET" ] && command -v aws >/dev/null 2>&1; then
  aws s3 cp "$OUT_FILE" "s3://${S3_BUCKET}/${S3_PREFIX}/$(basename "$OUT_FILE")" --only-show-errors
  echo "[Backup] Uploaded $OUT_FILE to s3://${S3_BUCKET}/${S3_PREFIX}/"
  # Keep fewer local backups when offloaded to S3
  LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS_WITH_S3:-3}"
fi

find "$BACKUP_DIR" -name "autojobs_*.sql.gz" -mtime +"$LOCAL_RETENTION_DAYS" -delete

echo "[Backup] Created $OUT_FILE"
