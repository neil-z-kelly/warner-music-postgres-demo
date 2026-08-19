#!/usr/bin/env python3
"""Copy every row from the Oracle royalties schema into PostgreSQL.

Re-runnable: each table is truncated before it is loaded, primary keys are
carried across unchanged, and the identity sequences are reset afterwards so
subsequent inserts do not collide with the copied keys.

Run db/postgres/01_schema.sql and db/postgres/02_functions.sql first.
"""

import os
import sys

import oracledb
import psycopg

TABLES = [
    ("artists", ["artist_id", "name", "country", "signed_on", "label", "payee_email"]),
    ("works", ["work_id", "title", "iswc", "created_on"]),
    (
        "recordings",
        ["recording_id", "work_id", "artist_id", "isrc", "title", "duration_sec", "released_on"],
    ),
    ("rights_splits", ["split_id", "recording_id", "artist_id", "role", "share_pct"]),
    ("platforms", ["platform_id", "name", "rate_per_1k"]),
    (
        "streaming_usage",
        ["usage_id", "recording_id", "platform_id", "usage_period", "territory", "stream_count"],
    ),
    (
        "royalty_statements",
        [
            "statement_id",
            "artist_id",
            "usage_period",
            "generated_at",
            "gross_amount",
            "fees_amount",
            "net_amount",
            "status",
        ],
    ),
    (
        "statement_lines",
        ["line_id", "statement_id", "recording_id", "platform_id", "streams", "share_pct", "gross_amount"],
    ),
    ("payments", ["payment_id", "statement_id", "paid_on", "amount", "method", "reference"]),
]

# Identity columns whose sequence must be advanced past the copied keys.
IDENTITY_COLUMNS = {
    "artists": "artist_id",
    "works": "work_id",
    "recordings": "recording_id",
    "rights_splits": "split_id",
    "streaming_usage": "usage_id",
    "royalty_statements": "statement_id",
    "statement_lines": "line_id",
    "payments": "payment_id",
}

BATCH = 1000


def oracle_connect():
    return oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )


def postgres_connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        )
    )


def copy_table(ora_cur, pg_cur, table, columns):
    pg_cur.execute(f"TRUNCATE TABLE {table} CASCADE")
    ora_cur.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY {columns[0]}")
    placeholders = ", ".join(["%s"] * len(columns))
    insert = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    total = 0
    while True:
        rows = ora_cur.fetchmany(BATCH)
        if not rows:
            break
        pg_cur.executemany(insert, rows)
        total += len(rows)
    return total


def reset_identity(pg_cur, table, column):
    pg_cur.execute(f"SELECT COALESCE(MAX({column}), 0) FROM {table}")
    max_id = pg_cur.fetchone()[0]
    pg_cur.execute(
        "SELECT setval(pg_get_serial_sequence(%s, %s), %s, %s)",
        (table, column, max_id if max_id else 1, bool(max_id)),
    )


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ora_cur = ora.cursor()
        ora_cur.arraysize = BATCH
        with pg.cursor() as pg_cur:
            pg_cur.execute("SET session_replication_role = replica")
            for table, columns in TABLES:
                count = copy_table(ora_cur, pg_cur, table, columns)
                print(f"{table:20s} {count:6d} rows")
            pg_cur.execute("SET session_replication_role = origin")
            for table, column in IDENTITY_COLUMNS.items():
                reset_identity(pg_cur, table, column)
        pg.commit()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
