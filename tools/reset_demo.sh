#!/usr/bin/env bash
# Return the environment to its pre-migration state: Oracle seeded, PostgreSQL empty.
set -euo pipefail

docker exec -i royalties-postgres psql -U royalties -d royalties -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP VIEW IF EXISTS artist_period_summary CASCADE;
DROP TABLE IF EXISTS payments, statement_lines, royalty_statements, streaming_usage,
                     rights_splits, recordings, works, artists, platforms CASCADE;
SQL

echo "PostgreSQL is empty. Oracle is untouched."
