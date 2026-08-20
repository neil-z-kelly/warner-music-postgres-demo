#!/usr/bin/env python3
"""Database-level parity check: Oracle vs PostgreSQL.

Compares row counts per table, the per-period acceptance values, the ordered
2026-06 statement list, and the statement_lines of one statement. Also
exercises the write path by re-running the ported program units on PostgreSQL
and confirming the values are unchanged.

Usage: .venv/bin/python tools/check_parity.py
Exit code 0 = parity, 1 = mismatch.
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

failures = []


def oracle_connect():
    con = oracledb.connect(
        user=os.environ.get("ORACLE_USER", "royalties"),
        password=os.environ.get("ORACLE_PASSWORD", "royalties"),
        dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1"),
    )
    return con


def postgres_connect():
    return psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        )
    )


def norm(value):
    """Compare Oracle floats and PostgreSQL Decimals as exact decimal values."""
    if isinstance(value, float):
        return Decimal(repr(value)).normalize()
    if isinstance(value, Decimal):
        return value.normalize()
    if isinstance(value, (list, tuple)):
        return tuple(norm(v) for v in value)
    return value


def compare(label, ora_rows, pg_rows):
    a, b = norm(ora_rows), norm(pg_rows)
    ok = a == b
    print(("PASS  " if ok else "FAIL  ") + label)
    if not ok:
        failures.append(label)
        for x, y in zip(a, b):
            if x != y:
                print(f"        oracle={x}\n        pg    ={y}")
        if len(a) != len(b):
            print(f"        row counts differ: oracle={len(a)} pg={len(b)}")


def fetch(cur, sql):
    cur.execute(sql)
    return [tuple(r) for r in cur.fetchall()]


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ocur, pcur = ora.cursor(), pg.cursor()

        for t in TABLES:
            compare(
                f"row count {t}",
                fetch(ocur, f"SELECT COUNT(*) FROM {t}"),
                fetch(pcur, f"SELECT COUNT(*) FROM {t}"),
            )

        totals = """
            SELECT usage_period, COUNT(*), SUM(gross_amount), SUM(fees_amount), SUM(net_amount)
            FROM   royalty_statements
            GROUP  BY usage_period ORDER BY usage_period
        """
        compare("period totals (artists / gross / fees / net)",
                fetch(ocur, totals), fetch(pcur, totals))

        for period in ("2026-04", "2026-05", "2026-06"):
            listing = f"""
                SELECT a.name, s.gross_amount, s.fees_amount, s.net_amount, s.status
                FROM   royalty_statements s
                JOIN   artists a ON a.artist_id = s.artist_id
                WHERE  s.usage_period = '{period}'
                ORDER  BY s.net_amount DESC
            """
            compare(f"statement list {period} (ordered)",
                    fetch(ocur, listing), fetch(pcur, listing))

        lines = """
            SELECT l.statement_id, r.isrc, pf.name, l.streams, l.share_pct, l.gross_amount
            FROM   statement_lines l
            JOIN   recordings r  ON r.recording_id = l.recording_id
            JOIN   platforms  pf ON pf.platform_id = l.platform_id
            ORDER  BY l.statement_id, r.isrc, pf.name
        """
        compare("all statement lines", fetch(ocur, lines), fetch(pcur, lines))

        payments = """
            SELECT statement_id, amount, method, reference
            FROM   payments ORDER BY statement_id
        """
        compare("payments", fetch(ocur, payments), fetch(pcur, payments))

        view = """
            SELECT artist_id, artist_name, usage_period, gross_amount, net_amount, status
            FROM   artist_period_summary ORDER BY usage_period, artist_id
        """
        compare("artist_period_summary view", fetch(ocur, view), fetch(pcur, view))

        # Write path: re-run the ported program units and confirm the values
        # are byte-identical to what Oracle produced.
        before = fetch(pcur, """
            SELECT statement_id, gross_amount, fees_amount, net_amount, status
            FROM   royalty_statements ORDER BY statement_id
        """)
        for period in ("2026-04", "2026-05", "2026-06"):
            pcur.execute("CALL royalty_engine.generate_period(%s)", [period])
        pg.commit()
        after = fetch(pcur, """
            SELECT statement_id, gross_amount, fees_amount, net_amount, status
            FROM   royalty_statements ORDER BY statement_id
        """)
        compare("write path: regenerated statements unchanged", before, after)
        compare("write path: totals still match Oracle",
                fetch(ocur, totals), fetch(pcur, totals))
        compare("write path: statement lines still match Oracle",
                fetch(ocur, lines), fetch(pcur, lines))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
