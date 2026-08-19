"""Copy reference and usage data from Oracle into PostgreSQL.

Statements and payments are copied too, so the migrated system carries its
history rather than being regenerated from scratch.
"""

import os
import sys

import psycopg

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

from db_oracle import connect as oracle_connect  # noqa: E402

TABLES = [
    ("platforms", ["platform_id", "name", "rate_per_1k"]),
    ("artists", ["artist_id", "name", "country", "signed_on", "label", "payee_email"]),
    ("works", ["work_id", "title", "iswc", "created_on"]),
    (
        "recordings",
        ["recording_id", "work_id", "artist_id", "isrc", "title", "duration_sec", "released_on"],
    ),
    ("rights_splits", ["split_id", "recording_id", "artist_id", "role", "share_pct"]),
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

# Identity columns need their sequences moved past the copied values.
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


def main():
    ora = oracle_connect()
    pg = psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        )
    )

    with ora.cursor() as ocur, pg.cursor() as pcur:
        for table, _ in reversed(TABLES):
            pcur.execute(f"DELETE FROM {table}")

        for table, cols in TABLES:
            ocur.execute(f"SELECT {', '.join(cols)} FROM {table}")
            rows = ocur.fetchall()
            if not rows:
                continue
            with pcur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)
            print(f"{table}: {len(rows)} rows")

        for table, col in IDENTITY.items():
            pcur.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'),"
                f" COALESCE((SELECT MAX({col}) FROM {table}), 1),"
                f" (SELECT COUNT(*) > 0 FROM {table}))"
            )

    pg.commit()
    print("done")


if __name__ == "__main__":
    main()
