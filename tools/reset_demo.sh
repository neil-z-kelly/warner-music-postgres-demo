#!/usr/bin/env bash
# Put the demo back to its pre-migration state: Oracle seeded from
# db/oracle/*.sql, PostgreSQL empty. Re-run the migration afterwards with:
#
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
#   docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
#   python tools/migrate_data.py
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "dropping the PostgreSQL objects"
docker exec -i royalties-postgres psql -U royalties -d royalties -q <<'SQL'
DROP SCHEMA IF EXISTS royalty_engine CASCADE;
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
SQL

echo "rebuilding the Oracle schema"
docker exec -i royalties-oracle sqlplus -s royalties/royalties@//localhost:1521/FREEPDB1 <<'SQL'
WHENEVER SQLERROR CONTINUE
BEGIN
  FOR t IN (SELECT table_name FROM user_tables) LOOP
    EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS';
  END LOOP;
  FOR v IN (SELECT view_name FROM user_views) LOOP
    EXECUTE IMMEDIATE 'DROP VIEW ' || v.view_name;
  END LOOP;
  FOR p IN (SELECT object_name FROM user_objects WHERE object_type = 'PACKAGE') LOOP
    EXECUTE IMMEDIATE 'DROP PACKAGE ' || p.object_name;
  END LOOP;
END;
/
EXIT
SQL

for script in 01_schema.sql 02_packages.sql 03_seed.sql; do
  echo "running db/oracle/$script"
  docker exec -i royalties-oracle sqlplus -s /nolog < "$repo_root/db/oracle/$script" > /dev/null
done

echo "reset complete: Oracle seeded, PostgreSQL empty"
