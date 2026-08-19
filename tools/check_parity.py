#!/usr/bin/env python3
"""Database-level parity check between the Oracle and PostgreSQL backends.

Compares row counts per table, the acceptance values per period, the full
royalty_statements and statement_lines contents, and exercises the write path
by regenerating a statement through the ported program units on both backends.

Exit code 0 means every check matched.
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
checks = 0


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
        return Decimal(str(value)).normalize()
    return value


def rows(cur, sql, params=()):
    cur.execute(sql, params)
    return [tuple(norm(v) for v in row) for row in cur.fetchall()]


def compare(label, left, right):
    global checks
    checks += 1
    if left == right:
        print(f"  ok    {label}")
        return True
    print(f"  FAIL  {label}\n          oracle:   {left}\n          postgres: {right}")
    failures.append(label)
    return False


def main():
    with oracle_connect() as ora, postgres_connect() as pg:
        ocur, pcur = ora.cursor(), pg.cursor()

        print("row counts")
        for table in TABLES:
            compare(
                table,
                rows(ocur, f"SELECT COUNT(*) FROM {table}"),
                rows(pcur, f"SELECT COUNT(*) FROM {table}"),
            )

        periods = [r[0] for r in rows(ocur, "SELECT DISTINCT usage_period FROM royalty_statements ORDER BY usage_period DESC")]

        print("acceptance values per period (artists, gross, net payable)")
        totals_sql = """
            SELECT COUNT(*), SUM(gross_amount), SUM(net_amount)
            FROM   royalty_statements WHERE usage_period = {}
        """
        for period in periods:
            o = rows(ocur, totals_sql.format(":1"), [period])
            p = rows(pcur, totals_sql.format("%s"), [period])
            compare(f"{period} totals", o, p)
            print(f"        oracle {o[0]}   postgres {p[0]}")

        print("statement ordering and amounts per period")
        order_sql = """
            SELECT a.name, s.gross_amount, s.fees_amount, s.net_amount, s.status
            FROM   royalty_statements s JOIN artists a ON a.artist_id = s.artist_id
            WHERE  s.usage_period = {}
            ORDER  BY s.net_amount DESC
        """
        for period in periods:
            compare(
                f"{period} statements",
                rows(ocur, order_sql.format(":1"), [period]),
                rows(pcur, order_sql.format("%s"), [period]),
            )

        print("statement lines")
        lines_sql = """
            SELECT statement_id, recording_id, platform_id, streams, share_pct, gross_amount
            FROM   statement_lines
            ORDER  BY statement_id, recording_id, platform_id
        """
        compare("all statement_lines", rows(ocur, lines_sql), rows(pcur, lines_sql))

        print("write path: regenerate a statement through the ported program units")
        artist_id, period = 4, "2026-06"
        out = ocur.var(int)
        ocur.callproc("royalty_engine.generate_statement", [artist_id, period, out])
        ora.commit()
        o_stmt = out.getvalue()
        pcur.execute("SELECT royalty_engine.generate_statement(%s, %s)", [artist_id, period])
        p_stmt = pcur.fetchone()[0]
        pg.commit()
        compare("regenerated statement_id", [(norm(o_stmt),)], [(norm(p_stmt),)])

        head_sql = """
            SELECT gross_amount, fees_amount, net_amount, status
            FROM   royalty_statements WHERE statement_id = {}
        """
        compare(
            "regenerated statement amounts",
            rows(ocur, head_sql.format(":1"), [o_stmt]),
            rows(pcur, head_sql.format("%s"), [p_stmt]),
        )
        regen_lines_sql = """
            SELECT recording_id, platform_id, streams, share_pct, gross_amount
            FROM   statement_lines WHERE statement_id = {}
            ORDER  BY recording_id, platform_id
        """
        compare(
            "regenerated statement lines",
            rows(ocur, regen_lines_sql.format(":1"), [o_stmt]),
            rows(pcur, regen_lines_sql.format("%s"), [p_stmt]),
        )

    print()
    if failures:
        print(f"{len(failures)} of {checks} checks FAILED: {', '.join(failures)}")
        return 1
    print(f"all {checks} checks matched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
