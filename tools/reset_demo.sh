#!/usr/bin/env bash
# Reset both databases to the pre-migration state: Oracle freshly seeded from
# db/oracle/*.sql, PostgreSQL empty. Re-run the migration afterwards with:
#
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   .venv/bin/python tools/migrate_data.py
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose down -v
docker compose up -d

echo "waiting for Oracle to finish its init scripts (can take ~60s from cold)..."
for _ in $(seq 1 60); do
  status=$(docker inspect -f '{{.State.Health.Status}}' royalties-oracle 2>/dev/null || echo starting)
  if [ "$status" = "healthy" ]; then
    break
  fi
  sleep 5
done

docker inspect -f 'oracle: {{.State.Health.Status}}' royalties-oracle
docker inspect -f 'postgres: {{.State.Health.Status}}' royalties-postgres
