#!/usr/bin/env python3
"""Database-level parity check between the Oracle and PostgreSQL backends.

Compares, for both backends:
  * row counts per table
  * per-period gross / fees / net totals and artist ordering
  * the full statement 28 line detail
  * the write path: regenerating every 2026-06 statement through the ported
    program units must leave the stored values unchanged

    .venv/bin/python tools/check_parity.py

Exits non-zero on any difference.
"""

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

PERIOD_TOTALS_SQL = """
    SELECT usage_period, COUNT(*), SUM(gross_amount), SUM(fees_amount), SUM(net_amount)
    FROM   royalty_statements
    GROUP  BY usage_period
    ORDER  BY usage_period
"""

ARTIST_ORDER_SQL = """
    SELECT a.name, s.gross_amount, s.fees_amount, s.net_amount, s.status
    FROM   royalty_statements s
    JOIN   artists a ON a.artist_id = s.artist_id
    WHERE  s.usage_period = '2026-06'
    ORDER  BY s.net_amount DESC, a.name
"""

STATEMENT_LINES_SQL = """
    SELECT r.isrc, pf.name, l.streams, l.share_pct, l.gross_amount
    FROM   statement_lines l
    JOIN   recordings r  ON r.recording_id = l.recording_id
    JOIN   platforms  pf ON pf.platform_id = l.platform_id
    WHERE  l.statement_id = 28
    ORDER  BY r.isrc, pf.name
"""

failures = []


def norm(value):
    if isinstance(value, (Decimal, float, int)) and not isinstance(value, bool):
        return Decimal(str(value)).normalize()
    return value


def rows(cur):
    return [tuple(norm(v) for v in row) for row in cur.fetchall()]


def compare(label, oracle_rows, pg_rows):
    if oracle_rows == pg_rows:
        print(f"  OK   {label}")
        return
    failures.append(label)
    print(f"  FAIL {label}")
    for o, p in zip(oracle_rows, pg_rows):
        if o != p:
            print(f"         oracle={o}\n         pg    ={p}")
    if len(oracle_rows) != len(pg_rows):
        print(f"         row count oracle={len(oracle_rows)} pg={len(pg_rows)}")


def main():
    ora = oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )
    pg = psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        )
    )
    ocur, pcur = ora.cursor(), pg.cursor()

    print("row counts")
    for table in TABLES:
        ocur.execute(f"SELECT COUNT(*) FROM {table}")
        pcur.execute(f"SELECT COUNT(*) FROM {table}")
        compare(table, rows(ocur), rows(pcur))

    print("period totals")
    ocur.execute(PERIOD_TOTALS_SQL)
    pcur.execute(PERIOD_TOTALS_SQL)
    otot, ptot = rows(ocur), rows(pcur)
    compare("gross / fees / net per period", otot, ptot)
    for period, artists, gross, fees, net in otot:
        print(f"         {period}  artists={artists}  gross={gross}  fees={fees}  net={net}")

    print("2026-06 statements, in display order")
    ocur.execute(ARTIST_ORDER_SQL)
    pcur.execute(ARTIST_ORDER_SQL)
    compare("artist ordering and amounts", rows(ocur), rows(pcur))

    print("statement 28 lines")
    ocur.execute(STATEMENT_LINES_SQL)
    pcur.execute(STATEMENT_LINES_SQL)
    compare("line detail", rows(ocur), rows(pcur))

    print("write path: regenerate 2026-06 on PostgreSQL")
    pcur.execute(PERIOD_TOTALS_SQL)
    before = rows(pcur)
    pcur.execute("CALL royalty_engine.generate_period('2026-06')")
    pg.commit()
    pcur.execute(PERIOD_TOTALS_SQL)
    compare("totals unchanged after regeneration", before, rows(pcur))
    ocur.execute(PERIOD_TOTALS_SQL)
    pcur.execute(PERIOD_TOTALS_SQL)
    compare("regenerated totals still match Oracle", rows(ocur), rows(pcur))

    ora.close()
    pg.close()

    if failures:
        print(f"\n{len(failures)} check(s) FAILED: {', '.join(failures)}")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
