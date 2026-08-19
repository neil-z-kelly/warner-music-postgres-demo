#!/usr/bin/env bash
# Reset to the pre-migration state: Oracle seeded, PostgreSQL empty.
# Re-apply the migration afterwards with:
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   .venv/bin/python tools/migrate_data.py
set -euo pipefail
cd "$(dirname "$0")/.."

docker exec -i royalties-postgres psql -U royalties -d royalties -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP VIEW IF EXISTS artist_period_summary;
DROP TABLE IF EXISTS payments, statement_lines, royalty_statements, streaming_usage,
                     rights_splits, recordings, works, platforms, artists CASCADE;
SQL

echo "PostgreSQL reset to empty; Oracle left untouched."
