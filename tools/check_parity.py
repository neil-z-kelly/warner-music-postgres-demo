#!/usr/bin/env python3
"""Database-level parity check between the Oracle and PostgreSQL backends.

Compares, for both backends:
  * row counts for every migrated table
  * the acceptance figures per usage period (artists, gross, net payable)
  * the ordered per-artist statement rows behind the period page
  * the write path: regenerating a statement through the ported program units
    must leave the same stored values on each side

    .venv/bin/python tools/check_parity.py

Exits non-zero on the first mismatch.
"""

import datetime
import os
import sys
from decimal import Decimal

import oracledb
import psycopg

TABLES = [
    "artists",
    "works",
    "recordings",
    "rights_splits",
    "platforms",
    "streaming_usage",
    "royalty_statements",
    "statement_lines",
    "payments",
]

PERIODS = ["2026-06", "2026-05", "2026-04"]

# Statement regenerated through the ported program units to exercise the write path.
WRITE_PATH_ARTIST = 1
WRITE_PATH_PERIOD = "2026-06"


def oracle_connect():
    return oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )


def postgres_connect(autocommit=False):
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        ),
        autocommit=autocommit,
    )


def norm(value):
    # Driver representation differs for identical stored values: Oracle returns
    # NUMBER as float and DATE as datetime, PostgreSQL returns numeric as
    # Decimal and date as date. Only a midnight datetime collapses to a date;
    # any time-of-day is still compared.
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime.datetime) and value.time() == datetime.time(0, 0):
        return value.date()
    return value


def fetch(cur, sql, params=()):
    cur.execute(sql, list(params))
    return [tuple(norm(v) for v in row) for row in cur.fetchall()]


class Report:
    def __init__(self):
        self.failures = []

    def compare(self, label, oracle, postgres):
        ok = oracle == postgres
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"        oracle  : {oracle}")
            print(f"        postgres: {postgres}")
            self.failures.append(label)
        return ok


def main():
    report = Report()

    with oracle_connect() as ora, postgres_connect() as pg:
        ora_cur, pg_cur = ora.cursor(), pg.cursor()

        print("-- row counts")
        for table in TABLES:
            o = fetch(ora_cur, f"SELECT COUNT(*) FROM {table}")
            p = fetch(pg_cur, f"SELECT COUNT(*) FROM {table}")
            report.compare(f"count({table})", o, p)

        print("\n-- acceptance figures per period")
        totals_sql = """
            SELECT COUNT(*), ROUND(SUM(gross_amount), 2), ROUND(SUM(net_amount), 2)
            FROM   royalty_statements
            WHERE  usage_period = {ph}
        """
        for period in PERIODS:
            o = fetch(ora_cur, totals_sql.format(ph=":1"), [period])
            p = fetch(pg_cur, totals_sql.format(ph="%s"), [period])
            report.compare(f"totals({period})", o, p)
            print(f"        oracle={o[0]}  postgres={p[0]}")

        print("\n-- ordered statement rows per period")
        rows_sql = """
            SELECT a.name, a.label, s.gross_amount, s.fees_amount, s.net_amount, s.status
            FROM   royalty_statements s
            JOIN   artists a ON a.artist_id = s.artist_id
            WHERE  s.usage_period = {ph}
            ORDER  BY s.net_amount DESC
        """
        for period in PERIODS:
            o = fetch(ora_cur, rows_sql.format(ph=":1"), [period])
            p = fetch(pg_cur, rows_sql.format(ph="%s"), [period])
            report.compare(f"statement rows({period})", o, p)

        print("\n-- statement lines")
        lines_sql = """
            SELECT s.artist_id, s.usage_period, l.recording_id, l.platform_id,
                   l.streams, l.share_pct, l.gross_amount
            FROM   statement_lines l
            JOIN   royalty_statements s ON s.statement_id = l.statement_id
            ORDER  BY s.artist_id, s.usage_period, l.recording_id, l.platform_id
        """
        report.compare("all statement lines", fetch(ora_cur, lines_sql), fetch(pg_cur, lines_sql))

        print("\n-- view: artist_period_summary")
        view_sql = """
            SELECT artist_name, label, usage_period, gross_amount, fees_amount,
                   net_amount, status, paid_on
            FROM   artist_period_summary
            ORDER  BY usage_period, artist_name
        """
        report.compare("artist_period_summary", fetch(ora_cur, view_sql), fetch(pg_cur, view_sql))

    print("\n-- write path: royalty_engine.generate_statement")
    stored_sql = """
        SELECT gross_amount, fees_amount, net_amount, status
        FROM   royalty_statements
        WHERE  artist_id = {ph} AND usage_period = {ph}
    """
    with oracle_connect() as ora:
        with ora.cursor() as cur:
            out = cur.var(int)
            cur.callproc(
                "royalty_engine.generate_statement", [WRITE_PATH_ARTIST, WRITE_PATH_PERIOD, out]
            )
            ora_stmt = out.getvalue()
            ora_after = fetch(
                cur, stored_sql.format(ph=":1"), [WRITE_PATH_ARTIST, WRITE_PATH_PERIOD]
            )

    with postgres_connect(autocommit=True) as pg, pg.cursor() as cur:
        cur.execute(
            "CALL royalty_engine.generate_statement(%s, %s, NULL)",
            [WRITE_PATH_ARTIST, WRITE_PATH_PERIOD],
        )
        pg_stmt = cur.fetchone()[0]
        pg_after = fetch(cur, stored_sql.format(ph="%s"), [WRITE_PATH_ARTIST, WRITE_PATH_PERIOD])

    report.compare("regenerated statement_id", [(ora_stmt,)], [(pg_stmt,)])
    report.compare("regenerated stored values", ora_after, pg_after)

    if report.failures:
        print(f"\n{len(report.failures)} mismatch(es): {', '.join(report.failures)}")
        return 1
    print("\nall parity checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
