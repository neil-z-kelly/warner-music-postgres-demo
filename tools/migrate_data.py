#!/usr/bin/env python3
"""Copy every row from the Oracle royalties schema into PostgreSQL.

Re-runnable: truncates the PostgreSQL tables, copies rows preserving primary
keys, then resets the identity sequences so later inserts do not collide.

Usage: .venv/bin/python tools/migrate_data.py
"""
import os
import sys

import oracledb
import psycopg

# Child tables last -- copy order respects foreign keys.
TABLES = [
    ("artists", ["artist_id", "name", "country", "signed_on", "label", "payee_email"], "artist_id"),
    ("works", ["work_id", "title", "iswc", "created_on"], "work_id"),
    (
        "recordings",
        ["recording_id", "work_id", "artist_id", "isrc", "title", "duration_sec", "released_on"],
        "recording_id",
    ),
    ("rights_splits", ["split_id", "recording_id", "artist_id", "role", "share_pct"], "split_id"),
    ("platforms", ["platform_id", "name", "rate_per_1k"], None),
    (
        "streaming_usage",
        ["usage_id", "recording_id", "platform_id", "usage_period", "territory", "stream_count"],
        "usage_id",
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
        "statement_id",
    ),
    (
        "statement_lines",
        ["line_id", "statement_id", "recording_id", "platform_id", "streams", "share_pct", "gross_amount"],
        "line_id",
    ),
    ("payments", ["payment_id", "statement_id", "paid_on", "amount", "method", "reference"], "payment_id"),
]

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
        # Oracle NUMBER comes back as float by default; keep full precision as
        # Decimal so numeric(p,s) columns land byte-identical in PostgreSQL.
        ocur.outputtypehandler = lambda cursor, meta: (
            cursor.var(oracledb.DB_TYPE_NUMBER, arraysize=cursor.arraysize)
            if meta.type_code is oracledb.DB_TYPE_NUMBER
            else None
        )
        with pg.cursor() as pcur:
            pcur.execute(
                "TRUNCATE {} RESTART IDENTITY CASCADE".format(
                    ", ".join(t for t, _, _ in TABLES)
                )
            )
            for table, cols, pk in TABLES:
                ocur.execute(
                    "SELECT {} FROM {} ORDER BY {}".format(
                        ", ".join(cols), table, cols[0]
                    )
                )
                placeholders = ", ".join(["%s"] * len(cols))
                sql = "INSERT INTO {} ({}) VALUES ({})".format(
                    table, ", ".join(cols), placeholders
                )
                total = 0
                while True:
                    rows = ocur.fetchmany(BATCH)
                    if not rows:
                        break
                    pcur.executemany(sql, rows)
                    total += len(rows)
                if pk:
                    # is_called=true so the next generated key is max(pk) + 1.
                    pcur.execute(
                        "SELECT setval(pg_get_serial_sequence(%s, %s),"
                        " COALESCE((SELECT MAX({}) FROM {}), 1), true)".format(pk, table),
                        (table, pk),
                    )
                print(f"{table:20s} {total:6d} rows")
        pg.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
