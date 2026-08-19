import os
from decimal import Decimal

import oracledb
import psycopg


TABLES = [
    (
        "artists",
        ["artist_id", "name", "country", "signed_on", "label", "payee_email"],
    ),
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
    (
        "rights_splits",
        ["split_id", "recording_id", "artist_id", "role", "share_pct"],
    ),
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


def oracle_connect():
    oracledb.defaults.fetch_decimals = True
    return oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )


def postgres_connect():
    return psycopg.connect(
        host=os.environ.get("PG_HOST", "localhost"),
        port=int(os.environ.get("PG_PORT", "5432")),
        dbname=os.environ.get("PG_DB", "royalties"),
        user=os.environ.get("PG_USER", "royalties"),
        password=os.environ.get("PG_PASSWORD", "royalties"),
    )


def copy_table(oracle_cursor, postgres_cursor, table, columns):
    column_sql = ", ".join(columns)
    oracle_cursor.execute(
        f"SELECT {column_sql} FROM {table} ORDER BY {columns[0]}"
    )
    rows = oracle_cursor.fetchall()
    placeholders = ", ".join(["%s"] * len(columns))
    postgres_cursor.executemany(
        f"INSERT INTO {table} ({column_sql}) VALUES ({placeholders})",
        rows,
    )
    print(f"{table}: {len(rows)} rows")


def reset_sequences(postgres_cursor):
    for table, columns in TABLES:
        primary_key = columns[0]
        postgres_cursor.execute(
            """
            SELECT pg_get_serial_sequence(%s, %s)
            """,
            (table, primary_key),
        )
        sequence = postgres_cursor.fetchone()[0]
        if sequence is None:
            continue
        postgres_cursor.execute(
            f"""
            SELECT setval(
                %s::regclass,
                COALESCE((SELECT MAX({primary_key}) FROM {table}), 1),
                (SELECT COUNT(*) > 0 FROM {table})
            )
            """,
            (sequence,),
        )


def main():
    with oracle_connect() as oracle, postgres_connect() as postgres:
        with oracle.cursor() as oracle_cursor, postgres.cursor() as postgres_cursor:
            postgres_cursor.execute(
                """
                TRUNCATE TABLE
                  statement_lines,
                  payments,
                  royalty_statements,
                  streaming_usage,
                  rights_splits,
                  recordings,
                  works,
                  platforms,
                  artists
                RESTART IDENTITY CASCADE
                """
            )
            for table, columns in TABLES:
                copy_table(oracle_cursor, postgres_cursor, table, columns)
            reset_sequences(postgres_cursor)
        postgres.commit()
    print("Oracle to PostgreSQL copy complete.")


if __name__ == "__main__":
    main()
