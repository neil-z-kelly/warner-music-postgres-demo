# Royalty statements

Flask app over the royalty schema. It runs against either backend, chosen with
`DB_BACKEND` (`oracle` or `postgres`), and shows the active one as a badge in the header.

```bash
docker compose up -d                                   # Oracle 1521/FREEPDB1, PostgreSQL 5432
pip install -r app/requirements.txt

# PostgreSQL: create the schema + royalty engine, then copy the Oracle data across
docker exec -i royalties-postgres psql -U royalties -d royalties -f - < db/postgres/01_schema.sql
docker exec -i royalties-postgres psql -U royalties -d royalties -f - < db/postgres/02_functions.sql
python tools/migrate_data.py

(cd app && DB_BACKEND=oracle   PORT=8080 python app.py)
(cd app && DB_BACKEND=postgres PORT=8081 python app.py)
```

Parity checks:

```bash
python tools/check_parity.py         # values read through the repositories on both backends
python tools/check_render_parity.py  # rendered HTML of every page on both backends
```

`tools/reset_demo.sh` drops the PostgreSQL side to replay the migration from the
pre-migration state.

## Layout

| Path | |
| --- | --- |
| `app/db_oracle.py`, `app/db_postgres.py` | repositories behind one interface |
| `db/oracle/*.sql` | Oracle schema, `royalty_engine` package, seed |
| `db/postgres/01_schema.sql` | ported schema |
| `db/postgres/02_functions.sql` | `royalty_engine` ported to PL/pgSQL (`royalty_engine` schema) |
| `tools/` | migration and parity checks |
