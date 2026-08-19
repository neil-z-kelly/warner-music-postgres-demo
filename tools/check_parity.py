"""Compare the royalty numbers stored in Oracle and PostgreSQL, to the cent.

Checks the statement heads, every statement line, the payments, and the
headline figures the finance team reads off the period screen.

    python tools/check_parity.py
    python tools/check_parity.py --regenerate   # re-run the PL/pgSQL engine first

With --regenerate every period is rebuilt from usage data by
royalty_engine.generate_period on PostgreSQL before comparing, which checks the
ported engine reproduces the Oracle numbers rather than just the copied rows.
"""

import argparse
import datetime
import sys
from decimal import Decimal

from migrate_data import oracle_connect, postgres_connect

EXPECTED_2026_06 = {"artists": 12, "gross": Decimal("688181"), "net": Decimal("584953")}

STATEMENTS_SQL = """
    SELECT s.usage_period, a.name, s.gross_amount, s.fees_amount, s.net_amount, s.status
    FROM   royalty_statements s
    JOIN   artists a ON a.artist_id = s.artist_id
    ORDER  BY s.usage_period, a.name
"""

LINES_SQL = """
    SELECT s.usage_period, a.name, r.isrc, pf.name, l.streams, l.share_pct, l.gross_amount
    FROM   statement_lines l
    JOIN   royalty_statements s ON s.statement_id = l.statement_id
    JOIN   artists a    ON a.artist_id = s.artist_id
    JOIN   recordings r ON r.recording_id = l.recording_id
    JOIN   platforms pf ON pf.platform_id = l.platform_id
    ORDER  BY s.usage_period, a.name, r.isrc, pf.name
"""

PAYMENTS_SQL = """
    SELECT s.usage_period, a.name, p.paid_on, p.amount, p.method, p.reference
    FROM   payments p
    JOIN   royalty_statements s ON s.statement_id = p.statement_id
    JOIN   artists a ON a.artist_id = s.artist_id
    ORDER  BY s.usage_period, a.name
"""


def normalise_value(value):
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).normalize()
    if isinstance(value, datetime.datetime):
        return value.date()
    return value


def normalise(rows):
    return [tuple(normalise_value(v) for v in row) for row in rows]


def fetch(cur, sql):
    cur.execute(sql)
    return normalise(cur.fetchall())


def compare(label, oracle_rows, pg_rows, failures):
    if len(oracle_rows) != len(pg_rows):
        failures.append(f"{label}: row count {len(oracle_rows)} (oracle) vs {len(pg_rows)} (postgres)")
        return
    mismatches = [(o, p) for o, p in zip(oracle_rows, pg_rows) if o != p]
    if mismatches:
        for o, p in mismatches[:5]:
            failures.append(f"{label}: {o} (oracle) != {p} (postgres)")
        failures.append(f"{label}: {len(mismatches)} of {len(oracle_rows)} rows differ")
    else:
        print(f"{label}: {len(oracle_rows)} rows match")


def check_headline(cur, failures):
    cur.execute(
        """
        SELECT COUNT(*), SUM(gross_amount), SUM(net_amount)
        FROM   royalty_statements WHERE usage_period = '2026-06'
        """
    )
    artists, gross, net = cur.fetchone()
    rounded = {
        "artists": int(artists),
        "gross": Decimal(str(gross)).quantize(Decimal("1")),
        "net": Decimal(str(net)).quantize(Decimal("1")),
    }
    if rounded != EXPECTED_2026_06:
        failures.append(f"2026-06 headline: {rounded} != {EXPECTED_2026_06}")
    else:
        print(f"2026-06 headline: {rounded} as expected")


def regenerate(pg):
    with pg.cursor() as cur:
        cur.execute("SELECT DISTINCT usage_period FROM streaming_usage ORDER BY 1")
        periods = [r[0] for r in cur.fetchall()]
        for period in periods:
            cur.execute("CALL royalty_engine.generate_period(%s)", [period])
            print(f"regenerated {period} on postgres")
    pg.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--regenerate", action="store_true")
    args = parser.parse_args()

    failures = []
    with oracle_connect() as ora, postgres_connect() as pg:
        if args.regenerate:
            regenerate(pg)

        ora_cur = ora.cursor()
        pg_cur = pg.cursor()
        for label, sql in (
            ("statements", STATEMENTS_SQL),
            ("statement lines", LINES_SQL),
            ("payments", PAYMENTS_SQL),
        ):
            compare(label, fetch(ora_cur, sql), fetch(pg_cur, sql), failures)

        for name, cur in (("oracle", ora_cur), ("postgres", pg_cur)):
            print(f"[{name}] ", end="")
            check_headline(cur, failures)

    if failures:
        print("\nPARITY FAILED")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print("\nparity ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
