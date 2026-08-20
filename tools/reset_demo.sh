#!/usr/bin/env bash
# Reset to the pre-migration state: Oracle seeded and untouched, PostgreSQL empty.
# Replay the migration afterwards with:
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   .venv/bin/python tools/migrate_data.py
set -euo pipefail

docker exec -i royalties-postgres psql -U royalties -d royalties -q -v ON_ERROR_STOP=1 <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
SQL

echo "PostgreSQL reset; Oracle left untouched."
