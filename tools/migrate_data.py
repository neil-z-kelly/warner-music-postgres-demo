#!/usr/bin/env python3
"""Copy the royalty data from Oracle into PostgreSQL.

Run after applying db/postgres/01_schema.sql and db/postgres/02_functions.sql:

    .venv/bin/python tools/migrate_data.py

Rows are copied with their original primary keys so statement ids stay stable
across the two backends; identity sequences are then advanced past the copied
keys.
"""
import os
import sys

import oracledb
import psycopg

# (table, columns, order-by, identity column or None)
TABLES = [
    ("artists", "artist_id,name,country,signed_on,label,payee_email", "artist_id", "artist_id"),
    ("works", "work_id,title,iswc,created_on", "work_id", "work_id"),
    (
        "recordings",
        "recording_id,work_id,artist_id,isrc,title,duration_sec,released_on",
        "recording_id",
        "recording_id",
    ),
    (
        "rights_splits",
        "split_id,recording_id,artist_id,role,share_pct",
        "split_id",
        "split_id",
    ),
    ("platforms", "platform_id,name,rate_per_1k", "platform_id", None),
    (
        "streaming_usage",
        "usage_id,recording_id,platform_id,usage_period,territory,stream_count",
        "usage_id",
        "usage_id",
    ),
    (
        "royalty_statements",
        "statement_id,artist_id,usage_period,generated_at,gross_amount,fees_amount,net_amount,status",
        "statement_id",
        "statement_id",
    ),
    (
        "statement_lines",
        "line_id,statement_id,recording_id,platform_id,streams,share_pct,gross_amount",
        "line_id",
        "line_id",
    ),
    (
        "payments",
        "payment_id,statement_id,paid_on,amount,method,reference",
        "payment_id",
        "payment_id",
    ),
]


def oracle_connect():
    return oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )


def postgres_connect():
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "royalties"),
        user=os.environ.get("POSTGRES_USER", "royalties"),
        password=os.environ.get("POSTGRES_PASSWORD", "royalties"),
    )


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ocur = ora.cursor()
        pcur = pg.cursor()

        for table, _cols, _order, _identity in reversed(TABLES):
            pcur.execute(f"DELETE FROM {table}")

        for table, cols, order, identity in TABLES:
            ocur.execute(f"SELECT {cols} FROM {table} ORDER BY {order}")
            rows = ocur.fetchall()
            with pcur.copy(f"COPY {table} ({cols}) FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)
            if identity:
                # The third argument matters: without it an empty table's next key
                # would be 2 instead of 1.
                pcur.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', '{identity}'),"
                    f" COALESCE(MAX({identity}), 1), (SELECT COUNT(*) > 0 FROM {table}))"
                    f" FROM {table}"
                )
            print(f"{table}: {len(rows)} rows", flush=True)

        pg.commit()

        for table, _cols, _order, _identity in TABLES:
            ocur.execute(f"SELECT COUNT(*) FROM {table}")
            o = ocur.fetchone()[0]
            pcur.execute(f"SELECT COUNT(*) FROM {table}")
            p = pcur.fetchone()[0]
            if o != p:
                print(f"row count mismatch on {table}: oracle={o} postgres={p}")
                return 1
    print("data migration complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
