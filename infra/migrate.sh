#!/usr/bin/env bash
# Apply every SQL migration in order as the database owner.
# Runs in the "migrate" container before the API starts. Safe to re-run.
set -euo pipefail

echo "migrate: waiting for Postgres at ${PGHOST}"
for i in $(seq 1 60); do
  if pg_isready -h "${PGHOST}" -U "${PGUSER}" -d "${PGDATABASE}" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

for f in /migrations/*.sql; do
  echo "migrate: applying $(basename "$f")"
  psql -h "${PGHOST}" -U "${PGUSER}" -d "${PGDATABASE}" \
    -v ON_ERROR_STOP=1 \
    -v api_password="${API_ROLE_PASSWORD}" \
    -f "$f"
done
echo "migrate: done"
