#!/usr/bin/env sh
set -eu

if [ "${RUN_DB_MIGRATIONS:-0}" = "1" ]; then
    echo "[Entrypoint] Running Alembic migrations..."
    alembic upgrade head
fi

exec "$@"
