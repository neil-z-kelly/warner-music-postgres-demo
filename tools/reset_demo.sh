#!/usr/bin/env bash
# Reset the demo to its pre-migration state: Oracle seeded, PostgreSQL empty.
# Re-apply db/postgres/*.sql and run tools/migrate_data.py to migrate again.
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose up -d

echo "waiting for postgres..."
until docker exec royalties-postgres pg_isready -U royalties -q; do sleep 2; done

docker exec -i royalties-postgres psql -U royalties -d royalties -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP VIEW IF EXISTS artist_period_summary;
DROP TABLE IF EXISTS payments, statement_lines, royalty_statements, streaming_usage,
                     platforms, rights_splits, recordings, works, artists;
SQL

echo "postgres reset (empty); oracle left untouched"
