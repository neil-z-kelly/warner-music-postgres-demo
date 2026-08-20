#!/usr/bin/env bash
# Reset to the pre-migration state: Oracle seeded and untouched, PostgreSQL empty.
# The migration can then be replayed from scratch:
#
#   ./tools/reset_demo.sh
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   .venv/bin/python tools/migrate_data.py
set -euo pipefail

PG_CONTAINER="${PG_CONTAINER:-royalties-postgres}"

docker exec -i "$PG_CONTAINER" psql -U royalties -d royalties -v ON_ERROR_STOP=1 -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO royalties;
GRANT ALL ON SCHEMA public TO public;
SQL

echo "PostgreSQL reset to empty; Oracle left untouched."
