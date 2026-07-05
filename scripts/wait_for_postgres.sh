#!/usr/bin/env bash
# Blocks until Postgres accepts connections. Used by CI and local scripts
# that need the DB ready before running migrations/seeds — Docker Compose's
# `condition: service_healthy` covers the compose case, but standalone
# scripts (e.g. run outside compose) need their own wait.
set -euo pipefail

HOST="${POSTGRES_HOST:-localhost}"
PORT="${POSTGRES_PORT:-5432}"
TIMEOUT="${1:-30}"

echo "Waiting up to ${TIMEOUT}s for Postgres at ${HOST}:${PORT}..."
for _ in $(seq 1 "$TIMEOUT"); do
  if pg_isready -h "$HOST" -p "$PORT" > /dev/null 2>&1; then
    echo "Postgres is ready."
    exit 0
  fi
  sleep 1
done

echo "Timed out waiting for Postgres." >&2
exit 1
