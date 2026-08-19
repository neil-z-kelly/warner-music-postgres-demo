#!/usr/bin/env python3
"""Database-level parity check between the Oracle and PostgreSQL backends.

Compares, for both backends:
  * row counts for every migrated table
  * the acceptance values per period (artist count, gross, net payable)
  * the full per-artist statement list per period, in the order the app reads it
  * every statement line (streams, share, gross)
  * the write path: regenerating a statement through the ported program unit
    must leave the same stored values on both sides

Exits non-zero on the first mismatch. Read-only apart from the regeneration
step, which is idempotent on both backends.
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

PERIODS = ["2026-06", "2026-05", "2026-04"]
REGENERATE = (1, "2026-06")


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


def norm(value):
    if isinstance(value, (Decimal, float, int)) and not isinstance(value, bool):
        d = Decimal(str(value))
        return d.quantize(Decimal(1)) if d == d.to_integral_value() else d.normalize()
    return value


def rows(cur, sql, params=()):
    cur.execute(sql, list(params))
    return [tuple(norm(v) for v in row) for row in cur.fetchall()]


class Report:
    def __init__(self):
        self.failures = []

    def compare(self, name, oracle, postgres):
        ok = oracle == postgres
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            self.failures.append(name)
            for i, (o, p) in enumerate(zip(oracle, postgres)):
                if o != p:
                    print(f"        row {i}: oracle={o}\n              postgres={p}")
            if len(oracle) != len(postgres):
                print(f"        row counts differ: oracle={len(oracle)} postgres={len(postgres)}")


STATEMENTS_SQL = """
    SELECT a.name, s.usage_period, s.gross_amount, s.fees_amount, s.net_amount, s.status
    FROM   royalty_statements s
    JOIN   artists a ON a.artist_id = s.artist_id
    WHERE  s.usage_period = {p}
    ORDER  BY s.net_amount DESC, a.name
"""

TOTALS_SQL = """
    SELECT COUNT(*), SUM(gross_amount), SUM(net_amount)
    FROM   royalty_statements WHERE usage_period = {p}
"""

LINES_SQL = """
    SELECT s.statement_id, l.recording_id, l.platform_id, l.streams, l.share_pct, l.gross_amount
    FROM   statement_lines l
    JOIN   royalty_statements s ON s.statement_id = l.statement_id
    ORDER  BY s.statement_id, l.recording_id, l.platform_id
"""

STATEMENT_STATE_SQL = """
    SELECT gross_amount, fees_amount, net_amount, status
    FROM   royalty_statements WHERE artist_id = {p} AND usage_period = {p}
"""


def main():
    report = Report()
    with oracle_connect() as ora, postgres_connect() as pg:
        ocur, pcur = ora.cursor(), pg.cursor()

        def both(sql, params=()):
            oracle_sql = sql
            for i in range(1, sql.count("{p}") + 1):
                oracle_sql = oracle_sql.replace("{p}", f":{i}", 1)
            return (
                rows(ocur, oracle_sql, params),
                rows(pcur, sql.replace("{p}", "%s"), params),
            )

        counts_o = [(t, rows(ocur, f"SELECT COUNT(*) FROM {t}")[0][0]) for t in TABLES]
        counts_p = [(t, rows(pcur, f"SELECT COUNT(*) FROM {t}")[0][0]) for t in TABLES]
        report.compare("row counts per table", counts_o, counts_p)
        for table, count in counts_o:
            print(f"        {table:20s} {count}")

        for period in PERIODS:
            o, p = both(TOTALS_SQL, (period,))
            report.compare(f"acceptance values {period}", o, p)
            artists, gross, net = o[0]
            print(f"        oracle   {period}: {artists} artists, gross {gross}, net {net}")
            artists, gross, net = p[0]
            print(f"        postgres {period}: {artists} artists, gross {gross}, net {net}")

            o, p = both(STATEMENTS_SQL, (period,))
            report.compare(f"statements and ordering {period}", o, p)

        o = rows(ocur, LINES_SQL)
        p = rows(pcur, LINES_SQL)
        report.compare("statement lines", o, p)

        artist_id, period = REGENERATE
        ovar = ocur.var(int)
        ocur.callproc("royalty_engine.generate_statement", [artist_id, period, ovar])
        pg.commit()
        pg.autocommit = True
        pcur.execute("CALL royalty_engine.generate_statement(%s, %s, NULL)", [artist_id, period])
        o, p = both(STATEMENT_STATE_SQL, (artist_id, period))
        report.compare(f"write path: regenerate artist {artist_id} {period}", o, p)

    if report.failures:
        print(f"\n{len(report.failures)} check(s) FAILED: {', '.join(report.failures)}")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
