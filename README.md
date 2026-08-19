# Royalty Statements — Oracle to PostgreSQL demo

A small royalty-accounting application that runs on Oracle, used to demonstrate an
Oracle → PostgreSQL migration end to end. The application screen shows which database
it is reading from, so the migration is visible without reading any SQL.

## What's here

```
db/oracle/       schema, PL/SQL package (ROYALTY_ENGINE), seed data
db/postgres/     migrated schema and PL/pgSQL functions
app/             Flask UI; one repository class per backend
tools/           data migration and a parity check
```

The domain: artists, works, recordings, rights splits, streaming usage, royalty
statements, statement lines and payments. `ROYALTY_ENGINE.GENERATE_STATEMENT`
aggregates a period's streams, applies each artist's rights split and the label
commission, and writes the statement.

## Running it

```bash
docker compose up -d          # Oracle 23ai (seeds itself) + PostgreSQL 16
python3 -m venv .venv && .venv/bin/pip install -r app/requirements.txt
cd app && ../.venv/bin/python app.py         # http://localhost:8080, reads Oracle
```

Oracle takes about a minute on first start; the seed scripts run automatically.

## Migrating

```bash
docker exec -i royalties-postgres psql -U royalties -d royalties -f - < db/postgres/01_schema.sql
docker exec -i royalties-postgres psql -U royalties -d royalties -f - < db/postgres/02_functions.sql
.venv/bin/python tools/migrate_data.py       # copies Oracle data into PostgreSQL
.venv/bin/python tools/check_parity.py       # both databases must answer identically
DB_BACKEND=postgres .venv/bin/python app/app.py
```

The header badge now reads **PostgreSQL 16** and every figure on the screen is unchanged.

## Notes on the conversion

- The `ROYALTY_ENGINE` package becomes a schema of the same name; the package constant
  becomes an immutable function.
- `MERGE` becomes `INSERT ... ON CONFLICT`; the `BULK COLLECT` + `FORALL` pair becomes a
  single set-based `INSERT ... SELECT`.
- `NVL` → `COALESCE`, `SYSTIMESTAMP` → `clock_timestamp()`, `TO_CHAR` formats carry over.
- Money stays in `numeric`. `stream_count` is an integer type in both, so the per-1000
  division is cast explicitly — integer division here would silently truncate every line
  on the statement.
