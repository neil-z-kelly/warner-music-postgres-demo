"""Sanity check: the two databases must answer the statements screen identically.

Not part of the demo narrative -- it just keeps us honest while building.
"""

import os
import sys
from decimal import Decimal

import psycopg

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

from db_oracle import connect as oracle_connect  # noqa: E402

CHECKS = {
    "row counts": (
        """SELECT 'artists', COUNT(*) FROM artists
           UNION ALL SELECT 'recordings', COUNT(*) FROM recordings
           UNION ALL SELECT 'usage', COUNT(*) FROM streaming_usage
           UNION ALL SELECT 'statements', COUNT(*) FROM royalty_statements
           UNION ALL SELECT 'lines', COUNT(*) FROM statement_lines
           ORDER BY 1"""
    ),
    "statement totals": (
        """SELECT s.usage_period, a.name, s.gross_amount, s.fees_amount, s.net_amount
           FROM royalty_statements s JOIN artists a ON a.artist_id = s.artist_id
           ORDER BY s.usage_period, a.name"""
    ),
    "line totals per statement": (
        """SELECT statement_id, COUNT(*), SUM(gross_amount)
           FROM statement_lines GROUP BY statement_id ORDER BY statement_id"""
    ),
}


def norm(rows):
    """Compare numbers as exact decimals; aggregates still come back as float from Oracle."""
    return [
        tuple(
            Decimal(str(v)).normalize() if isinstance(v, (int, float, Decimal)) else v
            for v in row
        )
        for row in rows
    ]


def main():
    ora = oracle_connect()
    pg = psycopg.connect(
        os.environ.get(
            "POSTGRES_DSN",
            "host=localhost port=5432 dbname=royalties user=royalties password=royalties",
        )
    )

    failures = 0
    with ora.cursor() as ocur, pg.cursor() as pcur:
        for name, sql in CHECKS.items():
            ocur.execute(sql)
            o = norm(ocur.fetchall())
            pcur.execute(sql)
            p = norm(pcur.fetchall())
            if o == p:
                print(f"OK   {name} ({len(o)} rows)")
            else:
                failures += 1
                print(f"FAIL {name}")
                for a, b in zip(o, p):
                    if a != b:
                        print(f"     oracle={a}\n     pg    ={b}")
                        break
                if len(o) != len(p):
                    print(f"     row count differs: oracle={len(o)} pg={len(p)}")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
