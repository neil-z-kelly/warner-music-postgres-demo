#!/usr/bin/env python3
"""Copy the royalty data from Oracle to PostgreSQL.

Re-runnable: truncates the PostgreSQL tables, copies every row with its original
primary key, then resets the identity sequences so later inserts do not collide.

    .venv/bin/python tools/migrate_data.py

Run db/postgres/01_schema.sql and db/postgres/02_functions.sql first.
"""

import os
import sys

import oracledb
import psycopg

# Child tables last so the truncate/insert order respects the foreign keys.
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

# Identity columns whose sequence must follow the copied keys. platforms has no
# identity: its ids are assigned by the seed.
IDENTITY = {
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


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ocur = ora.cursor()
        pcur = pg.cursor()

        pcur.execute(
            "TRUNCATE " + ", ".join(t for t, _ in TABLES) + " RESTART IDENTITY CASCADE"
        )

        for table, cols in TABLES:
            collist = ", ".join(cols)
            ocur.execute(f"SELECT {collist} FROM {table}")
            placeholders = ", ".join(["%s"] * len(cols))
            insert = f"INSERT INTO {table} ({collist}) VALUES ({placeholders})"
            copied = 0
            while True:
                rows = ocur.fetchmany(BATCH)
                if not rows:
                    break
                pcur.executemany(insert, rows)
                copied += len(rows)
            print(f"{table:<20} {copied:>6} rows")

            key = IDENTITY.get(table)
            if key:
                # is_called=true so the next value is max(key)+1, not max(key).
                pcur.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', '{key}'),"
                    f" COALESCE((SELECT MAX({key}) FROM {table}), 1), true)"
                )

        pg.commit()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
