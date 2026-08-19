#!/usr/bin/env python3
"""Compare what the Oracle and PostgreSQL repositories read.

Checks, for every period: the artist list and ordering, the per-statement
amounts, the period totals, and every statement's head and line items.

    .venv/bin/python tools/check_parity.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from db_oracle import OracleRepo  # noqa: E402
from db_postgres import PostgresRepo  # noqa: E402

EXPECTED = {
    "2026-06": (12, 688180.53, 584953.45),
    "2026-05": (12, 694308.87, 590162.53),
    "2026-04": (12, 697168.41, 592593.15),
}


def money(v):
    return f"{v:,.2f}"


def cmp_row(row):
    """Compare stored values, not display values: 6 decimals is exact for every
    column here (the widest is NUMBER(14,4) / numeric(14,4))."""
    return {k: f"{v:.6f}" if isinstance(v, float) else v for k, v in row.items()}


def main():
    ora, pg = OracleRepo(), PostgresRepo()
    failures = []

    o_periods, p_periods = ora.periods(), pg.periods()
    if o_periods != p_periods:
        failures.append(f"periods differ: oracle={o_periods} postgres={p_periods}")

    for period in o_periods:
        o_rows, p_rows = ora.statements(period), pg.statements(period)
        if [r["name"] for r in o_rows] != [r["name"] for r in p_rows]:
            failures.append(f"{period}: artist list/ordering differs")
        for o, p in zip(o_rows, p_rows):
            if cmp_row(o) != cmp_row(p):
                failures.append(f"{period}: statement row differs\n  oracle={o}\n  pg    ={p}")

        totals = {}
        for label, rows in (("oracle", o_rows), ("postgres", p_rows)):
            totals[label] = (
                len(rows),
                round(sum(r["gross_amount"] for r in rows), 2),
                round(sum(r["net_amount"] for r in rows), 2),
            )
            print(
                f"{period} {label:<9} artists={totals[label][0]:>3} "
                f"gross={money(totals[label][1]):>12} net={money(totals[label][2]):>12}"
            )
        if totals["oracle"] != totals["postgres"]:
            failures.append(f"{period}: totals differ {totals}")
        if period in EXPECTED and totals["oracle"] != EXPECTED[period]:
            failures.append(
                f"{period}: totals {totals['oracle']} do not match expected {EXPECTED[period]}"
            )

        for row in o_rows:
            sid = row["statement_id"]
            o_head, o_lines = ora.statement(sid)
            p_head, p_lines = pg.statement(sid)
            o_head_c, p_head_c = cmp_row(o_head), cmp_row(p_head)
            if o_head_c != p_head_c:
                failures.append(
                    f"statement {sid}: head differs\n  oracle={o_head_c}\n  pg    ={p_head_c}"
                )
            if len(o_lines) != len(p_lines):
                failures.append(
                    f"statement {sid}: line count differs {len(o_lines)} vs {len(p_lines)}"
                )
            for o, p in zip(o_lines, p_lines):
                o_c, p_c = cmp_row(o), cmp_row(p)
                if o_c != p_c:
                    failures.append(
                        f"statement {sid}: line differs\n  oracle={o_c}\n  pg    ={p_c}"
                    )

    if failures:
        print(f"\nFAIL ({len(failures)} problems)")
        for f in failures[:20]:
            print(" -", f)
        return 1
    print("\nPASS: stored values identical across backends")
    return 0


if __name__ == "__main__":
    sys.exit(main())
