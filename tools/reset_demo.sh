#!/usr/bin/env bash
set -euo pipefail

docker compose down -v
docker compose up -d

for _ in $(seq 1 60); do
  oracle_health=$(docker inspect -f '{{.State.Health.Status}}' royalties-oracle 2>/dev/null || true)
  postgres_health=$(docker inspect -f '{{.State.Health.Status}}' royalties-postgres 2>/dev/null || true)
  if [[ "$oracle_health" == "healthy" && "$postgres_health" == "healthy" ]]; then
    break
  fi
  sleep 5
done

if [[ "$(docker inspect -f '{{.State.Health.Status}}' royalties-oracle)" != "healthy" ||
      "$(docker inspect -f '{{.State.Health.Status}}' royalties-postgres)" != "healthy" ]]; then
  echo "Database containers did not become healthy" >&2
  exit 1
fi

docker exec -i royalties-postgres psql -U royalties -d royalties -v ON_ERROR_STOP=1 -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
SQL

echo "Demo reset complete: Oracle is seeded and PostgreSQL is empty."
