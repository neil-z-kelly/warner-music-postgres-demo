"""Compare the values the app reads from Oracle and from PostgreSQL.

Walks every period, every statement row and every statement line through the
repository interface on both backends and reports the first difference.

Usage: python tools/check_parity.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))

from db_oracle import OracleRepo  # noqa: E402
from db_postgres import PostgresRepo  # noqa: E402

ACCEPTANCE = {"period": "2026-06", "artists": 12, "gross": 688181, "net": 584953}


def fail(problems, message):
    problems.append(message)
    print(f"MISMATCH {message}")


def compare(problems, label, left, right):
    if left != right:
        fail(problems, f"{label}: oracle={left!r} postgres={right!r}")


def main():
    ora, pg = OracleRepo(), PostgresRepo()
    problems = []

    periods = ora.periods()
    compare(problems, "periods", periods, pg.periods())

    for period in periods:
        o_rows, p_rows = ora.statements(period), pg.statements(period)
        compare(problems, f"{period} artist count", len(o_rows), len(p_rows))
        compare(
            problems,
            f"{period} artist order",
            [r["name"] for r in o_rows],
            [r["name"] for r in p_rows],
        )
        for o_row, p_row in zip(o_rows, p_rows):
            compare(problems, f"{period} {o_row['name']} row", o_row, p_row)

            o_head, o_lines = ora.statement(o_row["statement_id"])
            p_head, p_lines = pg.statement(p_row["statement_id"])
            # generated_at moves with each run of the engine, so it is excluded.
            o_head.pop("generated_at")
            p_head.pop("generated_at")
            compare(problems, f"{period} {o_row['name']} head", o_head, p_head)
            compare(
                problems, f"{period} {o_row['name']} line count", len(o_lines), len(p_lines)
            )
            compare(problems, f"{period} {o_row['name']} lines", o_lines, p_lines)

        totals = (
            len(o_rows),
            round(sum(r["gross_amount"] for r in o_rows)),
            round(sum(r["net_amount"] for r in o_rows)),
        )
        print(f"{period}: artists={totals[0]} gross={totals[1]} net={totals[2]}")
        if period == ACCEPTANCE["period"]:
            expected = (ACCEPTANCE["artists"], ACCEPTANCE["gross"], ACCEPTANCE["net"])
            if totals != expected:
                fail(problems, f"{period} acceptance totals: {totals} != {expected}")

    if problems:
        print(f"\n{len(problems)} difference(s)")
        return 1
    print("\nparity OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
