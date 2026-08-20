#!/usr/bin/env bash
# Reset both databases to the pre-migration state: Oracle seeded from
# db/oracle/*.sql by the container entrypoint, PostgreSQL empty. Re-run the
# migration afterwards with:
#
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   .venv/bin/python tools/migrate_data.py
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose down -v
docker compose up -d

echo "waiting for containers to become healthy (Oracle can take ~60s from cold)..."
for _ in $(seq 1 120); do
  ora=$(docker inspect -f '{{.State.Health.Status}}' royalties-oracle 2>/dev/null || echo starting)
  pg=$(docker inspect -f '{{.State.Health.Status}}' royalties-postgres 2>/dev/null || echo starting)
  [ "$ora" = healthy ] && [ "$pg" = healthy ] && break
  sleep 5
done

echo "oracle rows:"
docker exec -i royalties-oracle sqlplus -s royalties/royalties@//localhost:1521/FREEPDB1 <<'SQL'
SET HEADING OFF FEEDBACK OFF
SELECT 'royalty_statements: ' || COUNT(*) FROM royalty_statements;
EXIT
SQL
echo "postgres tables:"
docker exec royalties-postgres psql -U royalties -d royalties -c '\dt'
