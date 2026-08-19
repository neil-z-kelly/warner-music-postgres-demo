# Royalty statements

Flask app the finance team reads artist royalty statements on, plus the royalty
engine that calculates gross, fees and net. It runs against Oracle or
PostgreSQL 16; the backend is chosen with the `DB_BACKEND` environment variable
so the cutover can be rolled back by restarting the app.

## Layout

| Path | What it is |
| --- | --- |
| `app/app.py` | Flask routes; picks the repository from `DB_BACKEND` (`oracle` or `postgres`) |
| `app/db_oracle.py`, `app/db_postgres.py` | One repository per backend, same interface |
| `db/oracle/` | Oracle schema, the `ROYALTY_ENGINE` package, and the seed |
| `db/postgres/` | PostgreSQL schema and the PL/pgSQL port of the engine |
| `tools/migrate_data.py` | Copies the Oracle data into PostgreSQL, ids intact |
| `tools/check_parity.py` | Compares the stored numbers on both backends |
| `tools/check_render_parity.py` | Compares the rendered pages on both backends |
| `tools/reset_demo.sh` | Back to the pre-migration state: Oracle seeded, PostgreSQL empty |

## Running locally

Both databases use `royalties/royalties`; Oracle listens on 1521 (`FREEPDB1`)
and PostgreSQL on 5432. Oracle takes about a minute to seed on a cold start.

```bash
docker compose up -d

python -m venv .venv && .venv/bin/pip install -r app/requirements.txt

(cd app && DB_BACKEND=oracle   PORT=8080 ../.venv/bin/python app.py)
(cd app && DB_BACKEND=postgres PORT=8081 ../.venv/bin/python app.py)
```

`docker compose up` seeds Oracle from `db/oracle/`. PostgreSQL starts empty and
is populated by the migration below.

## Migrating to PostgreSQL

```bash
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
.venv/bin/python tools/migrate_data.py
```

The Oracle package becomes a `royalty_engine` schema with the same routines:

```sql
SELECT royalty_engine.line_gross(120000, 3.18, 70);   -- one line's gross
SELECT royalty_engine.generate_statement(1, '2026-06');  -- returns statement_id
CALL   royalty_engine.generate_period('2026-06');        -- every artist in the period
```

`generate_statement` no longer commits internally, as PL/pgSQL functions cannot;
the caller commits, which `app/db_postgres.py` does after regenerating.

## Checking the numbers match

```bash
.venv/bin/python tools/check_parity.py --regenerate  # engine output vs Oracle, to the cent
.venv/bin/python tools/check_render_parity.py        # rendered pages, both apps running
```

`--regenerate` rebuilds every period from usage data with the PL/pgSQL engine
before comparing, so the check covers the port and not just the copied rows.

## Configuration

| Variable | Default | Used by |
| --- | --- | --- |
| `DB_BACKEND` | `oracle` | `oracle` or `postgres` |
| `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN` | `royalties`, `royalties`, `localhost:1521/FREEPDB1` | Oracle backend |
| `POSTGRES_DSN` | built from the variables below | PostgreSQL backend, migration, parity checks |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `localhost`, `5432`, `royalties`, `royalties`, `royalties` | PostgreSQL backend |
| `PORT` | `8080` | Flask |
