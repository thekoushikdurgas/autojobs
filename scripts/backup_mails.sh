#!/usr/bin/env bash
set -euo pipefail

# Daily synced Gmail & Outreach archive export to AWS S3 (30-day lifecycle retention).
# Example crontab: 15 2 * * * root S3_BUCKET=autojobss AWS_DEFAULT_REGION=us-east-1 /srv/autojobs/scripts/backup_mails.sh >> /var/log/autojobs-backup.log 2>&1

BACKUP_DIR="${BACKUP_DIR:-/var/backups/autojobs/mails}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
S3_BUCKET="${S3_BUCKET:-autojobss}"
S3_PREFIX="${S3_PREFIX:-backups/mails}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-$RETENTION_DAYS}"
CONTAINER_NAME="${CONTAINER_NAME:-autojobs_db}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-autojobs}"
AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"
export AWS_DEFAULT_REGION

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$BACKUP_DIR/autojobs_mails_${STAMP}.jsonl.gz"
TMP_FILE="${OUT_FILE}.tmp"

rm -f "$TMP_FILE"

SQL_EXPORT="$(cat <<'SQL'
DO $$ BEGIN
  IF to_regclass('public.email_messages') IS NULL THEN
    RAISE NOTICE 'Mail tables not migrated yet; skipping mail archive.';
  END IF;
END $$;
WITH exported AS (
  SELECT json_build_object(
    'table', 'email_accounts',
    'row', json_build_object(
      'id', id, 'owner_id', owner_id, 'provider', provider,
      'email_address', email_address, 'display_name', display_name,
      'sync_window_days', sync_window_days, 'daily_send_limit', daily_send_limit,
      'status', status, 'last_sync_at', last_sync_at, 'created_at', created_at
    )
  )::text AS line FROM email_accounts WHERE to_regclass('public.email_accounts') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'email_threads', 'row', row_to_json(t))::text
  FROM email_threads t WHERE to_regclass('public.email_threads') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'email_messages', 'row', row_to_json(m))::text
  FROM email_messages m WHERE to_regclass('public.email_messages') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'email_participants', 'row', row_to_json(p))::text
  FROM email_participants p WHERE to_regclass('public.email_participants') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'email_attachments', 'row', row_to_json(a))::text
  FROM email_attachments a WHERE to_regclass('public.email_attachments') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'email_job_associations', 'row', row_to_json(j))::text
  FROM email_job_associations j WHERE to_regclass('public.email_job_associations') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'contacts', 'row', row_to_json(c))::text
  FROM contacts c WHERE to_regclass('public.contacts') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'contact_emails', 'row', row_to_json(ce))::text
  FROM contact_emails ce WHERE to_regclass('public.contact_emails') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_suppressions', 'row', row_to_json(s))::text
  FROM outreach_suppressions s WHERE to_regclass('public.outreach_suppressions') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_campaigns', 'row', row_to_json(oc))::text
  FROM outreach_campaigns oc WHERE to_regclass('public.outreach_campaigns') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_recipients', 'row', row_to_json(orcp))::text
  FROM outreach_recipients orcp WHERE to_regclass('public.outreach_recipients') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_messages', 'row', row_to_json(om))::text
  FROM outreach_messages om WHERE to_regclass('public.outreach_messages') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_followups', 'row', row_to_json(ofup))::text
  FROM outreach_followups ofup WHERE to_regclass('public.outreach_followups') IS NOT NULL
  UNION ALL
  SELECT json_build_object('table', 'outreach_outcomes', 'row', row_to_json(oo))::text
  FROM outreach_outcomes oo WHERE to_regclass('public.outreach_outcomes') IS NOT NULL
)
SELECT line FROM exported;
SQL
)"

if docker exec "$CONTAINER_NAME" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT to_regclass('public.email_messages') IS NOT NULL;" | grep -qx 't'; then
  docker exec -i "$CONTAINER_NAME" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1 <<<"$SQL_EXPORT" | gzip > "$TMP_FILE"
  mv "$TMP_FILE" "$OUT_FILE"

  if [ -n "$S3_BUCKET" ] && command -v aws >/dev/null 2>&1; then
    aws s3 cp "$OUT_FILE" "s3://${S3_BUCKET}/${S3_PREFIX}/$(basename "$OUT_FILE")" --only-show-errors
    echo "[MailBackup] Uploaded $OUT_FILE to s3://${S3_BUCKET}/${S3_PREFIX}/"
    LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS_WITH_S3:-3}"
  fi
else
  echo "[MailBackup] Mail tables not yet created in $POSTGRES_DB; skipping backup."
fi

find "$BACKUP_DIR" -name "autojobs_mails_*.jsonl.gz" -mtime +"$LOCAL_RETENTION_DAYS" -delete
echo "[MailBackup] Completed at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
