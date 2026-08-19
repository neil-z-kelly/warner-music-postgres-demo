"""Copy the royalty data from Oracle into PostgreSQL.

Reads every table in dependency order, truncates the PostgreSQL side and
inserts the Oracle rows verbatim (identity columns keep their Oracle values),
then resyncs the identity sequences.

Usage: python tools/migrate_data.py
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
        [
            "recording_id",
            "work_id",
            "artist_id",
            "isrc",
            "title",
            "duration_sec",
            "released_on",
        ],
    ),
    ("rights_splits", ["split_id", "recording_id", "artist_id", "role", "share_pct"]),
    ("platforms", ["platform_id", "name", "rate_per_1k"]),
    (
        "streaming_usage",
        [
            "usage_id",
            "recording_id",
            "platform_id",
            "usage_period",
            "territory",
            "stream_count",
        ],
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
        [
            "line_id",
            "statement_id",
            "recording_id",
            "platform_id",
            "streams",
            "share_pct",
            "gross_amount",
        ],
    ),
    (
        "payments",
        ["payment_id", "statement_id", "paid_on", "amount", "method", "reference"],
    ),
]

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


def main():
    # Fetch Oracle NUMBER columns as Decimal so nothing is lost via float.
    oracledb.defaults.fetch_decimals = True
    with oracle_connect() as ora, postgres_connect() as pg:
        pgcur = pg.cursor()
        pgcur.execute(
            "TRUNCATE payments, statement_lines, royalty_statements, streaming_usage, "
            "rights_splits, recordings, works, artists, platforms"
        )

        for table, cols in TABLES:
            with ora.cursor() as cur:
                cur.arraysize = BATCH
                cur.execute(f"SELECT {', '.join(cols)} FROM {table}")
                placeholders = ", ".join(["%s"] * len(cols))
                insert = (
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
                )
                total = 0
                while True:
                    rows = cur.fetchmany(BATCH)
                    if not rows:
                        break
                    pgcur.executemany(insert, rows)
                    total += len(rows)
            print(f"{table}: {total} rows")

        for table, column in IDENTITY_COLUMNS.items():
            pgcur.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'), "
                f"COALESCE((SELECT MAX({column}) FROM {table}), 1))"
            )
        pg.commit()
    print("migration complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
