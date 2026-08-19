"""Copy the royalty data from Oracle into PostgreSQL.

Reads every table with its primary keys intact so statement ids -- which the
finance team's bookmarks and payment references are built on -- survive the
cutover, then realigns the identity sequences.

Run against an empty PostgreSQL schema created by db/postgres/01_schema.sql:

    python tools/migrate_data.py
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

# Identity columns whose sequence must continue past the copied ids.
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

BATCH = 5000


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
    ora_cur.execute(f"SELECT {', '.join(columns)} FROM {table}")
    placeholders = ", ".join(["%s"] * len(columns))
    insert = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    copied = 0
    while True:
        rows = ora_cur.fetchmany(BATCH)
        if not rows:
            break
        pg_cur.executemany(insert, rows)
        copied += len(rows)
    return copied


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ora_cur = ora.cursor()
        ora_cur.arraysize = BATCH
        pg_cur = pg.cursor()

        for table, _ in reversed(TABLES):
            pg_cur.execute(f"DELETE FROM {table}")

        for table, columns in TABLES:
            copied = copy_table(ora_cur, pg_cur, table, columns)
            print(f"{table}: {copied} rows")

        for table, column in IDENTITY_COLUMNS.items():
            pg_cur.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'),"
                f" COALESCE((SELECT MAX({column}) FROM {table}), 0) + 1, false)"
            )
        pg.commit()
    print("migration complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
