# Royalty statements platform

Flask app over the royalty statements schema. It runs against Oracle or
PostgreSQL; the backend is chosen at runtime with `DB_BACKEND` and shown as a
badge in the header.

```
docker compose up -d                                   # Oracle 1521/FREEPDB1, PostgreSQL 5432
(cd app && DB_BACKEND=oracle   PORT=8080 ../.venv/bin/python app.py)
(cd app && DB_BACKEND=postgres PORT=8081 ../.venv/bin/python app.py)
```

## PostgreSQL migration

Each step is re-runnable, in this order:

```
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/01_schema.sql
docker exec -i royalties-postgres psql -U royalties -d royalties -q -f - < db/postgres/02_functions.sql
.venv/bin/python tools/migrate_data.py
```

`tools/reset_demo.sh` empties PostgreSQL again (Oracle is never modified).

## Parity checks

```
.venv/bin/python tools/check_parity.py         # row counts, acceptance values, lines, write path
.venv/bin/python tools/check_render_parity.py  # both apps' rendered pages, badge excluded
```
