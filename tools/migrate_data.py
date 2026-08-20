#!/usr/bin/env python3
"""Copy every row from the Oracle royalties schema into PostgreSQL.

Re-runnable: each table is truncated before it is loaded, primary keys are
carried across unchanged, and the identity sequences are reset afterwards so
subsequent inserts do not collide with the copied keys.

    .venv/bin/python tools/migrate_data.py
"""

import os

import oracledb
import psycopg

# Load order matters: parents before children.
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

# Identity columns whose sequence must be re-seeded after the copy.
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
    col_list = ", ".join(columns)
    ora_cur.execute(f"SELECT {col_list} FROM {table}")
    placeholders = ", ".join(["%s"] * len(columns))
    insert = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"

    pg_cur.execute(f"TRUNCATE TABLE {table} CASCADE")
    total = 0
    while True:
        rows = ora_cur.fetchmany(BATCH)
        if not rows:
            break
        pg_cur.executemany(insert, rows)
        total += len(rows)
    return total


def reset_identity(pg_cur, table, column):
    # is_called=true so the next generated key is max(id) + 1, and the sequence
    # still behaves on an empty table.
    pg_cur.execute(f"SELECT coalesce(max({column}), 0) FROM {table}")
    max_id = pg_cur.fetchone()[0]
    pg_cur.execute(
        "SELECT setval(pg_get_serial_sequence(%s, %s), %s, %s)",
        (table, column, max_id if max_id > 0 else 1, max_id > 0),
    )


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        with ora.cursor() as ora_cur, pg.cursor() as pg_cur:
            # Children first so the truncates do not trip foreign keys.
            for table, _ in reversed(TABLES):
                pg_cur.execute(f"TRUNCATE TABLE {table} CASCADE")

            for table, columns in TABLES:
                copied = copy_table(ora_cur, pg_cur, table, columns)
                print(f"{table:20s} {copied:>7d} rows")

            for table, column in IDENTITY_COLUMNS.items():
                reset_identity(pg_cur, table, column)
        pg.commit()
    print("done")


if __name__ == "__main__":
    main()
